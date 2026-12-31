"""PDF real, sintético e não confiável: conteúdo, cobertura, limites, autorização e evidência."""

from __future__ import annotations

import base64
import hashlib
import io
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    AuditEventModel,
    PatientClinicalDocumentModel,
    PatientDocumentFileModel,
)
from app.domain.user import UserRole
from app.reports.pdf_renderer import SimplePDFRenderer
from app.services import clinical_document_ingestion as ingestion
from app.services import pdf_text_worker

FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
IMAGE = (
    b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray "
    b"/BitsPerComponent 8 /Length 1 >>\nstream\n\x00\nendstream"
)
GROUP = (
    b"<< /Type /XObject /Subtype /Form /BBox [0 0 1 1] /Resources << /XObject << /Im1 4 0 R >> >> "
    b"/Length 7 >>\nstream\n/Im1 Do\nendstream"
)


def make_pdf(pages: list[dict[str, Any]], catalog_extra: str = "") -> bytes:
    """`text`: lista de (x, y, conteúdo); `rotate`; `image`: página digitalizada sem texto.

    `image` também aceita comandos de desenho: /Im1 é a imagem e /Fm1, um grupo com ela dentro.
    """

    objects = [b"", b"", FONT, IMAGE, GROUP]
    kids = []
    for page in pages:
        page_id = len(objects) + 1
        kids.append(f"{page_id} 0 R")
        body = b"BT /F1 10 Tf "
        for x, y, content in page.get("text", []):
            escaped = content.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            body += f"1 0 0 1 {x} {y} Tm (".encode() + escaped.encode("cp1252") + b") Tj "
        image = page.get("image")
        drawing = image if isinstance(image, bytes) else b" /Im1 Do" if image else b""
        names = "/Fm1 5 0 R" if b"/Fm1" in drawing else "/Im1 4 0 R"
        body += b"ET" + drawing
        images = f"/XObject << {names} >>" if drawing else ""
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Rotate {page.get('rotate', 0)} "
            f"/Resources << /Font << /F1 3 0 R >> {images} >> "
            f"/Contents {page_id + 1} 0 R >>".encode()
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(body), body))
    objects[0] = f"<< /Type /Catalog /Pages 2 0 R {catalog_extra} >>".encode()
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    return SimplePDFRenderer()._build_pdf(objects)


def _b64(content: bytes) -> str:
    return base64.b64encode(content).decode()


TABLE = [
    (50, 700, "Exame"),
    (200, 700, "Resultado"),
    (300, 700, "Unidade"),
    (400, 700, "Referência"),
    (50, 680, "Creatinina"),
    (200, 680, "1,2"),
    (300, 680, "mg/dL"),
    (400, 680, "0,7 a 1,3"),
    (50, 660, "Potássio"),
    (200, 660, "5,1"),
    (300, 660, "mEq/L"),
    (400, 660, "3,5 a 5,0"),
]


@pytest.fixture
def headers(client: TestClient, create_test_user, auth_headers) -> dict[str, str]:
    create_test_user(email="admin@pdf.local", role=UserRole.ADMIN)
    return auth_headers("admin@pdf.local", "Admin@12345")


@pytest.fixture
def patient_id(client: TestClient, headers) -> int:
    return client.post(
        "/api/patients", headers=headers, json={"name": "Ficticio PDF", "age": 50, "weight_kg": 70}
    ).json()["id"]


def _upload(client, headers, patient_id: int, content: bytes, **extra: Any):
    return client.post(
        f"/api/patients/{patient_id}/documents/upload",
        headers=headers,
        json={"title": "Laudo sintetico", "content_base64": _b64(content), **extra},
    )


def _extract(client, headers, patient_id: int, document_id: int) -> dict[str, Any]:
    response = client.post(
        f"/api/patients/{patient_id}/documents/{document_id}/extract", headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_pdf_flow_preserves_units_pages_and_original_bytes(client, headers, patient_id) -> None:
    pdf = make_pdf(
        [
            {"text": TABLE},
            {"text": [(50, 700, "Nega uso de sertralina. Em uso de diazepam.")]},
            {"text": [(50, 700, "Suspendeu fluoxetina em 2024.")], "rotate": 90},
        ]
    )
    uploaded = _upload(client, headers, patient_id, pdf)
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    extraction = _extract(client, headers, patient_id, body["id"])
    downloaded = client.get(
        f"/api/patients/{patient_id}/documents/{body['id']}/file", headers=headers
    )

    entities = extraction["extracted_entities"]
    assert entities["medications"] == ["diazepam"]
    assert entities["past_medications"] == ["fluoxetina"]
    assert [v.split()[:3] for v in entities["lab_results"]] == [
        ["Creatinina", "1,2", "mg/dL"],
        ["Potássio", "5,1", "mEq/L"],
    ]
    pages = {c["value"]: (c["page"], c["assertion"]) for c in extraction["candidates"]}
    assert pages["sertralina"] == (2, "negated")
    assert pages["fluoxetina"] == (3, "historical")
    assert extraction["coverage"]["pages"]["complete"] is True
    assert downloaded.content == pdf
    assert body["file"]["sha256"] == hashlib.sha256(pdf).hexdigest()
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert "sandbox" in downloaded.headers["content-security-policy"]


def test_scanned_page_is_reported_not_silently_ignored(client, headers, patient_id) -> None:
    pdf = make_pdf([{"text": [(50, 700, "Usa sertralina.")]}, {"image": True}])
    document = _upload(client, headers, patient_id, pdf).json()
    coverage = _extract(client, headers, patient_id, document["id"])["coverage"]["pages"]
    assert coverage["pages_needing_ocr"] == [2]
    assert coverage["complete"] is False


def test_long_document_is_processed_to_the_last_page(client, headers, patient_id) -> None:
    filler = [(50, 800 - 12 * i, f"Linha de evolucao numero {i} sem novidade.") for i in range(55)]
    pdf = make_pdf([{"text": filler}] * 40 + [{"text": [(50, 700, "Usa sertralina.")]}])
    document = _upload(client, headers, patient_id, pdf).json()
    extraction = _extract(client, headers, patient_id, document["id"])
    found = next(c for c in extraction["candidates"] if c["value"] == "sertralina")
    assert found["page"] == 41
    assert extraction["coverage"]["characters_total"] > 20_000
    assert extraction["coverage"]["pages"]["complete"] is True


def _encrypted() -> bytes:
    writer = PdfWriter(clone_from=io.BytesIO(make_pdf([{"text": TABLE}])))
    writer.encrypt("senha-de-teste")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _with_attachment() -> bytes:
    writer = PdfWriter(clone_from=io.BytesIO(make_pdf([{"text": TABLE}])))
    writer.add_attachment("a.txt", b"x")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("content", "status", "reason"),
    [
        (b"MZ executavel renomeado para laudo.pdf", 422, "não é um PDF"),
        (b"%PDF-1.4 lixo sem estrutura", 422, "malformado"),
        (make_pdf([{"text": TABLE}])[:300], 422, "malformado"),
        (_encrypted(), 422, "senha"),
        (_with_attachment(), 422, "anexo"),
        (make_pdf([{"text": TABLE}], "/OpenAction << /S /JavaScript /JS (x) >>"), 422, "script"),
        (b"%PDF-" + b"0" * (10 * 1024 * 1024), 413, "10 MB"),
    ],
    ids=["tipo", "malformado", "truncado", "cifrado", "anexo", "script", "tamanho"],
)
def test_unsafe_files_leave_no_trace(
    client, headers, patient_id, db_session: Session, content: bytes, status: int, reason: str
) -> None:
    response = _upload(client, headers, patient_id, content)
    assert response.status_code == status, response.text
    assert reason in response.json()["detail"]
    for model in (PatientClinicalDocumentModel, PatientDocumentFileModel):
        assert db_session.scalar(select(func.count(model.id))) == 0


def test_worker_timeout_is_a_clean_rejection(client, headers, patient_id, monkeypatch) -> None:
    monkeypatch.setattr(ingestion, "PARSE_TIMEOUT_SECONDS", 0.001)
    assert _upload(client, headers, patient_id, make_pdf([{"text": TABLE}])).status_code == 422


def test_duplicate_upload_conflicts_even_with_another_title(client, headers, patient_id) -> None:
    pdf = make_pdf([{"text": TABLE}])
    assert _upload(client, headers, patient_id, pdf).status_code == 201
    assert _upload(client, headers, patient_id, pdf, title="Outro titulo").status_code == 409


def test_structured_payload_hash_ignores_key_order(client, headers, patient_id) -> None:
    url = f"/api/patients/{patient_id}/documents"
    first = {"title": "Laudo", "structured_payload": {"a": 1, "b": 2}}
    second = {"title": "Laudo", "structured_payload": {"b": 2, "a": 1}}
    assert client.post(url, headers=headers, json=first).status_code == 201
    assert client.post(url, headers=headers, json=second).status_code == 409


def test_other_institution_cannot_upload_or_download(
    client, headers, patient_id, create_test_user, auth_headers, db_session: Session
) -> None:
    document = _upload(client, headers, patient_id, make_pdf([{"text": TABLE}])).json()
    create_test_user(
        email="admin@outra.local", role=UserRole.ADMIN, institution_id="outra-instituicao"
    )
    foreign = auth_headers("admin@outra.local", "Admin@12345")
    url = f"/api/patients/{patient_id}/documents/{document['id']}/file"
    assert client.get(url, headers=foreign).status_code == 404
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert _upload(client, foreign, patient_id, make_pdf([{}])).status_code == 404
    downloads = select(func.count(AuditEventModel.id)).where(
        AuditEventModel.action == "patient.document.downloaded"
    )
    assert db_session.scalar(downloads) == 0


def test_report_pdf_keeps_accents_units_and_symbols() -> None:
    lines = ["Medicação: 1,5 µg à noite", "TFG ≥ 60 → manter", "Símbolo α"]
    text = PdfReader(io.BytesIO(SimplePDFRenderer().render(lines))).pages[0].extract_text()
    assert "Medicação: 1,5 µg à noite" in text
    assert "TFG >= 60 -> manter" in text
    assert "Símbolo [U+03B1]" in text


def test_latest_extraction_can_be_resumed_and_respects_patient_scope(
    client: TestClient, headers, patient_id: int, create_test_user, auth_headers
) -> None:
    document = _upload(
        client, headers, patient_id, make_pdf([{"text": [(50, 700, "Alergia a dipirona.")]}])
    ).json()
    url = f"/api/patients/{patient_id}/documents/{document['id']}/extraction"
    assert client.get(url, headers=headers).status_code == 404

    first = client.post(url.removesuffix("ion"), headers=headers).json()
    second = client.post(url.removesuffix("ion"), headers=headers).json()
    resumed = client.get(url, headers=headers).json()
    assert resumed["id"] == second["id"] != first["id"]
    assert resumed["candidates"] == second["candidates"]

    other = client.post(
        "/api/patients", headers=headers, json={"name": "Outro", "age": 40, "weight_kg": 60}
    ).json()["id"]
    crossed = f"/api/patients/{other}/documents/{document['id']}/extraction"
    assert client.get(crossed, headers=headers).status_code == 404
    create_test_user(email="semvinculo@pdf.local", role=UserRole.MEDICO)
    outsider = auth_headers("semvinculo@pdf.local", "Admin@12345")
    assert client.get(url, headers=outsider).status_code == 404


WHOLE_PAGE = [
    b" q 595 0 0 842 0 0 cm /Im1 Do Q",
    b"".join(b" q 595 0 0 100 0 %d cm /Im1 Do Q" % top for top in range(0, 800, 100)),
    b" q 595 0 0 842 0 0 cm /Fm1 Do Q",
]


@pytest.mark.parametrize("drawing", WHOLE_PAGE, ids=["inteira", "em faixas", "em grupo"])
def test_a_scan_is_recognized_however_the_scanner_wrote_it(drawing: bytes) -> None:
    stamp = [(40, 20, "Assinado digitalmente em 02/03/2026")]
    body = [(50, 800 - 20 * line, "Texto que o próprio scanner reconheceu.") for line in range(9)]
    pages = [{"image": drawing, "text": text} for text in ([], stamp, body)]
    blank, stamped, read = pdf_text_worker.extract(make_pdf(pages))["pages"]
    assert (blank["status"], stamped["status"]) == ("needs_ocr", "needs_ocr")
    assert (read["status"], read["text_from_scan"]) == ("processed", True)


def test_a_logo_does_not_turn_a_page_into_a_scan() -> None:
    logos = b" q 90 0 0 60 40 760 cm /Im1 Do Q q 90 0 0 60 400 760 cm /Im1 Do Q"
    page = pdf_text_worker.extract(make_pdf([{"image": logos, "text": TABLE}]))["pages"][0]
    assert page["status"] == "processed" and "text_from_scan" not in page
