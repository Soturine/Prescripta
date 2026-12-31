"""Processo isolado que extrai texto de um PDF não confiável.

Lê os bytes em stdin e escreve um único JSON em stdout. Não importa nada da aplicação, não acessa
rede nem banco e nunca executa conteúdo do documento. O processo pai impõe o tempo máximo; em Linux
este processo também limita a própria memória e CPU.
"""

from __future__ import annotations

import io
import json
import sys

MAX_PAGES = 300
MAX_CHARACTERS = 500_000
# Imagens que cobrem meia folha com pouco texto por cima: carimbo digital sobre página digitalizada.
SCAN_SHARE = 0.5
FEW_CHARACTERS = 200


def _limit_resources() -> None:
    try:
        import resource
    except ImportError:  # Windows: resta o tempo máximo do processo pai.
        return
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))


def _resolve(value):
    return value.get_object() if hasattr(value, "get_object") else value


def _action_is_active(action) -> bool:
    action = _resolve(action)
    return hasattr(action, "get") and str(action.get("/S")) in {
        "/JavaScript",
        "/Launch",
        "/SubmitForm",
        "/ImportData",
    }


def _has_active_content(reader, pages) -> bool:
    root = _resolve(reader.trailer["/Root"])
    names = _resolve(root.get("/Names")) or {}
    if "/JavaScript" in names or "/EmbeddedFiles" in names or "/AA" in root:
        return True
    if _action_is_active(root.get("/OpenAction")):
        return True
    for page in pages:
        if "/AA" in page:
            return True
        for annotation in _resolve(page.get("/Annots")) or []:
            annotation = _resolve(annotation)
            if not hasattr(annotation, "get"):
                continue
            if str(annotation.get("/Subtype")) in {"/FileAttachment", "/RichMedia", "/Movie"}:
                return True
            if "/AA" in annotation or _action_is_active(annotation.get("/A")):
                return True
    return False


def _has_images(holder, depth: int = 0) -> bool:
    """Imagem na página ou dentro de um grupo dela, como alguns digitalizadores gravam."""

    resources = _resolve(holder.get("/Resources")) or {}
    objects = _resolve(resources.get("/XObject")) or {}
    items = [_resolve(objects[name]) for name in objects]
    return any(str(item.get("/Subtype")) == "/Image" for item in items) or (
        depth < 4
        and any(
            str(item.get("/Subtype")) == "/Form" and _has_images(item, depth + 1) for item in items
        )
    )


def _image_share(document, index: int) -> float:
    """Parte da folha coberta por imagens; zero quando não dá para medir."""

    if document is None:
        return 0.0
    try:
        import pypdfium2.raw as raw

        page = document[index]
        width, height = page.get_size()
        images = [raw.FPDF_PAGEOBJ_IMAGE]
        area = 0.0
        # A folha pode vir em várias faixas, ou em um grupo: aí vale o espaço que o grupo ocupa.
        for item in page.get_objects(filter=[*images, raw.FPDF_PAGEOBJ_FORM], max_depth=1):
            if item.type == raw.FPDF_PAGEOBJ_FORM and not any(
                page.get_objects(filter=images, form=item)
            ):
                continue
            left, bottom, right, top = item.get_bounds()
            across = min(right, width) - max(left, 0)
            down = min(top, height) - max(bottom, 0)
            area += max(across, 0) * max(down, 0)
        return min(area / (width * height), 1.0)
    except Exception:
        return 0.0


def _open_for_images(data: bytes):
    try:
        import pypdfium2

        return pypdfium2.PdfDocument(data)
    except Exception:  # Ausente na demonstração do navegador.
        return None


def _page_text(page) -> str:
    try:
        # `layout` mantém valor, unidade e referência na mesma linha da tabela. Texto girado não é
        # descartado: perder uma página em silêncio é pior do que ler fora de ordem.
        text = page.extract_text(extraction_mode="layout", layout_mode_strip_rotated=False)
    except Exception:
        text = ""
    return text if text.strip() else page.extract_text()


def extract(data: bytes) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data), strict=False)
    if reader.is_encrypted:
        return {"error": "encrypted"}
    total = len(reader.pages)
    if total == 0:
        return {"error": "malformed"}
    selected = [reader.pages[index] for index in range(min(total, MAX_PAGES))]
    if _has_active_content(reader, selected):
        return {"error": "active_content"}
    pages, used = [], 0
    images = _open_for_images(data)
    for number, page in enumerate(selected, start=1):
        if used >= MAX_CHARACTERS:
            break
        try:
            text = "\n".join(line.rstrip() for line in _page_text(page).splitlines())
        except Exception:
            pages.append({"number": number, "status": "failed", "text": ""})
            continue
        text = text.replace("\f", "\n").replace("\x00", "").strip("\n")
        status = "processed"
        if not text.strip():
            status = "needs_ocr" if _has_images(page) else "empty"
        elif used + len(text) > MAX_CHARACTERS:
            text, status = text[: MAX_CHARACTERS - used], "truncated"
        used += len(text)
        entry = {"number": number, "status": status, "text": text}
        if status == "processed" and _has_images(page):
            if _image_share(images, number - 1) >= SCAN_SHARE:
                # Muito texto: a digitalização já trouxe uma leitura, de qualidade desconhecida.
                few = len(text.strip()) < FEW_CHARACTERS
                entry |= {"status": "needs_ocr"} if few else {"text_from_scan": True}
        pages.append(entry)
    return {"pages_total": total, "pages": pages}


def main() -> int:
    _limit_resources()
    try:
        result = extract(sys.stdin.buffer.read())
    except Exception:
        result = {"error": "malformed"}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
