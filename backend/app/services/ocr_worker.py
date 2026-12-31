"""Processo isolado que lê páginas digitalizadas de um PDF não confiável.

Recebe os bytes em stdin e escreve em stdout uma linha JSON quando está pronto e uma por página: se
o tempo acabar, o que já foi lido se aproveita. Não importa nada da aplicação, não acessa rede nem
banco. Em Linux limita a própria memória e CPU e não pode criar arquivos.

Uso: ocr_worker.py PASTA_DOS_IDIOMAS IDIOMAS PÁGINAS SEGUNDOS
"""

from __future__ import annotations

import json
import sys
import time

DPI = 300
MAX_SIDE = 3600
# Abaixo disto a leitura é refeita com outro tratamento de imagem.
GOOD_CONFIDENCE = 75
PAGE_SECONDS = 6


def _limit_resources(seconds: int) -> None:
    try:
        import resource
    except ImportError:  # Windows: resta o tempo máximo do processo pai.
        return
    resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024 * 1024, 1536 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (seconds + 10, seconds + 10))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))


def _render(page):
    scale = min(DPI / 72, MAX_SIDE / max(page.get_size()))
    bitmap = page.render(scale=scale, grayscale=True)
    image = bitmap.to_numpy().reshape(bitmap.height, -1)[:, : bitmap.width].copy()
    return image, round(scale * 72)


def _source_dpi(page, raw) -> int | None:
    """Resolução da maior imagem da página: é ela que limita o que dá para ler."""

    best = (0.0, None)
    for item in page.get_objects(filter=[raw.FPDF_PAGEOBJ_IMAGE]):
        left, bottom, right, top = item.get_bounds()
        area = (right - left) * (top - bottom)
        if area > best[0]:
            pixels = item.get_px_size()
            best = (area, round(max(pixels) * 72 / max(right - left, top - bottom, 1)))
    return best[1]


def _smooth(image, np):
    """Mediana 3x3: tira o chuvisco que faz o motor não achar letra nenhuma."""

    padded = np.pad(image, 1, mode="edge")
    height, width = image.shape
    clean = np.empty_like(image)
    for top in range(0, height, 256):  # Em faixas: a página inteira ocuparia nove cópias.
        rows = min(256, height - top)
        near = [
            padded[top + y : top + y + rows, x : x + width] for y in range(3) for x in range(3)
        ]
        clean[top : top + rows] = np.partition(np.stack(near), 4, axis=0)[4]
    return clean


def _read(api, tesserocr, image, dpi: int, seconds: float) -> list[list] | None:
    """Palavras com posição, ou `None` quando o tempo acabou no meio da leitura."""

    height, width = image.shape
    api.SetImageBytes(image.tobytes(), width, height, 1, width)
    api.SetSourceResolution(dpi)
    # Sujeira pode prender o motor em uma página só; as seguintes não podem pagar por isso.
    if not api.Recognize(max(1, round(seconds * 1000))):
        return None
    iterator = api.GetIterator()
    words, line = [], -1
    if iterator is None:
        return words
    level = tesserocr.RIL
    for item in tesserocr.iterate_level(iterator, level.WORD):
        if item.IsAtBeginningOf(level.TEXTLINE):
            line += 1
        try:
            text = item.GetUTF8Text(level.WORD).strip()
            box = item.BoundingBox(level.WORD)
        except RuntimeError:
            continue
        if text and box:
            words.append([text, round(item.Confidence(level.WORD)), *box, line])
    return words


def _lying(words: list[list]) -> bool:
    """O motor lê folha deitada, mas devolve palavras mais altas do que largas."""

    long = [word for word in words if len(word[0]) > 3]
    return sum(word[5] - word[3] > word[4] - word[2] for word in long) * 2 > len(long)


def _score(words: list[list]) -> float:
    letters = [word[1] for word in words if any(char.isalnum() for char in word[0])]
    return sum(letters) / len(letters) if letters else 0.0


def _missed(found: list[list], again: list[list]) -> list[list]:
    """Palavras que só a segunda leitura viu, em linhas próprias."""

    def overlaps(word, other) -> bool:
        width = min(word[4], other[4]) - max(word[2], other[2])
        height = min(word[5], other[5]) - max(word[3], other[3])
        return width > 0 and height > 0

    first = max((word[6] for word in found), default=-1) + 1
    return [
        [*word[:6], first + word[6]]
        for word in again
        if not any(overlaps(word, other) for other in found)
    ]


def _best_reading(api, tesserocr, np, image, dpi: int) -> list[list]:
    limit = time.monotonic() + PAGE_SECONDS
    grain = np.median(np.abs(np.diff(image.astype(np.int16), axis=1)))
    # Primeiro como veio; depois sem chuvisco; por fim de cabeça para baixo.
    attempts = [(True, 0), (True, 2)] if grain >= 5 else [(False, 0), (True, 0), (False, 2)]
    best: list[list] = []
    seen = None
    cut = False
    while attempts:
        if time.monotonic() > limit:  # Sobrou jeito de ler que não foi tentado.
            cut = True
            break
        smooth, turns = attempts.pop(0)
        # 2 = limiar por região, que aguenta fundo irregular.
        api.SetVariable("thresholding_method", "2" if smooth else "0")
        view = np.rot90(image, turns)
        view = _smooth(view, np) if smooth else view
        words = _read(api, tesserocr, view, dpi, limit - time.monotonic())
        if words is None:
            cut = True
            continue
        if _lying(words) and not turns:  # As posições só servem com a folha em pé.
            attempts = [(smooth, 1), (smooth, 3)]
            continue
        if not best or _score(words) * len(words) ** 0.5 > _score(best) * len(best) ** 0.5:
            best, seen = words, view
        if _score(best) >= GOOD_CONFIDENCE:
            break
    # A melhor leitura pode ser a que o tempo cortou; o que sobrou só vale se for boa.
    if not best or (cut and _score(best) < GOOD_CONFIDENCE):
        return []
    # O motor deixa de lado uma coluna curta longe das outras, como as respostas de um formulário.
    api.SetPageSegMode(tesserocr.PSM.SINGLE_BLOCK)
    again = _read(api, tesserocr, seen, dpi, PAGE_SECONDS)
    api.SetPageSegMode(tesserocr.PSM.AUTO)
    # Sem a segunda leitura não dá para saber se falta algo: ilegível é melhor do que incompleta.
    return [] if again is None else best + _missed(best, again)


def main() -> int:
    data_dir, languages, pages, seconds = sys.argv[1:5]
    _limit_resources(int(seconds))
    content = sys.stdin.buffer.read()

    import numpy as np
    import pypdfium2
    import pypdfium2.raw as raw
    import tesserocr

    deadline = time.monotonic() + int(seconds)
    document = pypdfium2.PdfDocument(content)
    api = tesserocr.PyTessBaseAPI(path=data_dir, lang=languages, psm=tesserocr.PSM.AUTO)
    # A partir daqui, uma parada é culpa da página que estava sendo lida.
    print('{"ready": true}', flush=True)
    for number in map(int, pages.split(",")):
        if time.monotonic() > deadline:
            break
        try:
            page = document[number - 1]
            image, dpi = _render(page)
            words = _best_reading(api, tesserocr, np, image, dpi)
            result = {"number": number, "words": words, "dpi": _source_dpi(page, raw)}
        except Exception:
            result = {"number": number, "failed": True}
        sys.stdout.buffer.write(json.dumps(result).encode("ascii") + b"\n")
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
