"""Resolve os termos do paciente contra o catálogo antes de qualquer regra comparar textos.

As regras só aceitam igualdade exata. Sem esta etapa, "Novalgina", "metamizol" ou "dipyrone"
não coincidem com "dipirona" e o silêncio parece segurança. Aqui um termo recebe os nomes
equivalentes que o catálogo declara, ou é devolvido como não reconhecido, e a cobertura deixa de
ser suficiente. Nada é inferido por semelhança: só igualdade depois de normalizar.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import ActiveIngredientModel, MedicationModel
from app.domain.patient import Patient
from app.services.controlled_vocabulary import VOCABULARY
from app.services.normalizer import SYNONYMS, normalize_text

# Nomes em inglês (INN/USAN) dos princípios ativos do catálogo demonstrativo.
ENGLISH_NAMES: dict[str, tuple[str, ...]] = {
    "acido acetilsalicilico": ("aspirin", "acetylsalicylic acid", "aas"),
    "amitriptilina": ("amitriptyline",),
    "amlodipino": ("amlodipine",),
    "amoxicilina": ("amoxicillin",),
    "azitromicina": ("azithromycin",),
    "budesonida": ("budesonide",),
    "bupivacaina": ("bupivacaine",),
    "bupropiona": ("bupropion",),
    "carbamazepina": ("carbamazepine",),
    "cefalexina": ("cephalexin", "cefalexin"),
    "ceftriaxona": ("ceftriaxone",),
    "celecoxibe": ("celecoxib",),
    "cetamina": ("ketamine",),
    "cetoprofeno": ("ketoprofen",),
    "ciprofloxacino": ("ciprofloxacin",),
    "claritromicina": ("clarithromycin",),
    "clindamicina": ("clindamycin",),
    "clozapina": ("clozapine",),
    "codeina": ("codeine",),
    "contraste iodado": ("iodinated contrast", "iodinated contrast media"),
    "dexametasona": ("dexamethasone",),
    "diclofenaco": ("diclofenac",),
    "dipirona": ("dipyrone", "metamizole"),
    "doxiciclina": ("doxycycline",),
    "enoxaparina": ("enoxaparin",),
    "espironolactona": ("spironolactone",),
    "fenitoina": ("phenytoin",),
    "fentanil": ("fentanyl",),
    "fluoxetina": ("fluoxetine",),
    "furosemida": ("furosemide",),
    "glibenclamida": ("glibenclamide", "glyburide"),
    "heparina": ("heparin",),
    "hidroclorotiazida": ("hydrochlorothiazide",),
    "ibuprofeno": ("ibuprofen",),
    "insulina nph": ("nph insulin",),
    "insulina regular": ("regular insulin",),
    "lamotrigina": ("lamotrigine",),
    "levofloxacino": ("levofloxacin",),
    "lidocaina": ("lidocaine",),
    "lisdexanfetamina": ("lisdexamfetamine",),
    "litio": ("lithium", "lithium carbonate"),
    "losartana": ("losartan",),
    "metadona": ("methadone",),
    "metformina": ("metformin",),
    "metilfenidato": ("methylphenidate",),
    "metoclopramida": ("metoclopramide",),
    "metronidazol": ("metronidazole",),
    "morfina": ("morphine",),
    "naproxeno": ("naproxen",),
    "nimesulida": ("nimesulide",),
    "omeprazol": ("omeprazole",),
    "ondansetrona": ("ondansetron",),
    "pantoprazol": ("pantoprazole",),
    "paracetamol": ("acetaminophen",),
    "prednisona": ("prednisone",),
    "quetiapina": ("quetiapine",),
    "rifabutina": ("rifabutin",),
    "rifampicina": ("rifampicin",),
    "risperidona": ("risperidone",),
    "rocuronio": ("rocuronium",),
    "salbutamol": ("albuterol",),
    "sertralina": ("sertraline",),
    "sinvastatina": ("simvastatin",),
    "succinilcolina": ("succinylcholine", "suxamethonium"),
    "sulfametoxazol trimetoprima": (
        "sulfamethoxazole trimethoprim",
        "trimethoprim sulfamethoxazole",
        "co trimoxazole",
    ),
    "tansulosina": ("tamsulosin",),
    "valproato": ("valproate", "valproic acid", "acido valproico", "valproato de sodio"),
    "varfarina": ("warfarin",),
    "venlafaxina": ("venlafaxine",),
}
CLASS_NAMES: tuple[tuple[str, ...], ...] = (
    (
        "anti inflamatorio nao esteroidal",
        "anti inflamatorios nao esteroidais",
        "aine",
        "aines",
        "nsaid",
        "nsaids",
    ),
)
# "Não há" é resposta conhecida, não termo a comparar.
NONE_STATED = frozenset(
    {
        "nenhum",
        "nenhuma",
        "nega",
        "nega alergias",
        "sem alergias",
        "sem alergias conhecidas",
        "none",
        "none known",
        "no known allergies",
        "no known drug allergies",
        "nka",
        "nkda",
    }
)
_ALLERGY_PREFIX = re.compile(
    r"^(?:alergia|alergic[oa]|hipersensibilidade|intolerancia|allergy|allergic|hypersensitivity"
    r"|intolerance)(?: (?:a|ao|aos|as|to))? "
)
_ALLERGY_SUFFIX = re.compile(r" (?:allergy|hypersensitivity|intolerance)$")
_LABELS = {"allergies": "alergia", "comorbidities": "comorbidade", "medications": "medicamento"}


@dataclass(frozen=True)
class ResolvedPatient:
    patient: Patient
    unresolved: tuple[str, ...]


class ClinicalTermResolver:
    def __init__(self, db: Session | None = None) -> None:
        self._groups: dict[str, set[str]] = {}
        self._conditions = {
            *SYNONYMS,
            *SYNONYMS.values(),
            *(entry.normalized_label for entry in VOCABULARY),
            *(normalize_text(entry.code) for entry in VOCABULARY),
        }
        for name, others in ENGLISH_NAMES.items():
            self._group([name, *others])
        for names in CLASS_NAMES:
            self._group(names)
        if db is not None:
            self._load_catalog(db)

    def resolve(self, patient: Patient) -> ResolvedPatient:
        aliases: dict[str, tuple[str, ...]] = {}
        unresolved: list[str] = []
        for kind, terms in (
            ("allergies", patient.allergies),
            ("medications", patient.current_medications),
            ("comorbidities", patient.comorbidities),
        ):
            for term in terms or []:
                names = self._names(term, kind)
                if names is None:
                    unresolved.append(f"{_LABELS[kind]} “{term.strip()[:80]}”")
                elif names:
                    aliases[term] = tuple(sorted(names))
        return ResolvedPatient(replace(patient, term_aliases=aliases), tuple(unresolved))

    def _names(self, term: str, kind: str) -> set[str] | None:
        """Nomes equivalentes; vazio quando não há o que comparar; `None` se não reconhecido."""

        normalized = normalize_text(term)
        if not normalized or normalized in NONE_STATED:
            return set()
        if kind == "comorbidities":
            return {normalized} if normalized in self._conditions else None
        candidates = [normalized]
        if kind == "allergies":
            bare = _ALLERGY_SUFFIX.sub("", _ALLERGY_PREFIX.sub("", normalized))
            candidates.append(bare)
        for candidate in candidates:
            if candidate in self._groups:
                return set(self._groups[candidate])
        return None

    def _load_catalog(self, db: Session) -> None:
        linked: dict[int, list[str]] = {}
        for row in db.execute(
            select(
                MedicationModel.active_ingredient_id,
                MedicationModel.active_ingredient,
                MedicationModel.brand_name,
                MedicationModel.commercial_aliases,
                MedicationModel.therapeutic_class,
                MedicationModel.therapeutic_classes,
                MedicationModel.contraindications,
            )
        ):
            names = [row.active_ingredient, row.brand_name, *(row.commercial_aliases or [])]
            if row.active_ingredient_id is None:
                self._group(names)
            else:
                linked.setdefault(row.active_ingredient_id, []).extend(names)
            self._classes([row.therapeutic_class, *(row.therapeutic_classes or [])])
            self._conditions.update(normalize_text(item) for item in row.contraindications or [])
        for row in db.execute(
            select(
                ActiveIngredientModel.id,
                ActiveIngredientModel.dcb_name,
                ActiveIngredientModel.synonyms,
                ActiveIngredientModel.common_brands,
                ActiveIngredientModel.therapeutic_classes,
            )
        ):
            self._group(
                [
                    row.dcb_name,
                    *(row.synonyms or []),
                    *(row.common_brands or []),
                    *linked.get(row.id, []),
                ]
            )
            self._classes(row.therapeutic_classes or [])

    def _classes(self, names: Iterable[str | None]) -> None:
        for name in names:
            self._group([name])

    def _group(self, names: Iterable[str | None]) -> None:
        """Une grupos que compartilham um nome, para a ordem de carga não importar."""

        normalized = {normalize_text(name) for name in names} - {""}
        merged = set(normalized)
        for name in normalized:
            merged |= self._groups.get(name, set())
        for name in merged:
            self._groups[name] = merged
