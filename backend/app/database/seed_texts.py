"""Textos da demonstração em inglês e espanhol. Pessoa, medicamento e fonte não se traduzem."""

from contextvars import ContextVar

_language: ContextVar[str] = ContextVar("seed_language", default="pt")

# português: (inglês, espanhol)
TEXTS: dict[str, tuple[str, str]] = {
    "Clínica Demonstração": ("Demo Clinic", "Clínica Demostración"),
    "Espaço Escuta (fictício)": ("Listening Space (made up)", "Espacio Escucha (ficticio)"),
    "Administração Espaço Escuta": ("Listening Space manager", "Administración Espacio Escucha"),
    "Admin Prescripta": ("Admin Prescripta", "Admin Prescripta"),
    "Médico geral demo": ("Physician demo", "Medicina general demo"),
    "Anestesiologia demo": ("Anesthesiology demo", "Anestesiología demo"),
    "Psiquiatria demo": ("Psychiatry demo", "Psiquiatría demo"),
    "Neurologia demo": ("Neurology demo", "Neurología demo"),
    "Oncologia demo": ("Oncology demo", "Oncología demo"),
    "Enfermagem demonstração": ("Nursing demo", "Enfermería demostración"),
    "Auditor demonstração": ("Auditor demo", "Auditoría demostración"),
    "Farmácia clínica demonstração": ("Pharmacy demo", "Farmacia clínica demostración"),
    "Psicologia demonstração": ("Psychology demo", "Psicología demostración"),
    "Psicologia demo": ("Psychology demo", "Psicología demo"),
    "Segurança clínica demonstração": ("Safety demo", "Seguridad clínica demostración"),
    "Pesquisa RWE demonstração": ("Research demo", "Investigación RWE demostración"),
    "Revisão RWE demonstração": ("Research review demo", "Revisión RWE demostración"),
    "Recepção demonstração": ("Reception demo", "Recepción demostración"),
    "Fisioterapia demonstração": ("Physiotherapy demo", "Fisioterapia demostración"),
    "Unidade Central (fictícia)": ("Main Site (made up)", "Sede Central (ficticia)"),
    "Consulta": ("Consultation", "Consulta"),
    "Retorno": ("Follow-up", "Revisión"),
    "Sala 1": ("Room 1", "Sala 1"),
    "Relato fictício: cansa ao subir dois lances de escada.": (
        "Made-up report: gets tired climbing two flights of stairs.",
        "Relato ficticio: se cansa al subir dos tramos de escaleras.",
    ),
    "Joelho direito": ("Right knee", "Rodilla derecha"),
    "Registro fictício de exercícios orientados.": (
        "Made-up note of supervised exercises.",
        "Registro ficticio de ejercicios guiados.",
    ),
    "Rever em duas semanas.": ("Review in two weeks.", "Revisar en dos semanas."),
    "Recepção fictícia, segunda a sexta, das 8h às 18h.": (
        "Made-up front desk, Monday to Friday, 8 am to 6 pm.",
        "Recepción ficticia, de lunes a viernes, de 8:00 a 18:00.",
    ),
    "Autorização fictícia assinada": (
        "Signed made-up authorization",
        "Autorización ficticia firmada",
    ),
    "Como cuidamos dos seus dados": ("How we look after your data", "Cómo cuidamos sus datos"),
    "Explicar o que o portal mostra e quem vê": (
        "Explain what the portal shows and who can see it",
        "Explicar qué muestra el portal y quién lo ve",
    ),
    (
        "Texto fictício, só para demonstração. O portal mostra os seus horários e o que a "
        "clínica liberou para você. O que você envia é lido por uma pessoa da equipe antes "
        "de entrar no prontuário. Você pode pedir correção, cópia ou exclusão dos dados a "
        "qualquer momento, e uma pessoa responde."
    ): (
        "Made-up text, for demonstration only. The portal shows your visits and what the clinic "
        "has shared with you. Someone on the team reads whatever you send before it enters your "
        "record. You can ask for a correction, a copy or the deletion of your data at any time, "
        "and a person will answer.",
        "Texto ficticio, solo para demostración. El portal muestra sus citas y lo que la clínica "
        "ha compartido con usted. Una persona del equipo lee lo que usted envía antes de que "
        "entre en la historia clínica. Puede pedir la corrección, una copia o la eliminación de "
        "sus datos en cualquier momento, y le responderá una persona.",
    ),
    "Para a próxima sessão": ("For your next session", "Para la próxima sesión"),
    "Orientação fictícia: venha com roupa confortável e traga os exames que tiver.": (
        "Made-up advice: wear comfortable clothes and bring any test results you have.",
        "Indicación ficticia: venga con ropa cómoda y traiga las pruebas que tenga.",
    ),
    "Imobiliária fictícia": ("Made-up property agency", "Inmobiliaria ficticia"),
    "Luva de procedimento M": ("Examination gloves, M", "Guantes de exploración M"),
    "Gaze 10 cm": ("Gauze 10 cm", "Gasa 10 cm"),
    "Papel para maca": ("Examination table paper", "Papel para camilla"),
    "caixas": ("boxes", "cajas"),
    "pacotes": ("packs", "paquetes"),
    "rolos": ("rolls", "rollos"),
    "Protocolo demonstrativo de enfermagem": (
        "Demonstration nursing protocol",
        "Protocolo demostrativo de enfermería",
    ),
    "segurança medicamentosa sintética": (
        "synthetic medication safety",
        "seguridad sintética de medicamentos",
    ),
    "Dose sintética requer conferência humana independente.": (
        "Synthetic dose needs an independent human check.",
        "La dosis sintética requiere una comprobación humana independiente.",
    ),
    "Revisar a dimensão e a unidade com o prescritor demonstrativo.": (
        "Review the amount and the unit with the demonstration prescriber.",
        "Revisar la cantidad y la unidad con el prescriptor de la demostración.",
    ),
    "Condição metabólica sintética": (
        "Synthetic metabolic condition",
        "Condición metabólica sintética",
    ),
    "Diagnóstico fictício para validar o motor agregado de coortes.": (
        "Made-up diagnosis used to exercise the aggregate cohort engine.",
        "Diagnóstico ficticio para validar el motor agregado de cohortes.",
    ),
    "Medição sintética para Data Quality": (
        "Synthetic measurement for data quality",
        "Medición sintética para la calidad de datos",
    ),
    "Fixture intencional com unidade desconhecida; não é dado clínico real.": (
        "Made with an unknown unit on purpose; not real clinical data.",
        "Creada a propósito con una unidad desconocida; no es un dato clínico real.",
    ),
    "Medição sintética": ("Synthetic measurement", "Medición sintética"),
    "Estudo sintético de segurança medicamentosa": (
        "Synthetic medication safety study",
        "Estudio sintético de seguridad de medicamentos",
    ),
    "Vertical slice demonstrativo e reprodutível, sem dados reais.": (
        "A reproducible demonstration from start to finish, with no real data.",
        "Demostración reproducible de principio a fin, sin datos reales.",
    ),
    "Qual é o perfil agregado da condição sintética entre pacientes adultos demo?": (
        "What is the aggregate profile of the synthetic condition among adult demo patients?",
        "¿Cuál es el perfil agregado de la condición sintética entre pacientes adultos demo?",
    ),
    "Demonstrar coorte, attrition, provenance e Data Quality determinísticos.": (
        "Show a deterministic cohort, attrition, provenance and data quality.",
        "Mostrar cohorte, attrition, procedencia y calidad de datos deterministas.",
    ),
    "Pacientes adultos exclusivamente sintéticos": (
        "Synthetic adult patients only",
        "Pacientes adultos exclusivamente sintéticos",
    ),
    "Condição codificada na timeline demo": (
        "Condition coded in the demo timeline",
        "Condición codificada en la cronología demo",
    ),
    "Sem comparação causal": ("No causal comparison", "Sin comparación causal"),
    "Presença agregada do evento sintético": (
        "Aggregate presence of the synthetic event",
        "Presencia agregada del evento sintético",
    ),
    "Fixture sem validade clínica ou externa.": (
        "Synthetic data with no clinical or external validity.",
        "Datos sintéticos sin validez clínica ni externa.",
    ),
    "Fixture sintética sem validade clínica ou externa.": (
        "Synthetic data with no clinical or external validity.",
        "Datos sintéticos sin validez clínica ni externa.",
    ),
    "Adultos com condição sintética": (
        "Adults with the synthetic condition",
        "Adultos con la condición sintética",
    ),
    "Adultos": ("Adults", "Adultos"),
    "Condição sintética em até 90 dias": (
        "Synthetic condition within 90 days",
        "Condición sintética en un plazo de 90 días",
    ),
    "Outcome demonstrativo sem validação clínica.": (
        "Demonstration outcome, not clinically validated.",
        "Desenlace demostrativo sin validación clínica.",
    ),
    "Descrever a população sintética elegível.": (
        "Describe the eligible synthetic population.",
        "Describir la población sintética elegible.",
    ),
}


def speak(locale: str | None) -> None:
    """Escolhe o idioma dos textos desta carga. Idioma desconhecido fica em português."""
    _language.set((locale or "").lower()[:2])


def say(text: str) -> str:
    language = _language.get()
    if language not in ("en", "es"):
        return text
    return TEXTS[text][language == "es"]
