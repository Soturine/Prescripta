from __future__ import annotations

MAX_BYTES = 1_000_000
MAX_RECORDS = 2_000


class ImportFormatError(ValueError):
    """O arquivo não está no formato combinado. A mensagem diz onde, para quem vai corrigi-lo."""


def check_size(text: str) -> None:
    if len(text.encode()) > MAX_BYTES:
        raise ImportFormatError(f"O conteúdo passa do limite de {MAX_BYTES // 1000} KB por lote.")


def check_count(total: int) -> None:
    if total > MAX_RECORDS:
        raise ImportFormatError(f"O lote tem mais de {MAX_RECORDS} itens. Divida o arquivo.")
