from __future__ import annotations

import csv
from collections.abc import Iterator
from io import StringIO

from app.integrations.adapters.errors import ImportFormatError, check_count, check_size
from app.integrations.mapping.internal_mapper import InternalMapper
from app.services.canonical_json import canonical_sha256


class CsvImporter:
    source_type = "csv"

    def __init__(self) -> None:
        self.mapper = InternalMapper()

    def import_text(self, text: str) -> list[dict]:
        records: list[dict] = []
        for row_index, row in self._rows(text):
            record_type = (row.get("record_type") or row.get("type") or "").strip().lower()
            value = row.get("value") or row.get("name") or row.get("medication") or ""
            if not value:
                continue
            if record_type in {"medication", "current_medication", "medicamento"}:
                mapped = self.mapper.medications([value])[0]
                mapped_type = "current_medication"
            elif record_type in {"condition", "condicao"}:
                mapped = self.mapper.conditions([value])[0]
                mapped_type = "condition"
            elif record_type in {"allergy", "alergia"}:
                mapped = self.mapper.allergies([value])[0]
                mapped_type = "allergy"
            else:
                mapped = {
                    "original_value": value,
                    "normalized_value": value,
                    "requires_review": True,
                }
                mapped_type = record_type or "unknown"
            records.append(
                {
                    "record_type": mapped_type,
                    "source_payload": row,
                    "mapped_payload": mapped
                    | {
                        "_lineage": {
                            "source_format": "bounded_csv_subset",
                            "adapter_version": "csv-import-v2",
                            "row": row_index,
                            "source_hash": canonical_sha256(row),
                            "human_reconciliation_required": True,
                        }
                    },
                    "confidence": float(mapped.get("confidence", 0.4)),
                }
            )
        return records

    def _rows(self, text: str) -> Iterator[tuple[int, dict[str, str | None]]]:
        check_size(text)
        reader = csv.DictReader(StringIO(text))
        try:
            columns = set(reader.fieldnames or [])
            if not columns & {"record_type", "type"} or not columns & {
                "value", "name", "medication",
            }:
                raise ImportFormatError(
                    "A primeira linha deve ter as colunas record_type e value, separadas por "
                    "vírgula."
                )
            for count, row in enumerate(reader, start=1):
                check_count(count)
                if None in row:
                    raise ImportFormatError(
                        f"A linha {reader.line_num} tem mais colunas do que o cabeçalho."
                    )
                yield reader.line_num, row
        except csv.Error as exc:
            raise ImportFormatError(
                f"A linha {reader.line_num} não pôde ser lida como CSV."
            ) from exc
