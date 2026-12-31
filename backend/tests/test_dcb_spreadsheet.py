"""Planilha oficial da DCB: lê o que a Anvisa publica sem adivinhar o que veio estragado.

As linhas são fictícias e repetem os defeitos vistos no arquivo da IN 473/2026.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.cli.dcb import main
from app.database.models import AuditEventModel, DcbEntryModel, DcbReleaseModel
from app.services import dcb_spreadsheet
from app.services.dcb_registry import DcbError, read_dcb

NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEADER = ["Nº DCB ", "DENOMINAÇÃO COMUM BRASILEIRA", "Nº CAS", "CLASSIFICAÇÃO", "HISTÓRICO"]


def _serial(year: int, month: int, day: int) -> int:
    return (date(year, month, day) - date(1899, 12, 30)).days


def _sheet(rows: list[list[str | int | None]], shared: list[str]) -> str:
    lines = []
    for number, row in enumerate(rows, start=1):
        cells = []
        for letter, value in zip("ABCDE", row, strict=False):
            if isinstance(value, int):
                cells.append(f'<c r="{letter}{number}" s="1"><v>{value}</v></c>')
            elif value is not None:
                shared.append(value)
                cells.append(f'<c r="{letter}{number}" t="s"><v>{len(shared) - 1}</v></c>')
        lines.append(f'<row r="{number}">{"".join(cells)}</row>')
    return f"<worksheet {NS}><sheetData>{''.join(lines)}</sheetData></worksheet>"


def _xlsx(*sheets: list[list[str | int | None]], extra: dict[str, str] | None = None) -> bytes:
    shared: list[str] = []
    files = {
        f"xl/worksheets/sheet{index}.xml": _sheet(rows, shared)
        for index, rows in enumerate(sheets, start=1)
    }
    numbers = range(1, len(sheets) + 1)
    entries = "".join(f'<sheet name="P{n}" sheetId="{n}" r:id="rId{n}"/>' for n in numbers)
    links = "".join(
        f'<Relationship Id="rId{n}" Type="{REL}/worksheet" Target="worksheets/sheet{n}.xml"/>'
        for n in numbers
    )
    files["xl/workbook.xml"] = (
        f'<workbook {NS} xmlns:r="{REL}"><sheets>{entries}</sheets></workbook>'
    )
    files["xl/_rels/workbook.xml.rels"] = (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f"{links}</Relationships>"
    )
    # O Excel divide em trechos o texto com formatação no meio.
    items = "".join(
        f"<si><r><t>{escape(text[:2])}</t></r><r><t>{escape(text[2:])}</t></r></si>"
        for text in shared
    )
    files["xl/sharedStrings.xml"] = f"<sst {NS}>{items}</sst>"
    files.update(extra or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _official(*rows: list[str | int | None]) -> bytes:
    return _xlsx([["LISTA DCB - CONSOLIDADA"], HEADER, *rows], [])


def _cas(value: str | int | None) -> str | None:
    [entry] = read_dcb(_official(["1", "substância fictícia", value, "IFA", "Consolidada"])).entries
    return entry.cas


def test_official_layout_with_title_row_and_empty_second_sheet() -> None:
    reading = read_dcb(_official([1, "ácido fictício", "7732-18-5", "IFA", "Consolidada"]))
    [entry] = reading.entries
    assert (entry.number, entry.name, entry.cas) == ("00001", "ácido fictício", "7732-18-5")
    assert reading.repaired_cas == reading.blank_cas == ()


def test_history_only_rows_are_not_substances() -> None:
    reading = read_dcb(
        _official(
            ["1", "a fictícia", "[Ref. 1]", "IFA", "Consolidada"],
            [None, None, None, None, 'Adequação da nomenclatura de "x" para "a fictícia"'],
            ["2", "b fictícia", "Ref. 11", "PM", "Incluída"],
        )
    )
    assert [(entry.number, entry.cas) for entry in reading.entries] == [
        ("00001", None),
        ("00002", None),
    ]
    assert reading.blank_cas == ()


def test_cas_turned_into_a_date_is_restored_when_the_check_digit_agrees() -> None:
    assert _cas(_serial(2181, 4, 6)) == "2181-04-6"
    assert _cas(_serial(1977, 10, 2)) == "1977-10-2"


@pytest.mark.parametrize("typed", ["9001-75-6.", "9001\u201175\u20116"])
def test_punctuation_slips_in_cas_are_fixed(typed: str) -> None:
    assert _cas(typed) == "9001-75-6"


@pytest.mark.parametrize(
    "value",
    [
        "78-81-8",  # dígito verificador errado
        "1119-361-12-4",
        "108-05-04",
        _serial(4344, 5, 3),
        _serial(2181, 4, 16),  # dia com dois algarismos nunca foi um dígito verificador
        _serial(1957, 10, 3),  # 57-10-3 lido como ano de 1957
        99_999_999,
    ],
)
def test_a_cas_that_cannot_be_proved_is_left_blank_and_reported(value: str | int) -> None:
    reading = read_dcb(_official(["7", "substância fictícia", value, "IFA", "Consolidada"]))
    assert reading.entries[0].cas is None
    [note] = reading.blank_cas
    assert note.startswith("00007 substância fictícia: ")


def test_many_unreadable_cas_mean_a_damaged_file() -> None:
    rows = [[str(n), f"fictícia {n}", "78-81-8", "IFA", "x"] for n in range(1, 12)]
    with pytest.raises(DcbError, match="11 números CAS ilegíveis"):
        read_dcb(_official(*rows))


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ([None, "sem número", None], "linha 3: número DCB inválido"),
        (["5", None, None], "linha 3: nome ausente"),
        (["5", None, "7732-18-5"], "linha 3: nome ausente"),
    ],
)
def test_number_and_name_stay_mandatory(row: list[str | int | None], message: str) -> None:
    with pytest.raises(DcbError, match=message):
        read_dcb(_official(row, ["9", "fictícia", None]))


def test_repeated_number_is_refused() -> None:
    with pytest.raises(DcbError, match=r"linha 4: DCB 00001 repetida \(linha 3\)"):
        read_dcb(_official(["1", "a fictícia", None], [1, "b fictícia", None]))


def test_a_list_split_in_two_sheets_is_refused_instead_of_cut() -> None:
    sheet = [HEADER, ["1", "fictícia", None]]
    with pytest.raises(DcbError, match="mais de uma aba"):
        read_dcb(_xlsx(sheet, sheet))


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (b"PK\x03\x04quebrado", "planilha não pôde ser lida"),
        (_xlsx([["outra", "coisa"]]), "colunas numero"),
        (_xlsx([HEADER]), "nenhuma"),
        (
            _xlsx([HEADER], extra={"xl/sharedStrings.xml": "<!DOCTYPE x><sst/>"}),
            "planilha não pôde ser lida",
        ),
        (_xlsx([HEADER], extra={"xl/workbook.xml": "<workbook"}), "planilha não pôde ser lida"),
        (_xlsx([HEADER], extra={"xl/sharedStrings.xml": f"<sst {NS}/>"}), "não pôde ser lida"),
    ],
)
def test_a_damaged_spreadsheet_is_refused(raw: bytes, message: str) -> None:
    with pytest.raises(DcbError, match=message):
        read_dcb(raw)


def test_a_spreadsheet_that_expands_too_much_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dcb_spreadsheet, "MAX_EXPANDED_BYTES", 500)
    with pytest.raises(DcbError, match="grande demais"):
        read_dcb(_official(["1", "fictícia", None]))


def test_the_command_reports_what_it_fixed_and_what_it_left_out(
    db_session: Session, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    file = tmp_path / "lista.xlsx"
    file.write_bytes(
        _official(
            ["1", "a fictícia", _serial(2181, 4, 6), "IFA", "x"],
            ["2", "b fictícia", "78-81-8", "IFA", "x"],
        )
    )
    assert main(["import", str(file), "--version", "IN 1", "--reference", "x"], db_session) == 0
    shown = capsys.readouterr().out
    assert "CAS recuperados: 1" in shown
    assert "CAS em branco: 1" in shown
    assert "00002 b fictícia: 78-81-8" in shown
    assert db_session.scalar(select(func.count()).select_from(DcbEntryModel)) == 2
    release = db_session.scalar(select(DcbReleaseModel))
    assert release is not None and release.artifact_name == "lista.xlsx"
    details = db_session.scalar(
        select(AuditEventModel.details).where(AuditEventModel.action == "dcb.staged")
    )
    assert details is not None
    assert (details["cas_repaired"], details["cas_blank"]) == (1, 1)


def test_a_database_without_tables_gets_guidance(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    file = tmp_path / "lista.xlsx"
    file.write_bytes(_official(["1", "fictícia", None]))
    with Session(create_engine("sqlite://")) as empty:
        assert main(["import", str(file), "--version", "1", "--reference", "x"], empty) == 1
    assert "Abra o Prescripta uma vez" in capsys.readouterr().err
