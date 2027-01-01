"""Resolve os termos do paciente e do medicamento antes de qualquer regra comparar textos.

As regras só aceitam igualdade exata. Sem esta etapa, "Novalgina", "metamizol" ou "dipyrone"
não coincidem com "dipirona" e o silêncio parece segurança. Aqui um termo recebe os nomes
equivalentes que o catálogo declara, ou é devolvido como não reconhecido, e a cobertura deixa de
ser suficiente. O mesmo vale para o medicamento prescrito: "varfarina sódica" e "paracetamol +
codeína" precisam ser reconhecidos pelos seus princípios ativos. Nada é inferido por semelhança: só
igualdade depois de normalizar, separar a associação e retirar o sal ou o hidrato.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import ActiveIngredientModel, MedicationModel
from app.domain.clinical_state import ABSENT_CODES, MISSING_LABELS, NONE_STATED
from app.domain.medication import Medication
from app.domain.patient import Patient
from app.services.adverse_effect_taxonomy import ADVERSE_EFFECT_TAXONOMY
from app.services.controlled_vocabulary import VOCABULARY
from app.services.dcb_registry import find_dcb
from app.services.normalizer import SYNONYMS, ingredient_parts, normalize_text, without_salt

# Nomes em inglês (INN/USAN) e, quando diferentes, em espanhol dos princípios ativos do catálogo
# demonstrativo.
OTHER_NAMES: dict[str, tuple[str, ...]] = {
    "acido acetilsalicilico": ("aspirin", "aspirina", "acetylsalicylic acid", "aas"),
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
    "cetamina": ("ketamine", "ketamina"),
    "cetoprofeno": ("ketoprofen", "ketoprofeno"),
    "ciprofloxacino": ("ciprofloxacin",),
    "claritromicina": ("clarithromycin",),
    "clavulanato": ("clavulanate", "clavulanic acid", "acido clavulanico"),
    "clindamicina": ("clindamycin",),
    "clozapina": ("clozapine",),
    "codeina": ("codeine",),
    "contraste iodado": (
        "iodinated contrast",
        "iodinated contrast media",
        "contraste yodado",
    ),
    "dexametasona": ("dexamethasone",),
    "diclofenaco": ("diclofenac",),
    "dipirona": ("dipyrone", "metamizole", "metamizol"),
    "doxiciclina": ("doxycycline",),
    "enoxaparina": ("enoxaparin",),
    "espironolactona": ("spironolactone",),
    "fenitoina": ("phenytoin",),
    "fentanil": ("fentanyl", "fentanilo"),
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
    "sinvastatina": ("simvastatin", "simvastatina"),
    "succinilcolina": ("succinylcholine", "suxamethonium"),
    "sulfametoxazol trimetoprima": (
        "sulfamethoxazole trimethoprim",
        "trimethoprim sulfamethoxazole",
        "co trimoxazole",
    ),
    "sulfametoxazol": ("sulfamethoxazole",),
    "tansulosina": ("tamsulosin", "tamsulosina"),
    "trimetoprima": ("trimethoprim",),
    "valproato": ("valproate", "valproic acid", "acido valproico", "valproato de sodio",
                  "divalproato", "divalproato de sodio", "divalproex"),
    "varfarina": ("warfarin", "warfarina"),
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
# Marcas que são associações, pelas bulas brasileiras. Tratá-las como um só princípio ativo
# esconderia os outros de toda comparação.
COMBINED_BRANDS: dict[str, str] = {
    "dorflex": "dipirona + orfenadrina + cafeína",
    "lisador": "dipirona + prometazina + adifenina",
    "neosaldina": "dipirona + isometepteno + cafeína",
}
_ALLERGY_PREFIX = re.compile(
    r"^(?:alergia|alergic[oa]|hipersensibilidade|intolerancia|allergy|allergic|hypersensitivity"
    r"|intolerance)(?: (?:a|ao|aos|as|to))? "
)
_ALLERGY_SUFFIX = re.compile(r" (?:allergy|hypersensitivity|intolerance)$")
# Quem digita a lista de uso costuma juntar dose, forma e frequência ao nome. Nada disso muda a
# substância. O texto limpo só é usado se o que sobra for um nome conhecido.
_DIRECTIONS = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:mg|mcg|µg|ug|g|ml|ui|iu|meq|%)(?:\s*/\s*(?:\d+(?:[.,]\d+)?\s*)?"
    r"(?:ml|l|kg|h|hora|dia|day|dose|gota|comprimido|tablet))?(?!\w)"
    r"|\b\d+\s*(?:x|vez(?:es)?)\s*(?:/|ao|por|a)?\s*(?:dia|semana|day|week)\b"
    r"|\b(?:de\s+)?\d+\s*(?:/|em)\s*\d+\s*(?:h|horas?|hours?)\b"
    r"|\b(?:once|twice)\s+(?:a\s+day|daily)\b|\bdaily\b|\bvia\s+oral\b"
    r"|\b(?:comprimidos?|c[aá]psulas?|gotas|xarope|ampolas?|pomada|creme|tablets?|capsules?)\b"
    r"|\s\d+\s*$",
    re.I,
)
# A reação descrita junto da alergia também não é parte do nome.
_REACTION = re.compile(
    r"\s*[(\-–:,]\s*(?:urtic[aá]ria|rash|exantema|prurido|coceira|angioedema|edema|anafilaxia"
    r"|choque anafil[aá]tico|falta de ar|n[aá]useas?|v[oô]mitos?|hives|itching|swelling"
    r"|anaphylaxis)\s*\)?\s*$",
    re.I,
)
MOST_WORDS_IN_A_NAME = 4
EFFECT_NAMES = {
    normalize_text(name).replace("_", " ")
    for effect in ADVERSE_EFFECT_TAXONOMY
    for name in (effect.code, effect.label)
}
_LABELS = {"allergies": "alergia", "comorbidities": "comorbidade", "medications": "medicamento"}


@dataclass(frozen=True)
class ResolvedPatient:
    patient: Patient
    unresolved: tuple[str, ...]


@dataclass(frozen=True)
class ResolvedMedication:
    medication: Medication
    unresolved: tuple[str, ...]


@dataclass(frozen=True)
class _Components:
    """O que um nome de medicamento contém.

    `identified` são partes que a lista DCB confirma, mas para as quais o catálogo não tem regra:
    servem para casar o mesmo nome dos dois lados e continuam reduzindo a cobertura.
    """

    names: frozenset[str]
    known: frozenset[str]
    unknown: tuple[str, ...]
    identified: dict[str, str]

    def describe(self, label: str) -> list[str]:
        return [
            f"{label} “{part[:80]}”"
            + (
                f" (DCB {self.identified[part]}, sem regra neste catálogo)"
                if part in self.identified
                else ""
            )
            for part in self.unknown
        ]


class ClinicalTermResolver:
    def __init__(self, db: Session | None = None) -> None:
        self._db = db
        self._dcb_numbers: dict[frozenset[str], str | None] = {}
        self._ingredients: dict[str, set[str]] = {}
        self._classes: dict[str, set[str]] = {}
        self._classes_of: dict[str, set[str]] = {}
        self._linked: dict[int, set[str]] = {}
        # Marca → nomes dos princípios ativos; `None` quando a marca pertence a mais de um.
        self._brands: dict[str, set[str] | None] = {}
        self._conditions = {
            *SYNONYMS,
            *SYNONYMS.values(),
            *(entry.normalized_label for entry in VOCABULARY),
            *(normalize_text(entry.code) for entry in VOCABULARY),
        }
        for name, others in OTHER_NAMES.items():
            _group(self._ingredients, [name, *others])
        for names in CLASS_NAMES:
            _group(self._classes, names)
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
                names, pending = self._patient_names(term, kind)
                unresolved.extend(pending)
                if names:
                    aliases[term] = tuple(sorted(names))
        for term in patient.adverse_reactions or []:
            if normalize_text(term) in NONE_STATED:
                continue
            if names := self._mentioned(term):
                aliases[term] = tuple(sorted({*aliases.get(term, ()), *names}))
            else:
                unresolved.append(f"reação adversa “{term.strip()[:80]}”")
        for field in ABSENT_CODES:
            value = getattr(patient, field)
            # Texto livre fora do vocabulário continua valendo como achado a revisar, mas nenhum
            # limite específico por quadro consegue ser comparado com ele.
            if value and normalize_text(value) not in self._conditions:
                unresolved.append(f"{MISSING_LABELS[field]} “{value.strip()[:80]}”")
        return ResolvedPatient(replace(patient, term_aliases=aliases), tuple(unresolved))

    def resolve_medication(self, medication: Medication) -> ResolvedMedication:
        """Nomes e classes de cada princípio ativo do produto prescrito.

        Só o vínculo explícito e o vocabulário conhecido contam. Um princípio ativo que ninguém
        reconhece pode ser o mesmo que o paciente não tolera, então volta como não resolvido.
        """

        parts = self._components(medication.active_ingredient, catalog=True)
        names, known = set(parts.names), set(parts.known)
        pending = parts.describe("medicamento prescrito")
        linked = self._linked.get(medication.active_ingredient_id or 0)
        if linked:
            names |= linked
            known |= linked
            # "valproato" vinculado a "valproato de sódio": o vínculo reconhece o nome inteiro,
            # mas não as partes de uma associação.
            if len(ingredient_parts(medication.active_ingredient)) == 1 and not self._merged(
                normalize_text(medication.active_ingredient)
            ):
                pending = []
        if combined := COMBINED_BRANDS.get(normalize_text(medication.brand_name)):
            brand = self._components(combined)
            names |= brand.names
            known |= brand.known
            pending = list(dict.fromkeys(pending + brand.describe("medicamento prescrito")))
        for name in known:
            names |= self._classes_of.get(name, set())
        for label in (medication.therapeutic_class, *(medication.therapeutic_classes or [])):
            names |= self._classes.get(normalize_text(label), set())
        return ResolvedMedication(
            replace(medication, term_aliases=tuple(sorted(names))),
            tuple(pending),
        )

    def _patient_names(self, term: str, kind: str) -> tuple[set[str], list[str]]:
        """Nomes equivalentes e o que ficou sem reconhecimento."""

        pending = [f"{_LABELS[kind]} “{term.strip()[:80]}”"]
        normalized = normalize_text(term)
        if not normalized or normalized in NONE_STATED:
            return set(), []
        if kind == "comorbidities":
            known = normalized in self._conditions
            return ({normalized}, []) if known else (set(), pending)
        text = _allergen(term) if kind == "allergies" else term
        normalized = normalize_text(text)
        if combined := COMBINED_BRANDS.get(normalized):
            parts = self._components(combined)
            return set(parts.names), parts.describe(_LABELS[kind])
        for source in (self._classes, self._brands):
            if names := source.get(normalized):
                return set(names), []
        parts = self._components(text)
        if parts.unknown:
            cleaned = _DIRECTIONS.sub(" ", _REACTION.sub("", term))
            clean = self._components(_allergen(cleaned) if kind == "allergies" else cleaned)
            if clean.known and len(clean.unknown) < len(parts.unknown):
                parts = clean
        if not (parts.known or parts.identified):
            return set(), pending
        if parts.unknown and not parts.identified:
            return set(parts.names), pending
        return set(parts.names), parts.describe(_LABELS[kind])

    def _mentioned(self, text: str) -> set[str]:
        """Remédios, classes e efeitos citados em uma frase, como "distonia com Plasil"."""

        words = normalize_text(text).replace("_", " ").split()
        found: set[str] = set()
        for size in range(1, MOST_WORDS_IN_A_NAME + 1):
            for start in range(len(words) - size + 1):
                name = " ".join(words[start : start + size])
                for source in (self._ingredients, self._classes, self._brands):
                    found |= source.get(name) or set()
                if name in EFFECT_NAMES:
                    found.add(name)
        return found

    def _components(self, text: str | None, *, catalog: bool = False) -> _Components:
        whole = normalize_text(text)
        names, known, unknown = set(), set(self._ingredients.get(whole, ())), []
        identified: dict[str, str] = {}
        parts = ingredient_parts(text)
        if len(parts) == 1 and not known:
            merged = self._merged(parts[0])
            # No texto do paciente a sobra pode ser uma negação ("suspendeu varfarina"): só separa
            # se todas as partes forem conhecidas.
            if catalog or all(part in self._ingredients for part in merged):
                parts = merged or parts
        for part in parts:
            bare = without_salt(part)
            group = self._ingredients.get(part) or self._ingredients.get(bare)
            names |= {part, bare} - {""}
            if group:
                known |= group
            elif not (len(parts) == 1 and known):
                unknown.append(part)
                if number := self._dcb(part, bare):
                    identified[part] = number
        return _Components(
            frozenset(names | known), frozenset(known), tuple(unknown), identified
        )

    def _merged(self, name: str) -> list[str]:
        """Partes de uma associação gravada sem separador, como "paracetamol codeina".

        Até a v2.0.0 o cadastro perdia o "+". Só nomes inteiros já conhecidos separam o texto; o
        que sobra volta como outra parte, que ninguém reconhece. Sobra de sal não conta.
        """

        if name in self._ingredients or without_salt(name) in self._ingredients:
            return []
        words, found, rest = name.split(), [], []
        while words:
            size = next(
                (n for n in range(len(words), 0, -1) if " ".join(words[:n]) in self._ingredients),
                0,
            )
            if size:
                found.append(" ".join(words[:size]))
            else:
                rest.append(words[0])
            words = words[size or 1 :]
        leftover = " ".join(word for word in rest if word not in {"de", "e", "com"})
        if not found or (len(found) == 1 and not leftover):
            return []
        return [*found, *([leftover] if leftover else [])]

    def _dcb(self, part: str, bare: str) -> str | None:
        if self._db is None:
            return None
        key = frozenset({part, bare} - {""})
        if key not in self._dcb_numbers:
            self._dcb_numbers[key] = find_dcb(self._db, set(key)) if key else None
        return self._dcb_numbers[key]

    def _load_catalog(self, db: Session) -> None:
        products = db.execute(
            select(
                MedicationModel.active_ingredient_id,
                MedicationModel.active_ingredient,
                MedicationModel.brand_name,
                MedicationModel.commercial_aliases,
                MedicationModel.therapeutic_class,
                MedicationModel.therapeutic_classes,
                MedicationModel.contraindications,
            )
        ).all()
        product_names: dict[int, set[str]] = {}
        for row in products:
            # Só um nome simples pode virar sinônimo do princípio vinculado; uma associação não.
            if (
                row.active_ingredient_id is not None
                and len(ingredient_parts(row.active_ingredient)) == 1
            ):
                product_names.setdefault(row.active_ingredient_id, set()).add(row.active_ingredient)
        ingredients = db.execute(
            select(
                ActiveIngredientModel.id,
                ActiveIngredientModel.dcb_name,
                ActiveIngredientModel.synonyms,
                ActiveIngredientModel.common_brands,
                ActiveIngredientModel.therapeutic_classes,
            )
        ).all()
        for row in ingredients:
            _group(self._ingredients, [row.dcb_name, *(row.synonyms or [])])
        for row in ingredients:
            # Todos os princípios ativos já foram carregados: dá para ver a associação gravada
            # sem separador e não fazer dela um sinônimo.
            plain = [name for name in product_names.get(row.id, ()) if not self._merged(name)]
            _group(self._ingredients, [row.dcb_name, *plain])
        for row in ingredients:
            names = self._ingredients.get(normalize_text(row.dcb_name), set())
            self._linked[row.id] = names
            for label in row.therapeutic_classes or []:
                classes = _group(self._classes, [label])
                for name in names:
                    self._classes_of.setdefault(name, set()).update(classes)
            for brand in row.common_brands or []:
                self._brand(brand, names)
        for row in products:
            parts = self._components(row.active_ingredient, catalog=True)
            names = set(parts.names) | self._linked.get(row.active_ingredient_id or 0, set())
            for brand in (row.brand_name, *(row.commercial_aliases or [])):
                self._brand(brand, names)
            for label in (row.therapeutic_class, *(row.therapeutic_classes or [])):
                _group(self._classes, [label])
            self._conditions.update(normalize_text(item) for item in row.contraindications or [])

    def _brand(self, brand: str | None, names: set[str]) -> None:
        """Uma marca comum a princípios ativos diferentes não identifica nenhum deles."""

        key = normalize_text(brand)
        if not key or key in self._ingredients:
            return
        if key not in self._brands:
            self._brands[key] = set(names)
            return
        current = self._brands[key]
        if current is None:
            return
        self._brands[key] = current | names if current & names else None


def _group(groups: dict[str, set[str]], names: Iterable[str | None]) -> set[str]:
    """Une grupos que compartilham um nome, para a ordem de carga não importar."""

    normalized = {normalize_text(name) for name in names} - {""}
    merged = set(normalized)
    for name in normalized:
        merged |= groups.get(name, set())
    for name in merged:
        groups[name] = merged
    return merged


def _allergen(text: str) -> str:
    """O que vem depois de "alergia a". Sem esse prefixo, o texto fica como foi digitado."""

    normalized = normalize_text(text)
    bare = _ALLERGY_SUFFIX.sub("", _ALLERGY_PREFIX.sub("", normalized))
    return text if bare == normalized else bare
