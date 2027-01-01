"""Importação da DCB: conferência, diferença, ativação, volta e o limite do que ela muda."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cli.dcb import main
from app.database.models import AuditEventModel, DcbEntryModel, DcbReleaseModel
from app.domain.clinical_decision import DecisionStatus
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.domain.prescription import PrescriptionInput
from app.services.clinical_decision_orchestrator import ClinicalDecisionOrchestrator
from app.services.clinical_terms import ClinicalTermResolver
from app.services.dcb_registry import DcbError, DcbRegistry, parse_dcb, valid_cas
from tests.doses import mg_dose

# Números inventados: a lista oficial não é redistribuída com o projeto.
FIXTURE = Path(__file__).parent / "fixtures" / "dcb-ficticia.csv"
HEADER = "numero;nome;cas\n"


def _stage(db: Session, content: str | bytes, version: str = "teste") -> DcbReleaseModel:
    raw = content if isinstance(content, bytes) else content.encode()
    return DcbRegistry(db).stage(
        raw, version=version, reference="Ato fictício", artifact_name="lista.csv"
    )


def test_official_layout_is_read_with_and_without_cas() -> None:
    entries = parse_dcb(FIXTURE.read_bytes())
    assert [entry.number for entry in entries][:2] == ["90001", "90002"]
    assert entries[0].cas == "29122-68-7"
    assert entries[-1].cas is None


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
@pytest.mark.parametrize("delimiter", [";", ",", "\t"])
def test_common_spreadsheet_exports_are_accepted(encoding: str, delimiter: str) -> None:
    text = "Número,Denominação,CAS\n22,ácido fictício,-\n".replace(",", delimiter)
    [entry] = parse_dcb(text.encode(encoding))
    assert (entry.number, entry.name, entry.cas) == ("00022", "ácido fictício", None)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "vazio"),
        (b"\xd0\xcf\x11\xe0\x00", "CSV de texto"),
        (b"a;b;c\n1;2;3\n", "colunas numero"),
        (HEADER.encode(), "nenhuma"),
        ((HEADER + "1;x;29122-68-8\n").encode(), "linha 2: CAS inválido"),
        ((HEADER + "1;atenolol;-\n00001;outro;-\n").encode(), "repetida (linha 2)"),
        ((HEADER + "abc;atenolol;-\n").encode(), "número DCB inválido"),
        ((HEADER + "1;;-\n").encode(), "nome ausente"),
        ((HEADER + "1;atenolol\n").encode(), "2 colunas em vez de 3"),
    ],
)
def test_a_bad_file_is_refused_whole(db_session: Session, content: bytes, message: str) -> None:
    with pytest.raises(DcbError, match=message.replace("(", r"\(").replace(")", r"\)")):
        _stage(db_session, content)
    assert db_session.scalar(select(func.count(DcbReleaseModel.id))) == 0


def test_cas_check_digit() -> None:
    assert valid_cas("7732-18-5")
    assert not valid_cas("7732-18-6")
    assert not valid_cas("1-1-1")


def test_stage_compare_activate_and_go_back(db_session: Session) -> None:
    registry = DcbRegistry(db_session)
    first = _stage(db_session, FIXTURE.read_bytes(), "1")
    assert _stage(db_session, FIXTURE.read_bytes(), "outro nome") is first
    assert registry.active() is None

    registry.activate(first.id)
    lines = [f"{number};substancia ficticia {number};-" for number in range(1, 60)]
    changed = FIXTURE.read_text(encoding="utf-8").replace("atenolol", "atenolol novo")
    second = _stage(db_session, changed + "\n".join(lines), "2")
    diff = registry.diff(second)
    assert len(diff.added) == 59
    assert diff.renamed == ("90001 atenolol → atenolol novo",)
    assert diff.removed == ()
    assert registry.active() is first

    registry.activate(second.id)
    assert (first.status, second.status) == ("superseded", "active")
    # Voltar removeria 59 de 64: igual a um arquivo cortado, então exige confirmação.
    with pytest.raises(DcbError, match="remove 59 de 64"):
        registry.activate(first.id)
    assert registry.active() is second
    registry.activate(first.id, accept_removals=True)
    assert registry.active() is first
    registry.activate(first.id)

    actions = list(db_session.scalars(select(AuditEventModel.action)))
    assert actions.count("dcb.staged") == 2
    assert actions.count("dcb.activated") == 3


def test_the_command_simulates_imports_and_activates(
    db_session: Session, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    base = ["import", str(FIXTURE), "--version", "IN 1", "--reference", "Ato fictício"]
    assert main([*base, "--dry-run"], db_session) == 0
    assert "nada foi gravado" in capsys.readouterr().out
    assert db_session.scalar(select(func.count(DcbReleaseModel.id))) == 0

    assert main(base, db_session) == 0
    release = db_session.scalar(select(DcbReleaseModel))
    assert release is not None and release.status == "staged"
    assert main(["activate", release.id], db_session) == 0
    assert main(["status"], db_session) == 0
    assert "active" in capsys.readouterr().out
    assert db_session.scalar(select(func.count()).select_from(DcbEntryModel)) == 5

    assert main(["activate", "inexistente"], db_session) == 1
    missing = ["import", str(tmp_path / "nada.csv"), "--version", "1", "--reference", "x"]
    assert main(missing, db_session) == 1


def _medication(ingredient: str) -> Medication:
    return Medication(
        id=1,
        brand_name="Marca Teste",
        active_ingredient=ingredient,
        therapeutic_class="classe ficticia",
        max_daily_dose_mg=1000,
        allowed_routes=["oral"],
        contraindications=[],
        validation_status="curated",
    )


def _patient(**changes) -> Patient:
    values = {
        "id": 1,
        "birth_date": None,
        "name": "Paciente Fictício",
        "age": 40,
        "weight_kg": 70,
        "height_cm": 170,
        "allergies": ["nenhuma"],
        "comorbidities": ["nenhuma"],
        "current_medications": ["nenhum"],
        "renal_condition": "sem_doenca_renal_conhecida",
        "hepatic_condition": "sem_doenca_hepatica_conhecida",
        "hypertension": False,
        "diabetes": False,
        **changes,
    }
    return Patient(**values)


def test_dcb_confirms_identity_and_never_releases_a_check(db_session: Session) -> None:
    prescription = PrescriptionInput(dose=mg_dose(10, 1))

    def evaluate(patient: Patient, ingredient: str):
        return ClinicalDecisionOrchestrator(db_session).evaluate(
            patient=patient,
            medication=_medication(ingredient),
            prescription=prescription,
            user={"role": "medico"},
        ).envelope

    before = evaluate(_patient(current_medications=["propranolol"]), "zyxwina")
    registry = DcbRegistry(db_session)
    registry.activate(_stage(db_session, FIXTURE.read_bytes()).id)
    after = evaluate(_patient(current_medications=["propranolol"]), "zyxwina")
    # A substância passa a ter nome oficial, mas a checagem continua incompleta do mesmo jeito.
    assert after.decision_status == before.decision_status == DecisionStatus.INSUFFICIENT_DATA
    for decision in (before, after):
        assert {"module": "terminology", "reason": "termo não reconhecido"} in (
            decision.coverage.not_evaluated
        )

    # O mesmo nome dos dois lados passa a casar, mesmo com sal: o efeito é sempre mais alerta.
    allergic = evaluate(_patient(allergies=["alergia a propranolol"]), "cloridrato de propranolol")
    assert allergic.decision_status == DecisionStatus.BLOCKED


def test_identified_term_says_it_has_no_rule(db_session: Session) -> None:
    registry = DcbRegistry(db_session)
    registry.activate(_stage(db_session, FIXTURE.read_bytes()).id)
    resolved = ClinicalTermResolver(db_session).resolve(
        _patient(current_medications=["Propranolol", "zyxwina"], comorbidities=[])
    )
    assert resolved.unresolved == (
        "medicamento “propranolol” (DCB 90004, sem regra neste catálogo)",
        "medicamento “zyxwina”",
    )


@pytest.mark.parametrize(
    ("one", "other"),
    [("cloreto de sódio", "cloreto de potássio"), ("citrato de sódio", "citrato de cálcio")],
)
def test_inorganic_salts_are_not_confused(db_session: Session, one: str, other: str) -> None:
    registry = DcbRegistry(db_session)
    registry.activate(_stage(db_session, FIXTURE.read_bytes()).id)
    resolver = ClinicalTermResolver(db_session)
    allergy = resolver.resolve(_patient(allergies=[one])).patient.term_aliases.get(one, ())
    product = resolver.resolve_medication(_medication(other)).medication.term_aliases
    assert not set(allergy) & set(product)


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("Varfarina sódica 5mg 1x/dia", "varfarina"),
        ("losartana 50 mg/dia", "losartana"),
        ("AAS 100", "acido acetilsalicilico"),
        ("ácido acetilsalicílico 100 mg comprimido", "acido acetilsalicilico"),
        ("sertraline 50 mg daily", "sertralina"),
        ("fluoxetina 20mg/ml", "fluoxetina"),
    ],
)
def test_dose_and_form_do_not_hide_the_drug(typed: str, expected: str) -> None:
    resolved = ClinicalTermResolver().resolve(
        _patient(current_medications=[typed], comorbidities=[])
    )
    assert expected in resolved.patient.term_aliases[typed]
    assert resolved.unresolved == ()


@pytest.mark.parametrize("typed", ["não usa varfarina", "suspendeu varfarina 5 mg", "insulina 100"])
def test_negated_or_ambiguous_use_is_left_for_review(typed: str) -> None:
    resolved = ClinicalTermResolver().resolve(
        _patient(current_medications=[typed], comorbidities=[])
    )
    assert typed not in resolved.patient.term_aliases
    assert resolved.unresolved


def test_reaction_written_with_the_allergy_is_not_part_of_the_name() -> None:
    typed = "alergia a dipirona (urticária)"
    resolved = ClinicalTermResolver().resolve(_patient(allergies=[typed], comorbidities=[]))
    assert "dipirona" in resolved.patient.term_aliases[typed]
    assert resolved.unresolved == ()
