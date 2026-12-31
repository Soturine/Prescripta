from __future__ import annotations

import csv
import io
import json
from typing import Any


def export_csv_bytes(rows: list[dict[str, Any]], *, keep_order: bool = False) -> bytes:
    normalized = [
        {_neutral(key): _neutral(item) for key, item in _flatten(row).items()} for row in rows
    ]
    fields = dict.fromkeys(key for row in normalized for key in row)
    fieldnames = list(fields if keep_order else sorted(fields)) or ["empty"]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for row in normalized:
        writer.writerow(row)
    return output.getvalue().encode("utf-8-sig")


FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n")


def _neutral(value: Any) -> Any:
    """Impede que Excel/LibreOffice executem texto do banco como fórmula (OWASP CSV Injection).

    Só afeta texto: números continuam números, inclusive negativos.
    """

    if isinstance(value, str) and value.lstrip(" ").startswith(FORMULA_STARTS):
        return f"'{value}"
    return value


def _flatten(value: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    flattened: dict[str, Any] = {}
    for key, item in value.items():
        name = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(item, dict):
            flattened.update(_flatten(item, name))
        elif isinstance(item, list):
            flattened[name] = json.dumps(item, ensure_ascii=False, default=str)
        else:
            flattened[name] = item
    return flattened
