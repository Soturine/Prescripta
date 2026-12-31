"""Mede a leitura de documentos no corpus sintético: python -m tests.reading_report

Cada texto do corpus vira uma página de PDF, digital ou digitalizada com defeito conhecido, e passa
pela mesma leitura e extração da aplicação. Não é avaliação de desempenho clínico.
"""

from __future__ import annotations

import base64
import json
import re
import sys
import textwrap
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from threading import Lock

from pypdf import PdfReader

from app.services import scanned_pages
from app.services.clinical_document_ingestion import from_image, ingest_pdf
from app.services.clinical_text_extraction import as_records, build_proposal, extract_candidates
from app.services.patient_history_service import _with_reading
from tests.clinical_corpus import CORPUS, FIELDS, VOCABULARY, _values
from tests.scans import scan
from tests.test_clinical_document_ingestion import make_pdf

REPORT = Path(__file__).parents[2] / "docs" / "validation" / "document-reading-results.json"
CONDITIONS: dict[str, dict | None] = {
    "PDF com texto": None,
    "Digitalizado, 300 ppp": {"dpi": 300},
    "Digitalizado, 200 ppp": {"dpi": 200},
    "200 ppp com sujeira": {"dpi": 200, "noise": 40},
    "200 ppp, torto 2°": {"dpi": 200, "tilt": 2},
    "200 ppp, de cabeça para baixo": {"dpi": 200, "turn": 180},
    "100 ppp": {"dpi": 100},
    "60 ppp com sujeira": {"dpi": 60, "noise": 40},
}
# O PDFium não aceita duas threads. Na aplicação ele só roda em processo próprio.
DRAWING = Lock()
TABLE = [
    ("Creatinina", "1,4", "mg/dL"), ("Ureia", "38", "mg/dL"), ("Potássio", "5,6", "mEq/L"),
    ("Sódio", "139", "mEq/L"), ("Hemoglobina", "11,2", "g/dL"), ("Plaquetas", "180000", ""),
    ("Glicemia", "126", "mg/dL"), ("TSH", "2,35", "mUI/L"), ("INR", "1,1", ""),
    ("Albumina", "3,9", "g/dL"),
]  # fmt: skip


@dataclass
class Page:
    lines: list[tuple[int, int, str]]
    gold: dict[str, list[str]]


@dataclass
class Score:
    pages: int = 0
    unread: int = 0
    counts: dict[str, Counter] = field(default_factory=dict)
    wrong_in_bulk: int = 0

    def row(self) -> dict:
        def ratio(name: str) -> tuple[float, float]:
            count = self.counts.get(name, Counter())
            found, expected = count["tp"] + count["fp"], count["tp"] + count["fn"]
            return (
                round(count["tp"] / found, 3) if found else 1.0,
                round(count["tp"] / expected, 3) if expected else 1.0,
            )

        whole = sum(self.counts.values(), Counter())
        self.counts["total"] = whole
        return {
            "pages": self.pages,
            "unread": self.unread,
            "expected": whole["tp"] + whole["fn"],
            "wrong": whole["fp"],
            "wrong_in_bulk": self.wrong_in_bulk,
            **{name: ratio(name) for name in ("total", "allergies", "lab_results")},
        }


def _lines(text: str, x: int, width: int) -> list[tuple[int, int, str]]:
    y, placed = 770, []
    for paragraph in text.replace("\f", "\n").split("\n"):
        for line in textwrap.wrap(paragraph, width) or [""]:
            placed.append((x, y, line))
            y -= 14
    return [item for item in placed if item[2]]


def layouts() -> dict[str, list[Page]]:
    documents = json.loads(CORPUS.read_text(encoding="utf-8"))["documents"]
    documents = [item for item in documents if _printable(item["text"])]
    simple = [Page(_lines(item["text"], 50, 90), item["gold"]) for item in documents]
    # Duas colunas de texto corrido: cada uma repete o bastante para existir como coluna.
    halves = [item for item in documents if len(item["text"]) >= 60 and "\n" not in item["text"]]
    columns = []
    for left, right in zip(halves[::2], halves[1::2], strict=False):
        columns.append(
            Page(
                [*_lines(_padded(left), 50, 42), *_lines(_padded(right), 320, 42)],
                {
                    name: [*left["gold"].get(name, []), *right["gold"].get(name, [])]
                    for name in FIELDS
                },
            )
        )
    tables = [
        Page(
            [
                cell
                for index, (name, value, unit) in enumerate(TABLE[shift:] + TABLE[:shift])
                for cell in (
                    (50, 740 - 18 * index, name),
                    (220, 740 - 18 * index, value),
                    (320, 740 - 18 * index, unit),
                    (430, 740 - 18 * index, "conferido"),
                )
                if cell[2]
            ],
            {"lab_results": [" ".join(filter(None, item)) for item in TABLE]},
        )
        for shift in range(5)
    ]
    return {"Uma coluna": simple, "Duas colunas": columns, "Tabela de exames": tables}


def _padded(item: dict) -> str:
    filler = {
        "pt": "Consulta de rotina, orientada a voltar em caso de dúvida e a trazer os exames.",
        "en": "Routine visit, advised to come back with any question and to bring the exams.",
        "es": "Consulta de rutina, se orienta volver en caso de duda y traer los exámenes.",
    }[item["lang"]]
    text = item["text"].strip()
    return f"{filler} {text}{'' if text[-1] in '.!?' else '.'} {filler}"


def _printable(text: str) -> bool:
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return True


def _read(content: bytes, scanned: bool) -> tuple[list[str], dict[int, dict]]:
    if not scanned:
        document = ingest_pdf(base64.b64encode(content).decode())
        return document.text.split("\f"), from_image(document.page_manifest)
    pages: dict[int, scanned_pages.ScannedPage] = {}
    total = len(PdfReader(BytesIO(content)).pages)
    pending = list(range(1, total + 1))
    while pending:
        started = time.monotonic()
        pages |= scanned_pages.read(content, pending)
        print(f"{len(pages)}/{total} páginas, {time.monotonic() - started:.0f} s", file=sys.stderr)
        pending = [number for number in pending if number not in pages]
    texts = [pages[number].text for number in range(1, total + 1)]
    return texts, {number: page.manifest(number) for number, page in pages.items()}


def measure(pages: list[Page], defects: dict | None) -> Score:
    content = make_pdf([{"text": page.lines} for page in pages])
    if defects is not None:
        with DRAWING:
            content = scan(content, **defects)
    texts, images = _read(content, defects is not None)
    score = Score(pages=len(pages))
    for number, (page, text) in enumerate(zip(pages, texts, strict=True), 1):
        image = images.get(number)
        score.unread += bool(image and image["status"] == "unreadable")
        candidates = extract_candidates(text, VOCABULARY)
        proposal = build_proposal(candidates)[0]
        records = _with_reading(as_records(candidates), text, {1: image} if image else {})
        # A regra da tela: palavra em dúvida ou número pede conferência própria.
        alone = {
            item["value"]
            for item in records
            if item["uncertain"] or (image and re.search(r"\d", item["value"]))
        }
        for name in FIELDS:
            expected, found = _values(page.gold.get(name, [])), _values(proposal.get(name, []))
            score.counts.setdefault(name, Counter()).update(
                tp=len(expected & found), fp=len(found - expected), fn=len(expected - found)
            )
            score.wrong_in_bulk += len((found - expected) - _values(list(alone)))
            if "--show" in sys.argv and expected != found:
                print(number, name, "faltou", expected - found, "sobrou", found - expected)
    return score


def main() -> None:
    jobs = [
        (layout, condition, pages[at : at + 25], defects)
        for layout, pages in layouts().items()
        for condition, defects in CONDITIONS.items()
        # Página ilegível gasta todas as tentativas; uma amostra basta para ver a abstenção.
        for at in range(0, 25 if (defects or {}).get("dpi") == 60 else len(pages), 25)
    ]
    with ThreadPoolExecutor(2) as pool:
        scores = list(pool.map(lambda job: measure(job[2], job[3]), jobs))
    merged: dict[tuple[str, str], Score] = {}
    for (layout, condition, *_rest), score in zip(jobs, scores, strict=True):
        whole = merged.setdefault((layout, condition), Score())
        whole.pages += score.pages
        whole.unread += score.unread
        whole.wrong_in_bulk += score.wrong_in_bulk
        for name, count in score.counts.items():
            whole.counts.setdefault(name, Counter()).update(count)
    rows = [
        {"layout": layout, "condition": condition, **score.row()}
        for (layout, condition), score in merged.items()
    ]
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(
        json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
    for row in rows:
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
