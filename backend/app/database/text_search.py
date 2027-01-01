"""Busca de texto sem acento nem caixa, igual no SQLite e no PostgreSQL.

Quem digita "conceicao" precisa achar "Conceição". O `ILIKE` do PostgreSQL diferencia o acento e o
`LIKE` do SQLite só ignora a caixa das letras sem acento. Uma tabela de troca basta para o alfabeto
latino e dispensa extensão no banco. Listas em JSON são lidas como texto.
"""

from __future__ import annotations

import json
import unicodedata
from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.exc import CompileError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.functions import FunctionElement

SQLITE_FUNCTION = "prescripta_fold"


def _bases() -> dict[str, str]:
    """Letra acentuada → letra simples, nos blocos latinos."""

    found = {}
    for code in range(0xC0, 0x250):
        base = unicodedata.normalize("NFKD", chr(code))[0]
        if base.isascii() and base.isalpha():
            found[chr(code)] = base.lower()
    return found


_BASES = _bases()
_TABLE = str.maketrans(_BASES)


def fold(text: str | None) -> str | None:
    """O mesmo resultado que o banco dá à coluna."""

    return None if text is None else text.translate(_TABLE).lower()


def fold_stored(value: str | None) -> str | None:
    """No SQLite uma lista chega como JSON com os acentos escapados."""

    if value is not None and value[:1] in {"[", "{"}:
        try:
            value = json.dumps(json.loads(value), ensure_ascii=False)
        except ValueError:
            pass
    return fold(value)


class folded(FunctionElement[str]):  # noqa: N801 - convenção de construto SQL
    type = String()
    inherit_cache = True
    name = "folded"


@compiles(folded, "postgresql")
def _compile_postgresql(element: folded, compiler: Any, **kw: Any) -> str:
    (column,) = element.clauses
    text = compiler.process(column, **kw)
    if isinstance(column.type, JSON):
        text = f"CAST({text} AS JSONB)"
    source, target = "".join(_BASES), "".join(_BASES.values())
    return f"lower(translate(CAST({text} AS TEXT), '{source}', '{target}'))"


@compiles(folded, "sqlite")
def _compile_sqlite(element: folded, compiler: Any, **kw: Any) -> str:
    (column,) = element.clauses
    return f"{SQLITE_FUNCTION}({compiler.process(column, **kw)})"


@compiles(folded)
def _compile_unsupported(element: folded, compiler: Any, **kw: Any) -> str:
    raise CompileError(f"A busca sem acento não suporta o dialeto {compiler.dialect.name}.")


def mentions(column: ColumnElement[Any], term: str) -> ColumnElement[bool]:
    """A coluna contém o termo. `%` e `_` digitados valem como texto."""

    return folded(column).contains(fold(" ".join(term.split())), autoescape=True)
