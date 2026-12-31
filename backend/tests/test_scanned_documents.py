# ruff: noqa: F811 (fixtures importadas)
"""Página digitalizada: lida no servidor, sempre marcada, e nunca trocada por silêncio."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest
from pypdf import PdfWriter
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_clinical_document_ingestion import (  # noqa: F401  (fixtures)
    TABLE,
    _extract,
    _upload,
    headers,
    make_pdf,
    patient_id,
)

from app.cli import ocr_data
from app.database.models import AuditEventModel, PatientDocumentExtractionModel, PatientModel
from app.services import ocr_worker, scanned_pages
from app.services.ai_settings import AISettingsService
from app.services.clinical_text_extraction import as_records, extract_candidates
from app.services.patient_history_service import _with_reading
from tests.scans import scan

if os.getenv("PRESCRIPTA_REQUIRE_OCR") == "1":
    assert scanned_pages.available(), "Instale com: python -m app.cli.ocr_data"
needs_engine = pytest.mark.skipif(
    not scanned_pages.available(), reason="dados de idioma ausentes: python -m app.cli.ocr_data"
)
NOTE = [
    (50, 700, "Nega alergia a penicilina. Alergia a dipirona confirmada em 2019."),
    (50, 680, "Em uso de sertralina 50 mg pela manhã. Mãe com diabetes."),
]


def _read(client, headers, patient_id: int, document_id: int, expect: int = 200) -> dict:
    response = client.post(
        f"/api/patients/{patient_id}/documents/{document_id}/read-scans", headers=headers
    )
    assert response.status_code == expect, response.text
    return response.json()


@needs_engine
def test_a_scanned_report_reaches_the_review_marked_as_read_from_image(
    client, headers, patient_id, db_session: Session
) -> None:
    pdf = scan(make_pdf([{"text": TABLE}, {"text": NOTE}]))
    document = _upload(client, headers, patient_id, pdf).json()
    assert document["raw_text"].strip() == ""
    assert document["scans"] == {"pending": [1, 2], "available": True}

    read = _read(client, headers, patient_id, document["id"])
    extraction = _extract(client, headers, patient_id, document["id"])

    assert [page["status"] for page in read["file"]["page_manifest"]] == ["read_from_image"] * 2
    assert read["scans"]["pending"] == []
    entities = extraction["extracted_entities"]
    assert (entities["allergies"], entities["medications"]) == (["dipirona"], ["sertralina"])
    found = {item["value"]: item for item in extraction["candidates"]}
    assert found["penicilina"]["assertion"] == "negated"
    assert found["dipirona"]["page"] == 2
    assert all(item["from_image"] for item in found.values())
    pages = extraction["coverage"]["pages"]
    assert (pages["pages_from_image"], pages["complete"]) == ([1, 2], True)
    event = db_session.scalars(
        select(AuditEventModel).where(AuditEventModel.action == "patient.document.scans_read")
    ).one()
    assert "dipirona" not in json.dumps(event.details)
    # Não há o que ler de novo: o pedido repetido devolve o mesmo documento.
    again = _read(client, headers, patient_id, document["id"])
    assert (again["raw_text"], again["file"]) == (read["raw_text"], read["file"])
    assert db_session.get(PatientDocumentExtractionModel, extraction["id"]).review_status == (
        "pending_review"
    )


FORM = {
    "Hipertensão": "Sim",
    "Diabetes": "Não",
    "Tabagismo": "Não",
    "Alergia a dipirona": "Sim",
    "Epilepsia": "Não",
    "Transfusão": "Sim",
}


@needs_engine
@pytest.mark.parametrize("scanner", [{"dpi": 200}, {"dpi": 300}, {"dpi": 200, "turn": 90}])
@pytest.mark.parametrize("answers_at", [300, 450])
def test_the_answer_column_of_a_form_is_not_lost(answers_at: int, scanner: dict) -> None:
    text = [(50, 780, "Paciente: Pessoa Fictícia")]
    for index, (question, answer) in enumerate(FORM.items()):
        y = 750 - 22 * index
        text += [(50, y, question), (answers_at, y, answer)]
    page = scanned_pages.read(scan(make_pdf([{"text": text}]), **scanner), [1])[1]
    rows = [" ".join(row.split()) for row in page.text.split("\n")]
    assert [f"{question} {answer}" for question, answer in FORM.items()] == rows[1:]


@needs_engine
def test_an_illegible_page_is_reported_and_not_filled_in(client, headers, patient_id) -> None:
    pdf = scan(make_pdf([{"text": NOTE}, {"text": TABLE}]), dpi=45, noise=60)
    document = _upload(client, headers, patient_id, pdf).json()
    read = _read(client, headers, patient_id, document["id"])
    pages = _extract(client, headers, patient_id, document["id"])["coverage"]["pages"]
    assert read["raw_text"].replace("\f", "").strip() == ""
    assert pages["pages_unreadable"] == [1, 2]
    assert pages["complete"] is False


@needs_engine
def test_reading_does_not_touch_pages_that_already_had_text(client, headers, patient_id) -> None:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for part in (make_pdf([{"text": TABLE}]), scan(make_pdf([{"text": NOTE}]))):
        for page in PdfReader(BytesIO(part)).pages:
            writer.add_page(page)
    buffer = BytesIO()
    writer.write(buffer)
    document = _upload(client, headers, patient_id, buffer.getvalue()).json()
    first = document["raw_text"].split("\f")[0]
    before = _extract(client, headers, patient_id, document["id"])

    read = _read(client, headers, patient_id, document["id"])

    assert read["raw_text"].split("\f")[0] == first
    after = _extract(client, headers, patient_id, document["id"])
    assert before["coverage"]["pages"]["pages_needing_ocr"] == [2]
    flags = {item["value"]: item["from_image"] for item in after["candidates"]}
    assert flags["dipirona"] is True
    assert [value for key, value in flags.items() if key.startswith("Creatinina")] == [False]


@needs_engine
def test_reading_retires_the_proposal_made_without_the_page(client, headers, patient_id) -> None:
    pdf = scan(make_pdf([{"text": NOTE}]))
    document = _upload(client, headers, patient_id, pdf).json()
    stale = _extract(client, headers, patient_id, document["id"])
    _read(client, headers, patient_id, document["id"])
    review = client.post(
        f"/api/patients/{patient_id}/document-extractions/{stale['id']}/review",
        headers=headers,
        json={"decision": "accept", "accepted_entities": {}},
    )
    assert review.status_code == 409


def test_an_unreviewed_line_never_becomes_the_reviewed_summary(
    client, headers, patient_id, monkeypatch
) -> None:
    pages = [{"text": [(50, 700, "Laudo antigo que ficou no arquivo da clínica.")]}, {"text": NOTE}]
    writer = PdfWriter()
    for part in (scan(make_pdf(pages[:1])), make_pdf(pages[1:])):
        writer.append(BytesIO(part))
    content = BytesIO()
    writer.write(content)
    document = _upload(client, headers, patient_id, content.getvalue()).json()
    monkeypatch.setattr(scanned_pages, "available", lambda: True)
    answer = {"number": 1, "words": _words(("Laudo", 95), ("antigo", 95)), "dpi": 200}
    monkeypatch.setattr(scanned_pages, "_run", lambda *_: json.dumps(answer).encode())
    read = _read(client, headers, patient_id, document["id"])
    assert read["summary"].startswith("Laudo antigo Nega alergia")
    extraction = _extract(client, headers, patient_id, document["id"])
    accepted = client.post(
        f"/api/patients/{patient_id}/document-extractions/{extraction['id']}/review",
        headers=headers,
        json={"decision": "accept", "accepted_entities": {"allergies": ["dipirona"]}},
    )
    assert accepted.status_code == 200, accepted.text
    bundle = client.get(f"/api/patients/{patient_id}/knowledge-bundle", headers=headers).json()
    assert [item["summary"] for item in bundle["reviewed_documents"]] == [""]


def test_other_people_can_save_while_a_page_is_being_read(
    concurrent_database, client, headers, patient_id, monkeypatch
) -> None:
    document = _upload(client, headers, patient_id, scan(make_pdf([{"text": NOTE}]))).json()
    monkeypatch.setattr(scanned_pages, "available", lambda: True)
    reading, saved = Event(), Event()

    def slow(*_args) -> bytes:
        reading.set()
        assert saved.wait(10), "a leitura segurou o banco"
        answer = {"number": 1, "words": _words(("dipirona", 95)), "dpi": 200}
        return json.dumps(answer).encode()

    monkeypatch.setattr(scanned_pages, "_run", slow)
    with ThreadPoolExecutor(1) as pool:
        answer = pool.submit(_read, client, headers, patient_id, document["id"])
        assert reading.wait(20)
        other = client.post("/api/patients", headers=headers, json={"name": "Outra", "age": 30})
        saved.set()
        assert other.status_code == 201, other.text
        assert answer.result(20)["scans"]["pending"] == []


def test_without_the_engine_the_page_stays_pending(
    client, headers, patient_id, monkeypatch
) -> None:
    monkeypatch.setattr(scanned_pages, "available", lambda: False)
    document = _upload(client, headers, patient_id, scan(make_pdf([{"text": NOTE}]))).json()
    assert document["scans"] == {"pending": [1], "available": False}
    refused = _read(client, headers, patient_id, document["id"], expect=503)
    assert refused["detail"]["code"] == "ocr_unavailable"
    pages = _extract(client, headers, patient_id, document["id"])["coverage"]["pages"]
    assert pages["pages_needing_ocr"] == [1]


def test_a_busy_or_broken_engine_answers_without_changing_the_document(
    client, headers, patient_id, monkeypatch
) -> None:
    document = _upload(client, headers, patient_id, scan(make_pdf([{"text": NOTE}]))).json()
    monkeypatch.setattr(scanned_pages, "available", lambda: True)
    monkeypatch.setattr(scanned_pages, "_run", lambda *_: b'{"number": 1, "wor')
    broken = _read(client, headers, patient_id, document["id"], expect=503)
    assert broken["detail"]["code"] == "ocr_failed"
    monkeypatch.setattr(scanned_pages._slots, "acquire", lambda timeout: False)
    assert _read(client, headers, patient_id, document["id"], expect=429)["detail"]["code"] == (
        "ocr_busy"
    )
    same = client.get(f"/api/patients/{patient_id}/documents", headers=headers).json()[0]
    assert same["file"] == document["file"]


def test_what_was_read_before_the_time_ended_is_kept(monkeypatch) -> None:
    words = [["dipirona", 95, 0, 0, 80, 20, 0]]
    whole = json.dumps({"number": 1, "words": words, "dpi": 200})
    monkeypatch.setattr(scanned_pages, "available", lambda: True)
    monkeypatch.setattr(
        scanned_pages, "_run", lambda *_: f'{whole}\n{{"number": 2, "wo'.encode()
    )
    assert {number: page.text for number, page in scanned_pages.read(b"", [1, 2]).items()} == {
        1: "dipirona"
    }


def _words(*words: tuple[str, int]) -> list[list]:
    return [
        [text, score, 100 * index, 0, 100 * index + 90, 20, 0]
        for index, (text, score) in enumerate(words)
    ]


def _items(words: list[list]) -> dict[str, bool]:
    page = scanned_pages._page({"number": 1, "words": words, "dpi": 200})
    candidates = extract_candidates(page.text)
    records = _with_reading(as_records(candidates), page.text, {1: page.manifest(1)})
    return {record["value"]: record["uncertain"] for record in records}


COLUMNS = [
    ("Consulta de rotina, volta em", "Consulta de rotina. Não toma"),
    ("caso de dúvida com os exames.", "ibuprofeno; por outro lado, usa"),
    ("Traz os exames mais antigos", "paracetamol quando sente dor"),
    ("na próxima consulta marcada.", "e volta em caso de dúvida."),
]


@pytest.mark.parametrize(
    "speck", [None, (1300, 35, 1310, 48), (520, 5, 526, 20), (510, 65, 524, 80)]
)
def test_a_speck_does_not_join_two_columns(speck: tuple[int, ...] | None) -> None:
    words = [
        [text, 95, x + 15 * at, 30 * row, x + 15 * (at + len(text)), 30 * row + 20, 2 * row + side]
        for row, pair in enumerate(COLUMNS)
        for side, (x, line) in enumerate(zip((0, 600), pair, strict=True))
        for at, text in ((match.start(), match.group()) for match in re.finditer(r"\S+", line))
    ]
    if speck:
        words.append(["|", 95, *speck, 99])
    page = scanned_pages._page({"number": 1, "words": words, "dpi": 200})
    assert page.columns == 2
    assert "Não toma\nibuprofeno" in page.text


def test_a_sign_that_answers_an_exam_is_kept() -> None:
    words = [["Nitrito", 95, 0, 0, 105, 20, 0], ["+", 95, 400, 0, 412, 20, 0]]
    page = scanned_pages._page({"number": 1, "words": words, "dpi": 200})
    assert page.text.split() == ["Nitrito", "+"]


def test_doubt_about_the_word_that_denies_reaches_the_item() -> None:
    rest = [(word, 96) for word in "alergia a penicilina".split()]
    assert _items(_words(("Mega", 41), *rest)) == {"penicilina": True}
    assert _items(_words(("Nega", 96), *rest)) == {"penicilina": False}
    # A resposta depois do termo decide tanto quanto a negação antes dele.
    assert _items(_words(*rest, (":", 95), ("5im", 40))) == {"penicilina": True}


def test_doubt_about_one_item_does_not_spread_to_the_others() -> None:
    words = _words(("Uso", 95), ("de", 95), ("dipirona", 95), (",", 95), ("sertralina", 50))
    assert _items(words) == {"dipirona": False, "sertralina": True}


@pytest.mark.parametrize("ending", ["import os; os._exit(9)", "import time; time.sleep(30)"])
def test_a_page_that_breaks_the_reader_does_not_hold_back_the_next_ones(
    monkeypatch, tmp_path, ending: str
) -> None:
    worker = tmp_path / "worker.py"
    whole = json.dumps({"number": 1, "words": [["dipirona", 95, 0, 0, 80, 20, 0]], "dpi": 200})
    worker.write_text(f"print('{{\"ready\": true}}')\nprint('{whole}', flush=True)\n{ending}\n")
    monkeypatch.setattr(scanned_pages, "available", lambda: True)
    monkeypatch.setattr(scanned_pages, "_WORKER", worker)
    monkeypatch.setattr(scanned_pages, "SECONDS_PER_REQUEST", -17)
    pages = scanned_pages.read(b"", [1, 2, 3])
    assert {number: page.status for number, page in pages.items()} == {
        1: "read_from_image",
        2: "unreadable",
    }


def test_a_reader_that_never_starts_blames_no_page(monkeypatch, tmp_path) -> None:
    worker = tmp_path / "worker.py"
    worker.write_text("raise SystemExit(1)")
    monkeypatch.setattr(scanned_pages, "available", lambda: True)
    monkeypatch.setattr(scanned_pages, "_WORKER", worker)
    with pytest.raises(scanned_pages.ScanError, match="Não foi possível ler"):
        scanned_pages.read(b"", [1, 2])


def test_the_cleaned_image_is_the_same_when_made_in_bands() -> None:
    image = np.random.default_rng(3).integers(0, 256, (700, 90), dtype=np.uint8)
    padded = np.pad(image, 1, mode="edge")
    near = [padded[y : y + 700, x : x + 90] for y in range(3) for x in range(3)]
    expected = np.median(np.stack(near), axis=0).astype(np.uint8)
    assert np.array_equal(ocr_worker._smooth(image, np), expected)


def test_doubtful_words_keep_their_place_in_the_text() -> None:
    words = [
        ["Creatinina", 96, 0, 0, 100, 20, 0], ["12", 60, 300, 0, 320, 20, 0],
        ["Sódio", 96, 0, 40, 50, 60, 1], ["138", 90, 300, 40, 330, 60, 1],
    ]  # fmt: skip
    page = scanned_pages._page({"number": 1, "words": words, "dpi": 100})
    assert [page.text[start:end] for start, end in page.uncertain] == ["12"]


@pytest.mark.parametrize("secret", ["PRESCRIPTA_SECRET_KEY", "PRESCRIPTA_DATABASE_URL"])
def test_the_isolated_reader_never_receives_secrets(monkeypatch, secret: str) -> None:
    monkeypatch.setenv(secret, "segredo")
    code = f"import os; print(os.environ.get({secret!r}))"
    seen = subprocess.run(
        [sys.executable, "-I", "-c", code],
        env=scanned_pages.worker_environment(), capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert seen.stdout.strip() == "None"


@needs_engine
def test_text_from_an_image_is_never_sent_to_an_external_ai(
    client, headers, patient_id, monkeypatch
) -> None:
    """O nome lido errado escaparia da minimização, que procura o nome certo."""

    def forbidden(*_args, **_kwargs):
        raise AssertionError("não deveria consultar IA")

    document = _upload(client, headers, patient_id, scan(make_pdf([{"text": NOTE}]))).json()
    _read(client, headers, patient_id, document["id"])
    monkeypatch.setattr(AISettingsService, "runtime_config", forbidden)
    assert _extract(client, headers, patient_id, document["id"])["provider"] == "fallback"


def _checks(client, headers, patient_id: int, *lines: str) -> dict:
    text = [(50, 700 - 20 * index, line) for index, line in enumerate(lines)]
    document = _upload(client, headers, patient_id, make_pdf([{"text": text}])).json()
    return _extract(client, headers, patient_id, document["id"])["coverage"] | {
        "document_id": document["id"]
    }


@pytest.mark.parametrize(
    ("line", "status"),
    [
        ("Paciente: Ficticio PDF", "match"),
        ("Nome do paciente: FICTÍCIO DA SILVA PDF     Idade: 50", "match"),
        ("Patient: Maria Exemplo", "mismatch"),
        ("Nombre del paciente: Juan Ejemplo", "mismatch"),
        ("Paciente: 45 anos, masculino", "not_stated"),
        ("Laudo sem nome.", "not_stated"),
    ],
)
def test_a_document_that_names_someone_else_is_flagged(
    client, headers, patient_id, line: str, status: str
) -> None:
    assert _checks(client, headers, patient_id, line)["identity"]["status"] == status


def test_contradictions_are_named_for_the_reviewer(
    client, headers, patient_id, db_session: Session
) -> None:
    db_session.get(PatientModel, patient_id).allergies = ["Penicilina"]
    db_session.commit()
    checks = _checks(
        client, headers, patient_id,
        "Alergia a dipirona.", "Nega alergia a dipirona.", "Nega alergia a penicilina.",
    )  # fmt: skip
    assert checks["conflicts"] == [
        {"category": "allergies", "value": "dipirona", "with": "document"},
        {"category": "allergies", "value": "penicilina", "with": "chart"},
    ]


def test_the_same_text_in_another_file_is_pointed_out(client, headers, patient_id) -> None:
    text = "Laudo fictício com texto suficiente para comparar, sem nenhuma alteração relevante."
    first = _checks(client, headers, patient_id, text)
    assert first["same_text_as"] == []
    pdf = make_pdf([{"text": [(80, 500, text.upper())]}])
    other = _upload(client, headers, patient_id, pdf).json()
    coverage = _extract(client, headers, patient_id, other["id"])["coverage"]
    assert coverage["same_text_as"] == [first["document_id"]]


def test_digital_columns_are_read_in_order(client, headers, patient_id) -> None:
    left = ["Paciente relata melhora da dor", "lombar depois das sessões. Nega",
            "alergia a penicilina. Alergia a", "dipirona confirmada em 2019 por",
            "reação."]  # fmt: skip
    right = ["Em uso de losartana 50 mg pela", "manhã. Mãe com diabetes tipo 2",
             "e pai hipertenso. Orientada a", "manter caminhada diária e a",
             "voltar logo."]  # fmt: skip
    text = [(x, 700 - 15 * i, line) for x, lines in ((50, left), (320, right))
            for i, line in enumerate(lines)]  # fmt: skip
    document = _upload(client, headers, patient_id, make_pdf([{"text": text}])).json()
    extraction = _extract(client, headers, patient_id, document["id"])
    assert document["file"]["page_manifest"][0]["columns"] == 2
    assert extraction["extracted_entities"]["allergies"] == ["dipirona"]
    assert extraction["coverage"]["pages"]["pages_in_columns"] == [1]


@pytest.mark.parametrize(
    ("readings", "expected"),
    [
        # Em pé estourou o tempo; de cabeça para baixo saiu lixo com nota mediana.
        ([None, None, 63], 0),
        ([None, 90], 90),
        ([60, 70, 40], 70),
        # A leitura saiu boa, mas não deu tempo de conferir se faltou uma coluna.
        ([90, None], 0),
    ],
)
def test_a_reading_cut_by_time_never_becomes_a_doubtful_text(
    monkeypatch, readings: list[int | None], expected: int
) -> None:
    answers = iter(
        None if score is None else [["palavra", score, 0, 0, 90, 20, 0]] * 5 for score in readings
    )
    monkeypatch.setattr(ocr_worker, "_read", lambda *_args: next(answers, []))
    page = np.full((60, 200), 255, dtype=np.uint8)
    engine = SimpleNamespace(SetVariable=print, SetPageSegMode=print)
    modes = SimpleNamespace(PSM=SimpleNamespace(AUTO=3, SINGLE_BLOCK=6))
    words = ocr_worker._best_reading(engine, modes, np, page, 300)
    assert ocr_worker._score(words) == expected


def test_a_hopeless_page_stops_when_its_time_is_over(monkeypatch) -> None:
    clock = iter([0, 0, 7, 7, 7])
    tried = []
    monkeypatch.setattr(ocr_worker.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(
        ocr_worker, "_read", lambda *_args: tried.append(1) or [["borrado", 60, 0, 0, 90, 20, 0]]
    )
    page = np.full((60, 200), 255, dtype=np.uint8)
    engine = SimpleNamespace(SetVariable=print, SetPageSegMode=print)
    assert ocr_worker._best_reading(engine, None, np, page, 300) == []
    assert len(tried) == 1


def test_a_language_file_with_other_content_is_refused(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(ocr_data.urllib.request, "urlopen", lambda *_a, **_k: BytesIO(b"trocado"))
    with pytest.raises(SystemExit, match="diferente do esperado"):
        ocr_data.install(tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_the_image_ships_the_same_language_data_as_the_installer() -> None:
    dockerfile = (Path(__file__).parents[1] / "Dockerfile").read_text(encoding="utf-8")
    shipped = re.findall(r"--checksum=sha256:(\w+) \\\n  (\S+)/(\w+)\.traineddata", dockerfile)
    assert {language: digest for digest, _source, language in shipped} == ocr_data.FILES
    assert {source for _digest, source, _language in shipped} == {ocr_data.SOURCE}
