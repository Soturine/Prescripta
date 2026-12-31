"""Leitura mínima de planilha .xlsx, só com a biblioteca padrão.

Devolve o texto das células e nada mais: sem fórmula, macro, vínculo externo ou formatação.
"""

from __future__ import annotations

import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

MAX_EXPANDED_BYTES = 60_000_000
_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_LINK = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

# Número inteiro fica como int: é assim que o Excel guarda uma data.
Cell = str | int
Row = tuple[int, dict[int, Cell]]


class SpreadsheetError(ValueError):
    pass


def read_sheets(raw: bytes) -> list[list[Row]]:
    """Linhas de cada aba, com o número que a pessoa vê no Excel."""

    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_EXPANDED_BYTES:
                raise SpreadsheetError("A planilha é grande demais depois de descompactada.")
            shared = (
                [_text(item) for item in _xml(archive, "xl/sharedStrings.xml")]
                if "xl/sharedStrings.xml" in archive.namelist()
                else []
            )
            targets = {
                link.attrib["Id"]: link.attrib["Target"]
                for link in _xml(archive, "xl/_rels/workbook.xml.rels")
            }
            return [
                _rows(_xml(archive, posixpath.join("/xl", targets[sheet.attrib[_LINK]])), shared)
                for sheet in _xml(archive, "xl/workbook.xml").iter(f"{_MAIN}sheet")
            ]
    except SpreadsheetError:
        raise
    except (
        zipfile.BadZipFile,
        ET.ParseError,
        LookupError,
        ValueError,
        NotImplementedError,
        RuntimeError,
        EOFError,
    ) as exc:
        raise SpreadsheetError("A planilha não pôde ser lida. Baixe o arquivo de novo.") from exc


def _xml(archive: zipfile.ZipFile, name: str) -> ET.Element:
    content = archive.read(name.lstrip("/"))
    # Uma planilha legítima não traz DTD; UTF-16 esconderia o DTD desta busca.
    if b"\x00" in content or b"<!DOCTYPE" in content or b"<!ENTITY" in content:
        raise SpreadsheetError("A planilha não pôde ser lida: contém XML não permitido.")
    return ET.fromstring(content)


def _text(item: ET.Element) -> str:
    """Texto da célula, inclusive dividido em trechos, sem a leitura fonética."""

    runs = [item, *item.findall(f"{_MAIN}r")]
    return "".join(run.findtext(f"{_MAIN}t") or "" for run in runs)


def _rows(sheet: ET.Element, shared: list[str]) -> list[Row]:
    return [
        (
            int(row.attrib["r"]),
            {
                _column(cell.attrib["r"]): value
                for cell in row.iter(f"{_MAIN}c")
                if (value := _value(cell, shared)) != ""
            },
        )
        for row in sheet.iter(f"{_MAIN}row")
    ]


def _column(reference: str) -> int:
    index = 0
    for letter in re.sub(r"\d", "", reference):
        index = index * 26 + ord(letter) - 64
    return index - 1


def _value(cell: ET.Element, shared: list[str]) -> Cell:
    kind = cell.get("t", "n")
    inline = cell.find(f"{_MAIN}is")
    if inline is not None:
        return _text(inline)
    value = cell.findtext(f"{_MAIN}v") or ""
    if kind == "s" and value:
        return shared[int(value)]
    if kind == "n" and re.fullmatch(r"[0-9]{1,15}", value):
        return int(value)
    return value
