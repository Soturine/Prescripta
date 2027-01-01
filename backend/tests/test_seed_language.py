"""A demonstração fala o idioma de quem abre; sem escolha, fala português."""

import json
import re
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import seed
from app.database.clinic_models import ClinicServiceModel
from app.database.models import (
    ActiveIngredientModel,
    InstitutionModel,
    MedicationModel,
    ResearchStudyModel,
    UserModel,
)
from app.database.record_models import RecordTemplateModel
from app.database.seed_texts import TEXTS
from app.services.normalizer import normalize_text

CATALOGS = Path(__file__).parents[2] / "frontend/src/i18n/locales"


@pytest.mark.parametrize(
    ("locale", "clinic", "physician", "services", "study"),
    [
        (None, "Clínica Demonstração", "Médico geral demo", {"Consulta", "Retorno"}, "Estudo"),
        ("en-US", "Demo Clinic", "Physician demo", {"Consultation", "Follow-up"}, "Synthetic"),
        ("es-ES", "Clínica Demostración", "Medicina general demo", {"Consulta", "Revisión"},
         "Estudio"),
    ],
)  # fmt: skip
def test_the_demo_speaks_the_language_it_was_loaded_in(
    db_session: Session, locale: str | None, clinic: str, physician: str, services: set, study: str
) -> None:
    for _ in range(2):  # recarregar no início do servidor não duplica nem mistura idiomas
        seed.seed_demo_data(db_session, locale)
    demo = db_session.get(InstitutionModel, "demo")
    assert (demo.name, demo.locale, demo.country) == (clinic, locale or "pt-BR", "BR")
    names = set(db_session.scalars(select(UserModel.name)))
    assert physician in names
    assert set(db_session.scalars(select(ClinicServiceModel.name))) == services
    assert db_session.scalar(select(ResearchStudyModel.title)).startswith(study)
    titles = set(db_session.scalars(select(RecordTemplateModel.title)))
    assert ("Evolução de fisioterapia" in titles) is (locale is None)


def test_every_class_and_route_of_the_demo_catalog_has_a_name_on_the_screen(
    db_session: Session,
) -> None:
    """O catálogo guarda classe e via como a fonte escreveu; a tela tem de saber dizer cada uma."""

    seed.seed_demo_data(db_session)
    ingredients = db_session.scalars(select(ActiveIngredientModel.therapeutic_classes))
    medicines = db_session.scalars(select(MedicationModel)).all()
    used = {
        "classNames": {name for names in ingredients for name in names}
        | {medicine.therapeutic_class for medicine in medicines},
        "routeNames": {route for medicine in medicines for route in medicine.allowed_routes},
    }
    for locale in ("pt-BR", "en-US", "es-ES"):
        known = json.loads((CATALOGS / f"{locale}.json").read_text("utf-8"))["medicationsPage"]
        for group, values in used.items():
            keys = {re.sub(r"[^a-z0-9]+", "_", normalize_text(value)) for value in values}
            assert keys - set(known[group]) == set(), (locale, group)


def test_a_database_loaded_in_one_language_keeps_it(db_session: Session) -> None:
    seed.seed_demo_data(db_session, "es-ES")
    seed.seed_demo_data(db_session, "pt-BR")
    services = set(db_session.scalars(select(ClinicServiceModel.name)))
    assert services == {"Consulta", "Revisión"}


def test_every_text_of_the_seed_has_both_translations() -> None:
    source = open(seed.__file__, encoding="utf-8").read()
    assert len(re.findall(r"\bsay\(", source)) > 40
    assert all(english and spanish for english, spanish in TEXTS.values())


def test_the_clinic_can_change_its_language_and_the_server_still_starts(
    db_session: Session,
) -> None:
    seed.seed_demo_data(db_session)
    db_session.get(InstitutionModel, "demo").locale = "en-US"
    db_session.commit()
    seed.seed_demo_data(db_session)
    services = set(db_session.scalars(select(ClinicServiceModel.name)))
    assert services == {"Consulta", "Retorno"}
