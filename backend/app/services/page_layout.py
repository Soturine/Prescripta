"""Ordem de leitura de uma página representada em linhas de largura fixa.

Duas colunas de texto lidas de lado a lado misturam frases: "Nega alergia a" acaba junto do nome de
um remédio. Uma tabela lida por coluna separa o exame do valor. Aqui a página só é dividida quando
há sinal de texto corrido ou de duas listas com título; na dúvida, a linha fica inteira.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from statistics import median
from typing import NamedTuple

# Trecho de uma linha: número da linha, início e fim.
Piece = tuple[int, int, int]

GUTTER = 3
MAX_ROWS = 400
# Folha torta: procura até 3,5 graus para cada lado, em páginas que não são de texto corrido.
TILT_STEPS = 24
MAX_TILT_WORDS = 600
_VALUE = re.compile(r"^[<>≤≥~±]?\s*\d")


class Word(NamedTuple):
    text: str
    confidence: float
    left: float
    top: float
    right: float
    bottom: float
    line: int


def _mask(row: str) -> int:
    return sum(1 << index for index, char in enumerate(row) if not char.isspace())


def _gutters(occupied: int) -> list[tuple[int, int]]:
    """Faixas vazias entre textos, em posições de coluna."""

    bits = bin(occupied)[:1:-1]
    return [
        (match.start(), match.end())
        for match in re.finditer(rf"0{{{GUTTER},}}", bits)
        if match.start() > 0 and "1" in bits[: match.start()]
    ]


def _cells(row: str, gutters: list[tuple[int, int]]) -> list[tuple[int, int]]:
    edges = [0, *(edge for gutter in gutters for edge in gutter), max(len(row), 1)]
    return [
        (min(edges[index], len(row)), min(edges[index + 1], len(row)))
        for index in range(0, len(edges), 2)
    ]


def _last_row(rows: list[str], start: int, end: int, gutters: list[tuple[int, int]]) -> int:
    """Um rodapé depois de linha em branco não pertence à última coluna que sobrou."""

    last = start
    for index in range(start, end):
        filled = sum(bool(rows[index][a:b].strip()) for a, b in _cells(rows[index], gutters))
        if filled > 1 or (filled and last == index - 1):
            last = index
    return last + 1


def _reads_by_column(rows: list[str], gutters: list[tuple[int, int]]) -> bool:
    table = [[row[start:end].strip() for start, end in _cells(row, gutters)] for row in rows]
    paired = [cells for cells in table if sum(map(bool, cells)) > 1]
    columns = [[cell for cell in column if cell] for column in zip(*table, strict=True)]
    if len(paired) < 3 or not all(columns):
        return False
    if any(sum(bool(_VALUE.match(cell)) for cell in column) * 2 >= len(column)
           for column in columns[1:]):  # fmt: skip
        return False
    if any(all(cell.endswith(":") for cell in cells) for cells in paired):
        return True
    return len(paired) >= 4 and all(
        median(len(cell.split()) for cell in column) >= 3 for column in columns
    )


def arrange(rows: list[str]) -> tuple[list[Piece], int]:
    """Trechos na ordem de leitura e o maior número de colunas encontrado."""

    whole = [(index, 0, len(row)) for index, row in enumerate(rows)]
    if len(rows) > MAX_ROWS:
        return whole, 1
    masks = [_mask(row) for row in rows]
    pieces: list[Piece] = []
    columns = 1
    start = 0
    while start < len(rows):
        occupied, end = 0, start
        while end < len(rows) and _gutters(occupied | masks[end]):
            occupied |= masks[end]
            end += 1
        gutters = _gutters(occupied)
        end = _last_row(rows, start, end, gutters)
        if end - start >= 3 and _reads_by_column(rows[start:end], gutters):
            split = [_cells(row, gutters) for row in rows[start:end]]
            for column in zip(*split, strict=True):
                pieces.extend((start + index, *cell) for index, cell in enumerate(column))
            columns = max(columns, len(gutters) + 1)
            start = end
        else:
            pieces.append(whole[start])
            start += 1
    return pieces, columns


def _group(words: list[Word], slope: float, gap: float) -> list[list[Word]]:
    """Palavras da mesma altura, depois de descontada a inclinação."""

    def level(word: Word) -> float:
        return (word.top + word.bottom) / 2 - slope * word.left

    grouped: list[list[Word]] = []
    for word in sorted(words, key=level):
        if grouped and level(word) - median(map(level, grouped[-1])) <= gap:
            grouped[-1].append(word)
        else:
            grouped.append([word])
    return grouped


def _slope(words: list[Word], height: float) -> float:
    lines: dict[int, list[Word]] = {}
    for word in words:
        lines.setdefault(word.line, []).append(word)
    slopes = [
        ((last.top + last.bottom) - (first.top + first.bottom)) / 2 / (last.left - first.left)
        for first, last in ((line[0], line[-1]) for line in lines.values())
        if last.left - first.left > 15 * (first.bottom - first.top)
    ]
    if slopes:
        return median(slopes)
    if not 4 <= len(words) <= MAX_TILT_WORDS:
        return 0.0
    # Em uma tabela cada célula é uma linha solta. A inclinação certa é a que junta as palavras em
    # menos linhas; entre as que empatam, a do meio.
    steps = range(-TILT_STEPS, TILT_STEPS + 1)
    counts = {step: len(_group(words, step / 400, height * 0.3)) for step in steps}
    fewest = min(counts.values())
    if fewest > counts[0] * 0.75:
        return 0.0
    return median(step for step, count in counts.items() if count == fewest) / 400


def place(words: Iterable[Word]) -> tuple[list[str], list[tuple[Word, Piece]]]:
    """Põe palavras com posição em linhas de largura fixa, corrigindo a inclinação da folha."""

    found = [word for word in words if word.text]
    if not found:
        return [], []
    height = median(word.bottom - word.top for word in found)
    letter = max(1.0, median((word.right - word.left) / len(word.text) for word in found))
    margin = min(word.left for word in found)

    grouped = _group(found, _slope(found, height), height * 0.6)
    rows: list[str] = []
    spans: list[tuple[Word, Piece]] = []
    for number, group in enumerate(grouped):
        row, previous = "", None
        for word in sorted(group, key=lambda item: item.left):
            column = round((word.left - margin) / letter)
            if previous is not None and word.left - previous.right < letter * 2.5:
                column = len(row) + 1
            row = row.ljust(max(column, len(row) + 1 if row else 0)) + word.text
            spans.append((word, (number, len(row) - len(word.text), len(row))))
            previous = word
        rows.append(row)
    return rows, spans
