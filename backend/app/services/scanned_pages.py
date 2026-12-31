"""Leitura local de páginas digitalizadas. O resultado é sempre material a conferir."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from statistics import fmean

from app.core.config import settings
from app.services.page_layout import Word, arrange, place

LANGUAGES = ("por", "eng", "spa")
SECONDS_PER_REQUEST = 40
PAGES_PER_REQUEST = 30
# Página abaixo da primeira nota não vira texto; palavra abaixo da segunda é marcada como incerta.
UNREADABLE_BELOW = 55
UNCERTAIN_BELOW = 80
_MAX_WORDS = 5000
# Sujeira lida com nota alta. Solta entre duas colunas, juntaria uma à outra. "+" e "-" respondem
# exame e ficam.
_SPECKS = "|¦!'\"`´.,:;_~^/\\"
_WORKER = Path(__file__).with_name("ocr_worker.py")
# Cada leitura ocupa um núcleo por segundos; mais que isto deixaria a API sem resposta.
_slots = threading.BoundedSemaphore(2)

MESSAGES = {
    "ocr_unavailable": "A leitura de páginas digitalizadas não está instalada neste servidor.",
    "ocr_busy": "Outras páginas estão sendo lidas agora. Tente de novo em instantes.",
    "ocr_failed": "Não foi possível ler as páginas digitalizadas.",
}


class ScanError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(MESSAGES[code])
        self.code = code


@dataclass(frozen=True)
class ScannedPage:
    text: str
    status: str
    confidence: int = 0
    dpi: int | None = None
    columns: int = 1
    # Trechos do texto da página em que o motor teve dúvida.
    uncertain: list[list[int]] = field(default_factory=list)

    def manifest(self, number: int) -> dict:
        return {
            "number": number,
            "status": self.status,
            "characters": len(self.text),
            "confidence": self.confidence,
            "dpi": self.dpi,
            "columns": self.columns,
            "uncertain": self.uncertain,
        }


def available() -> bool:
    folder = Path(settings.ocr_data_dir)
    return all((folder / f"{language}.traineddata").is_file() for language in LANGUAGES)


def worker_environment() -> dict[str, str]:
    """O leitor de arquivo não confiável não recebe segredos da aplicação."""

    keep = ("SYSTEMROOT", "PATH", "LD_LIBRARY_PATH", "TEMP", "TMP")
    return {name: os.environ[name] for name in keep if name in os.environ} | {
        "OMP_THREAD_LIMIT": "1",
        "OPENBLAS_NUM_THREADS": "1",
    }


def read(content: bytes, pages: list[int]) -> dict[int, ScannedPage]:
    """Lê o que couber no tempo. Página ausente do resultado continua pendente."""

    if not available():
        raise ScanError("ocr_unavailable")
    if not _slots.acquire(timeout=5):
        raise ScanError("ocr_busy")
    try:
        output = _run(content, pages[:PAGES_PER_REQUEST])
    finally:
        _slots.release()
    found = _answers(output)
    if not found:
        raise ScanError("ocr_failed")
    return {number: page for number, page in found.items() if number in pages}


def _answers(output: bytes) -> dict[int, ScannedPage]:
    found = {}
    for line in output.splitlines():
        try:
            result = json.loads(line)
            found[int(result["number"])] = _page(result)
        except (ValueError, KeyError, TypeError):  # Aviso de início ou linha cortada pelo tempo.
            continue
    return found


def _run(content: bytes, pages: list[int]) -> bytes:
    command = [
        sys.executable,
        "-I",
        str(_WORKER),
        str(Path(settings.ocr_data_dir).resolve()),
        "+".join(LANGUAGES),
        ",".join(map(str, pages)),
        str(SECONDS_PER_REQUEST),
    ]
    try:
        done = subprocess.run(
            command,
            input=content,
            capture_output=True,
            timeout=SECONDS_PER_REQUEST + 20,
            check=False,
            env=worker_environment(),
        )
        output, stopped = done.stdout, done.returncode != 0
    except subprocess.TimeoutExpired as exc:
        output, stopped = exc.stdout or b"", True
    if stopped and b'"ready"' in output:
        # A página que derrubou ou prendeu o leitor não pode segurar as seguintes para sempre.
        answered = _answers(output)
        broken = next((number for number in pages if number not in answered), None)
        if broken is not None:
            output += f'\n{{"number": {broken}, "failed": true}}\n'.encode()
    return output


def _touches_text(speck: Word, words: list[Word]) -> bool:
    """Pontuação de verdade fica encostada em uma palavra da mesma linha."""

    return any(
        word.text.strip(_SPECKS)
        and min(word.bottom, speck.bottom) > max(word.top, speck.top)
        and max(word.left - speck.right, speck.left - word.right) < word.bottom - word.top
        for word in words
    )


def _page(result: dict) -> ScannedPage:
    if result.get("failed"):
        return ScannedPage("", "unreadable")
    words = [
        Word(str(text).replace("\f", " "), float(confidence), *map(float, box), int(line))
        for text, confidence, *box, line in result["words"][:_MAX_WORDS]
    ]
    # Sujeira costuma virar traço ou aspas soltas; marcador de lista legível tem nota alta.
    words = [
        word
        for word in words
        if any(map(str.isalnum, word.text)) or word.confidence >= UNCERTAIN_BELOW
    ]
    words = [word for word in words if word.text.strip(_SPECKS) or _touches_text(word, words)]
    letters = [word.confidence for word in words if any(map(str.isalnum, word.text))]
    confidence = round(fmean(letters)) if letters else 0
    dpi = result.get("dpi")
    if confidence < UNREADABLE_BELOW:
        return ScannedPage("", "unreadable", confidence, dpi)
    rows, spans = place(words)
    pieces, columns = arrange(rows)
    offsets, text = {}, ""
    for row, start, end in pieces:
        if text:
            text += "\n"
        offsets.setdefault(row, []).append((start, end, len(text)))
        text += rows[row][start:end].rstrip()
    uncertain = sorted(
        [base + first - start, base + last - start]
        for word, (row, first, last) in spans
        if word.confidence < UNCERTAIN_BELOW
        for start, end, base in offsets[row]
        if start <= first < end
    )
    return ScannedPage(text, "read_from_image", confidence, dpi, columns, uncertain)
