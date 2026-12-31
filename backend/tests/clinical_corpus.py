"""Mede a extração determinística no corpus sintético. Não é avaliação de desempenho clínico."""

from __future__ import annotations

import json
import re
import sys
import textwrap
from collections import Counter, defaultdict
from pathlib import Path

from app.services.clinical_terms import ENGLISH_NAMES
from app.services.clinical_text_extraction import build_proposal, extract_candidates, fold

CORPUS = Path(__file__).parent / "fixtures" / "clinical-corpus.json"
# Equivale ao vocabulário que o serviço monta a partir do catálogo.
VOCABULARY = sorted({*ENGLISH_NAMES, *(name for names in ENGLISH_NAMES.values() for name in names),
                     "enalapril", "metildopa"})  # fmt: skip
FIELDS = (
    "allergies", "medications", "past_medications", "conditions", "mental_health_factors",
    "reproductive_factors", "adverse_reactions", "lab_results",
)  # fmt: skip


def _values(items: list[str]) -> set[str]:
    return {" ".join(fold(item).split()).strip(" .") for item in items}


def wrapped(text: str, width: int | None) -> str:
    """O mesmo texto com as linhas quebradas por largura, como numa coluna de laudo."""

    if width is None:
        return text
    return "".join(
        "\n".join(textwrap.wrap(line, width, break_long_words=False)) if line.strip() else line
        for line in re.split(r"([\n\f])", text)
    )


def measure(split: str, width: int | None = None) -> tuple[dict[str, Counter], list[str]]:
    totals: dict[str, Counter] = defaultdict(Counter)
    details = []
    for document in json.loads(CORPUS.read_text(encoding="utf-8"))["documents"]:
        if document["split"] != split:
            continue
        text = wrapped(document["text"], width)
        proposal = build_proposal(extract_candidates(text, VOCABULARY))[0]
        for field in FIELDS:
            expected = _values(document["gold"].get(field, []))
            found = _values(proposal.get(field, []))
            totals[field].update(
                tp=len(expected & found), fp=len(found - expected), fn=len(expected - found)
            )
            if expected != found:
                missing, extra = sorted(expected - found), sorted(found - expected)
                details.append(f"{document['id']} {field}: faltou {missing}, sobrou {extra}")
    return totals, details


def summary(totals: dict[str, Counter]) -> dict[str, tuple[float, float, int]]:
    rows = {}
    whole = sum(totals.values(), Counter())
    for field, counts in [*totals.items(), ("total", whole)]:
        proposed, expected = counts["tp"] + counts["fp"], counts["tp"] + counts["fn"]
        rows[field] = (
            counts["tp"] / proposed if proposed else 1.0,
            counts["tp"] / expected if expected else 1.0,
            expected,
        )
    return rows


if __name__ == "__main__":
    for split in ("dev", "blind"):
        totals, details = measure(split)
        print(f"\n{split:<24}precisão  recall  esperados")
        for field, (precision, recall, expected) in summary(totals).items():
            print(f"{field:<24}{precision:8.2f}{recall:8.2f}{expected:8d}")
        # O conjunto reservado mostra só a nota; ver os erros o transformaria em desenvolvimento.
        if split == "dev" or "--show-blind" in sys.argv:
            print("\n".join(details))
