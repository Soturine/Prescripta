"""Ingestão de arquivo clínico: valida, isola o parsing e devolve texto por página com cobertura."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.services.page_layout import arrange
from app.services.scanned_pages import worker_environment

MAX_FILE_BYTES = 10 * 1024 * 1024
PARSE_TIMEOUT_SECONDS = 25
PAGE_BREAK = "\f"
_WORKER = Path(__file__).with_name("pdf_text_worker.py")

ERROR_MESSAGES = {
    "encoding": "Conteúdo base64 inválido.",
    "size": "Arquivo vazio ou acima de 10 MB.",
    "type": "O conteúdo não é um PDF.",
    "encrypted": "PDF protegido por senha não é aceito.",
    "active_content": "PDF com script, anexo ou ação automática não é aceito.",
    "malformed": "PDF malformado ou ilegível.",
    "timeout": "O PDF excedeu o tempo ou a memória permitidos para leitura.",
}


class DocumentIngestionError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(ERROR_MESSAGES[code])
        self.code = code


@dataclass(frozen=True)
class IngestedDocument:
    content: bytes
    sha256: str
    text: str
    pages_total: int
    page_manifest: list[dict[str, Any]]


def ingest_pdf(content_base64: str) -> IngestedDocument:
    if len(content_base64) > MAX_FILE_BYTES * 4 // 3 + 8:
        raise DocumentIngestionError("size")
    try:
        content = base64.b64decode(content_base64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise DocumentIngestionError("encoding") from exc
    if not content or len(content) > MAX_FILE_BYTES:
        raise DocumentIngestionError("size")
    # A assinatura pode vir após poucos bytes; nome e extensão informados nunca são usados.
    if b"%PDF-" not in content[:1024]:
        raise DocumentIngestionError("type")
    parsed = _run_worker(content)
    if "error" in parsed:
        raise DocumentIngestionError(parsed["error"])
    pages = [_in_reading_order(page) for page in parsed["pages"]]
    return IngestedDocument(
        content=content,
        sha256=hashlib.sha256(content).hexdigest(),
        text=PAGE_BREAK.join(page["text"] for page in pages),
        pages_total=parsed["pages_total"],
        page_manifest=[
            {"characters": len(page["text"])}
            | {key: value for key, value in page.items() if key != "text"}
            for page in pages
        ],
    )


def _in_reading_order(page: dict[str, Any]) -> dict[str, Any]:
    rows = page["text"].splitlines()
    pieces, columns = arrange(rows)
    if columns == 1:
        return page
    text = "\n".join(rows[row][start:end].strip() for row, start, end in pieces)
    return page | {"text": text, "columns": columns}


def _run_worker(content: bytes) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            [sys.executable, "-I", str(_WORKER)],
            env=worker_environment(),
            input=content,
            capture_output=True,
            timeout=PARSE_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise DocumentIngestionError("timeout") from exc
    if completed.returncode != 0 or not completed.stdout:
        raise DocumentIngestionError("timeout")
    return json.loads(completed.stdout)


def from_image(manifest: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Páginas cujo texto veio de imagem, lido aqui ou por quem digitalizou."""

    return {
        page["number"]: page
        for page in manifest
        if page["status"] == "read_from_image" or page.get("text_from_scan")
    }


def page_coverage(pages_total: int, manifest: list[dict[str, Any]]) -> dict[str, Any]:
    by_status: dict[str, list[int]] = {}
    for page in manifest:
        by_status.setdefault(page["status"], []).append(page["number"])
    unread = pages_total - len(manifest)
    return {
        "pages_total": pages_total,
        "pages_processed": len(by_status.get("processed", []))
        + len(by_status.get("read_from_image", [])),
        "pages_from_image": sorted(from_image(manifest)),
        "pages_unreadable": by_status.get("unreadable", []),
        "pages_in_columns": [page["number"] for page in manifest if page.get("columns", 1) > 1],
        "pages_needing_ocr": by_status.get("needs_ocr", []),
        "pages_empty": by_status.get("empty", []),
        "pages_failed": by_status.get("failed", []),
        "pages_truncated": by_status.get("truncated", []),
        "pages_not_read": unread,
        "complete": not unread
        and not by_status.keys() & {"needs_ocr", "unreadable", "failed", "truncated"},
    }
