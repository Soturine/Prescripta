"""Ordem de leitura: coluna de texto se lê até o fim; linha de tabela nunca se separa do valor."""

from __future__ import annotations

import time

import pytest

from app.services.page_layout import Word, arrange, place

LEFT = [
    "Paciente relata melhora da dor",
    "lombar depois das sessões. Nega",
    "alergia a penicilina. Alergia a",
    "dipirona confirmada em 2019 por",
    "reação na pele.",
]
RIGHT = [
    "Em uso de losartana 50 mg pela",
    "manhã. Mãe com diabetes tipo 2",
    "e pai hipertenso. Orientada a",
    "manter caminhada diária e a",
    "voltar em trinta dias.",
]


def _side_by_side(left: list[str], right: list[str], gap: int = 6) -> list[str]:
    width = max(map(len, left)) + gap
    return [a.ljust(width) + b for a, b in zip(left, right, strict=True)]


def _text(rows: list[str]) -> tuple[list[str], int]:
    pieces, columns = arrange(rows)
    return [rows[row][start:end].strip() for row, start, end in pieces], columns


def test_two_columns_of_prose_are_read_one_after_the_other() -> None:
    rows = ["Relatório de atendimento fictício, página 1 de 1, sem valor clínico algum", "",
            *_side_by_side(LEFT, RIGHT), "", "Documento fictício."]  # fmt: skip
    text, columns = _text(rows)
    assert columns == 2
    assert [line for line in text if line] == [rows[0], *LEFT, *RIGHT, rows[-1]]


def test_two_lists_with_their_own_headings_do_not_mix() -> None:
    rows = _side_by_side(
        ["Alergias:", "- dipirona", "- ibuprofeno"],
        ["Medicações em uso:", "- enalapril 10 mg", "- metformina 850 mg"],
        gap=20,
    )
    text, _ = _text(rows)
    assert text[:3] == ["Alergias:", "- dipirona", "- ibuprofeno"]
    assert text[3] == "Medicações em uso:"


def test_a_table_row_keeps_exam_value_and_unit_together() -> None:
    rows = [
        "Exame            Resultado   Unidade    Referência",
        "Creatinina       1,2         mg/dL      0,7 a 1,3",
        "Potássio         5,1         mEq/L      3,5 a 5,0",
        "Sódio            138         mEq/L      135 a 145",
        "Ureia            32          mg/dL      10 a 50",
    ]
    assert _text(rows) == (rows, 1)


def test_name_and_value_pairs_stay_in_their_lines() -> None:
    rows = [
        "Hemoglobina glicada em jejum      7,8 %",
        "Clearance de creatinina           <60 mL/min",
        "Hormônio estimulante da tireoide  4,1 mUI/L",
        "Triglicerídeos após doze horas    180 mg/dL",
    ]
    assert _text(rows) == (rows, 1)


def test_every_character_survives_whatever_the_shape() -> None:
    rows = [*_side_by_side(LEFT, RIGHT), "x" * 70, "", "  a    b", *_side_by_side(RIGHT, LEFT, 9)]
    text, _ = _text(rows)
    assert sorted("".join(text).replace(" ", "")) == sorted("".join(rows).replace(" ", ""))


def _words(rows: list[tuple[float, str]], y: float, slope: float = 0.0) -> list[Word]:
    result, line = [], 0
    for index, (x, text) in enumerate(rows):
        left = x
        for token in text.split():
            right = left + 10 * len(token)
            top = y + slope * left
            result.append(Word(token, 95, left, top, right, top + 20, line + index))
            left = right + 10
    return result


def test_a_tilted_scan_keeps_each_value_in_its_row() -> None:
    table = [("Creatinina", "1,2", "mg/dL"), ("Potássio", "5,1", "mEq/L"), ("Sódio", "138", "mE")]
    words = []
    for number, (exam, value, unit) in enumerate(table):
        found = _words([(100, exam), (900, value), (1500, unit)], 100 + 30 * number, slope=0.03)
        words += [word._replace(line=word.line + 3 * number) for word in found]
    long_line = "linha comprida que mostra a inclinação da folha inteira sem nenhuma lacuna no meio"
    words += [word._replace(line=99) for word in _words([(100, long_line)], 300, slope=0.03)]
    rows, spans = place(words)
    assert [row.split() for row in rows[:3]] == [list(item) for item in table]
    assert all(rows[row][start:end] == word.text for word, (row, start, end) in spans)


def test_a_few_short_straight_lines_are_not_tilted_to_fit_together() -> None:
    lines = ["Alergias:", "Penicilina e dipirona", "Nega asma", "Retorno em 30 dias"]
    words = []
    for index, text in enumerate(lines):
        words += [word._replace(line=index) for word in _words([(100, text)], 100 + 24 * index)]
    rows, _spans = place(words)
    assert rows == lines


def test_strange_pages_stay_fast() -> None:
    started = time.perf_counter()
    arrange([("a  " * 500) for _ in range(3000)])
    arrange([" " * (n % 50) + "x" for n in range(3000)])
    assert time.perf_counter() - started < 3


@pytest.mark.parametrize("slope", [-0.05, -0.02, 0.0, 0.035, 0.05])
def test_a_crooked_table_keeps_each_result_beside_its_exam(slope: float) -> None:
    table = [("Creatinina", "1,4", "mg/dL"), ("Ureia", "38", "mg/dL"), ("TSH", "2,35", "mUI/L"),
             ("Albumina", "3,9", "g/dL"), ("Sódio", "139", "mEq/L")]  # fmt: skip
    words = []
    for index, cells in enumerate(table):
        for text, left in zip(cells, (200, 900, 1300), strict=True):
            top = 300 + 75 * index + slope * left
            # Cada célula é uma linha para o motor, então nenhuma mostra a inclinação sozinha.
            words.append(Word(text, 95, left, top, left + 22 * len(text), top + 40, len(words)))
    rows, _spans = place(words)
    assert [tuple(row.split()) for row in rows] == table


def test_the_distance_on_paper_becomes_the_distance_in_the_row() -> None:
    cells = [(150, "Creatinina"), (450, "1,2 mg/dL"), (800, "0,7")]
    rows, spans = place(_words(cells, 100))
    assert rows == ["Creatinina" + " " * 20 + "1,2 mg/dL" + " " * 26 + "0,7"]
    assert [piece for _word, piece in spans] == [(0, 0, 10), (0, 30, 33), (0, 34, 39), (0, 65, 68)]


def test_close_words_get_one_space_and_a_gap_of_a_column_does_not() -> None:
    def second_at(left: float) -> str:
        first, second = _words([(100, "Nega")], 100), _words([(left, "asma")], 100)
        return place(first + second)[0][0]

    assert second_at(164) == "Nega asma"
    assert second_at(170) == "Nega   asma"


def _columns(rows: list[tuple[str, str]]) -> int:
    return arrange([left.ljust(40) + right for left, right in rows])[1]


PROSE = ("relata dor ao caminhar", "nega febre desde ontem")


def test_columns_of_prose_need_enough_rows_and_enough_words() -> None:
    assert _columns([PROSE] * 4) == 2
    assert _columns([PROSE] * 3) == 1
    assert _columns([("dor lombar baixa", "sem febre hoje")] * 4) == 2
    assert _columns([("dor lombar", "sem febre")] * 4) == 1


def test_numbers_in_half_of_a_column_make_it_a_table() -> None:
    numbered = (PROSE[0], "12 mg por dia")
    assert _columns([PROSE, PROSE, PROSE, numbered]) == 2
    assert _columns([PROSE, PROSE, numbered, numbered]) == 1


def test_a_footer_after_a_blank_line_is_not_part_of_the_last_column() -> None:
    longer = [PROSE] * 4 + [("", "voltar em trinta dias")]
    rows = [left.ljust(40) + right for left, right in longer]
    text, columns = _text([*rows, "", "Documento fictício."])
    assert columns == 2
    assert [line for line in text if line] == (
        [PROSE[0]] * 4 + [PROSE[1]] * 4 + ["voltar em trinta dias", "Documento fictício."]
    )
