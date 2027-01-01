from enum import StrEnum


class UserRole(StrEnum):
    ADMIN = "admin"
    MEDICO = "medico"
    ENFERMAGEM = "enfermagem"
    FARMACEUTICO = "farmaceutico"
    PSICOLOGO = "psicologo"
    AUDITOR = "auditor"
    PESQUISADOR = "pesquisador"
    CLINICAL_SAFETY_OFFICER = "clinical_safety_officer"
    RECEPCAO = "recepcao"
    FISIOTERAPEUTA = "fisioterapeuta"
    FONOAUDIOLOGO = "fonoaudiologo"
    NUTRICIONISTA = "nutricionista"
    DENTISTA = "dentista"
    # Outra profissão de saúde. O nome dela fica no registro profissional da conta.
    PROFISSIONAL_SAUDE = "profissional_saude"


class Profession(StrEnum):
    ADMINISTRATION = "administration"
    MEDICINE = "medicine"
    NURSING = "nursing"
    PHARMACY = "pharmacy"
    PSYCHOLOGY = "psychology"
    AUDIT = "audit"
    RESEARCH = "research"
    CLINICAL_SAFETY = "clinical_safety"
    RECEPTION = "reception"
    PHYSIOTHERAPY = "physiotherapy"
    SPEECH_THERAPY = "speech_therapy"
    NUTRITION = "nutrition"
    DENTISTRY = "dentistry"
    OTHER_HEALTH = "other_health"


class Capability(StrEnum):
    DASHBOARD_VIEW = "dashboard.view"
    PATIENT_CREATE = "patient.create"
    PATIENT_READ = "patient.read"
    PATIENT_WRITE = "patient.write"
    PATIENT_SENSITIVE_PSYCHOLOGY_READ = "patient.sensitive_psychology.read"
    PRESCRIPTION_CHECK = "prescription.check"
    PRESCRIPTION_OVERRIDE = "prescription.override"
    MEDICATION_READ = "medication.read"
    MEDICATION_MANAGE = "medication.manage"
    RECONCILIATION_REVIEW = "reconciliation.review"
    ADMINISTRATION_REVIEW = "administration.review"
    NURSING_PROTOCOL_PRESCRIBE = "nursing.protocol_prescribe"
    CLINICAL_PROTOCOL_READ = "clinical_protocol.read"
    CLINICAL_PROTOCOL_MANAGE = "clinical_protocol.manage"
    CLINICAL_PROTOCOL_REVIEW = "clinical_protocol.review"
    PHARMACY_INTERVENTION_READ = "pharmacy.intervention.read"
    PHARMACY_INTERVENTION_WRITE = "pharmacy.intervention.write"
    PHARMACY_INTERVENTION_DECIDE = "pharmacy.intervention.decide"
    PHARMACY_RECONCILIATION_WRITE = "pharmacy.reconciliation.write"
    PHARMACY_FORMULATION_REVIEW = "pharmacy.formulation.review"
    RESEARCH_STUDY_READ = "research.study.read"
    RESEARCH_STUDY_CREATE = "research.study.create"
    RESEARCH_STUDY_WRITE = "research.study.write"
    RESEARCH_STUDY_REVIEW = "research.study.review"
    RESEARCH_COHORT_READ = "research.cohort.read"
    RESEARCH_COHORT_WRITE = "research.cohort.write"
    RESEARCH_COHORT_EXECUTE = "research.cohort.execute"
    RESEARCH_CONCEPT_SET_READ = "research.concept_set.read"
    RESEARCH_CONCEPT_SET_WRITE = "research.concept_set.write"
    RESEARCH_ANALYSIS_READ = "research.analysis.read"
    RESEARCH_ANALYSIS_WRITE = "research.analysis.write"
    RESEARCH_ANALYSIS_EXECUTE = "research.analysis.execute"
    RESEARCH_PATIENT_JOURNEY_READ = "research.patient_journey.read"
    RESEARCH_PACKAGE_EXPORT = "research.package.export"
    RESEARCH_AI_USE = "research.ai.use"
    RESEARCH_AGENT_USE = "research.agent.use"
    TERMINOLOGY_READ = "terminology.read"
    TERMINOLOGY_MANAGE = "terminology.manage"
    TERMINOLOGY_MAPPING_PROPOSE = "terminology.mapping.propose"
    TERMINOLOGY_MAPPING_REVIEW = "terminology.mapping.review"
    OMOP_PREVIEW = "omop.preview"
    OMOP_EXPORT = "omop.export"
    EVIDENCE_READ = "evidence.read"
    EVIDENCE_WRITE = "evidence.write"
    DATA_QUALITY_READ = "data_quality.read"
    DATA_QUALITY_RUN = "data_quality.run"
    DATA_QUALITY_ACKNOWLEDGE = "data_quality.acknowledge"
    PATIENT_TIMELINE_READ = "patient.timeline.read"
    PSYCHOLOGY_CONTEXT_WRITE = "psychology.context.write"
    REPORT_READ = "report.read"
    REPORT_CREATE = "report.create"
    PATIENT_GUIDANCE_CREATE = "patient_guidance.create"
    AUDIT_READ = "audit.read"
    SAFETY_REVIEW = "safety.review"
    RULESET_REVIEW = "ruleset.review"
    ACCESS_MANAGE = "access.manage"
    BREAK_GLASS_INVOKE = "break_glass.invoke"
    USER_MANAGE = "user.manage"
    ORGANIZATION_MANAGE = "organization.manage"
    # Leva o prontuário inteiro da organização: nova senha a cada uso, e cada uso na auditoria.
    ORGANIZATION_EXPORT = "organization.export"
    # Só tem efeito para quem é da organização operadora.
    PLATFORM_MANAGE = "platform.manage"
    AI_STATUS_VIEW = "ai.status.view"
    AI_SETTINGS_MANAGE = "ai.settings.manage"
    SYSTEM_HEALTH_VIEW = "system.health.view"
    SCHEDULE_READ_OWN = "schedule.read_own"
    SCHEDULE_READ_UNIT = "schedule.read_unit"
    SCHEDULE_MANAGE = "schedule.manage"
    SCHEDULE_CONFIGURE = "schedule.configure"
    ENCOUNTER_CONDUCT = "encounter.conduct"
    RECORD_READ = "record.read"
    RECORD_WRITE = "record.write"
    # Registro documental da psicologia. Vale só para os registros sob a guarda da própria pessoa.
    RECORD_RESTRICTED = "record.restricted"
    RECORD_TEMPLATE_MANAGE = "record_template.manage"
    # Convida, encerra acesso e responde pedidos do portal. Não lê conteúdo clínico.
    PORTAL_MANAGE = "portal.manage"
    # Libera ao paciente algo que a própria pessoa já pode ler.
    PORTAL_SHARE = "portal.share"
    # Cobra e recebe de quem é atendido. Não vê despesa, repasse nem resultado.
    FINANCE_RECEIVE = "finance.receive"
    # Preço, estorno, despesa, repasse, conciliação, fechamento e exportação.
    FINANCE_MANAGE = "finance.manage"
    # Contrata, troca e cancela a assinatura do Prescripta. Nada a ver com o dinheiro da clínica.
    SUBSCRIPTION_MANAGE = "subscription.manage"
    # Insumos: usar registra saída; cuidar recebe, descarta, conta e corrige.
    STOCK_USE = "stock.use"
    STOCK_MANAGE = "stock.manage"


ROLE_PROFESSION: dict[UserRole, Profession] = {
    UserRole.ADMIN: Profession.ADMINISTRATION,
    UserRole.MEDICO: Profession.MEDICINE,
    UserRole.ENFERMAGEM: Profession.NURSING,
    UserRole.FARMACEUTICO: Profession.PHARMACY,
    UserRole.PSICOLOGO: Profession.PSYCHOLOGY,
    UserRole.AUDITOR: Profession.AUDIT,
    UserRole.PESQUISADOR: Profession.RESEARCH,
    UserRole.CLINICAL_SAFETY_OFFICER: Profession.CLINICAL_SAFETY,
    UserRole.RECEPCAO: Profession.RECEPTION,
    UserRole.FISIOTERAPEUTA: Profession.PHYSIOTHERAPY,
    UserRole.FONOAUDIOLOGO: Profession.SPEECH_THERAPY,
    UserRole.NUTRICIONISTA: Profession.NUTRITION,
    UserRole.DENTISTA: Profession.DENTISTRY,
    UserRole.PROFISSIONAL_SAUDE: Profession.OTHER_HEALTH,
}

# Atendem e registram. Nenhuma regra de prescrição existe para elas no produto.
_THERAPY: tuple[Capability, ...] = (
    Capability.DASHBOARD_VIEW,
    Capability.PATIENT_CREATE,
    Capability.PATIENT_READ,
    Capability.PATIENT_WRITE,
    Capability.PATIENT_TIMELINE_READ,
    Capability.PATIENT_GUIDANCE_CREATE,
    Capability.BREAK_GLASS_INVOKE,
    Capability.SCHEDULE_READ_OWN,
    Capability.ENCOUNTER_CONDUCT,
    Capability.RECORD_READ,
    Capability.RECORD_WRITE,
    Capability.PORTAL_SHARE,
)

PROFESSION_CAPABILITY_TEMPLATES: dict[Profession, tuple[Capability, ...]] = {
    Profession.ADMINISTRATION: (
        Capability.DASHBOARD_VIEW,
        Capability.USER_MANAGE,
        Capability.ORGANIZATION_MANAGE,
        Capability.ORGANIZATION_EXPORT,
        Capability.PLATFORM_MANAGE,
        Capability.ACCESS_MANAGE,
        Capability.CLINICAL_PROTOCOL_READ,
        Capability.CLINICAL_PROTOCOL_MANAGE,
        Capability.CLINICAL_PROTOCOL_REVIEW,
        Capability.MEDICATION_READ,
        Capability.MEDICATION_MANAGE,
        Capability.PATIENT_TIMELINE_READ,
        Capability.RESEARCH_STUDY_READ,
        Capability.RESEARCH_STUDY_CREATE,
        Capability.RESEARCH_STUDY_WRITE,
        Capability.RESEARCH_STUDY_REVIEW,
        Capability.RESEARCH_COHORT_READ,
        Capability.RESEARCH_COHORT_WRITE,
        Capability.RESEARCH_COHORT_EXECUTE,
        Capability.RESEARCH_CONCEPT_SET_READ,
        Capability.RESEARCH_CONCEPT_SET_WRITE,
        Capability.RESEARCH_ANALYSIS_READ,
        Capability.RESEARCH_ANALYSIS_WRITE,
        Capability.RESEARCH_ANALYSIS_EXECUTE,
        Capability.RESEARCH_PATIENT_JOURNEY_READ,
        Capability.RESEARCH_PACKAGE_EXPORT,
        Capability.RESEARCH_AI_USE,
        Capability.RESEARCH_AGENT_USE,
        Capability.TERMINOLOGY_READ,
        Capability.TERMINOLOGY_MANAGE,
        Capability.TERMINOLOGY_MAPPING_PROPOSE,
        Capability.TERMINOLOGY_MAPPING_REVIEW,
        Capability.OMOP_PREVIEW,
        Capability.OMOP_EXPORT,
        Capability.EVIDENCE_READ,
        Capability.EVIDENCE_WRITE,
        Capability.DATA_QUALITY_READ,
        Capability.DATA_QUALITY_RUN,
        Capability.DATA_QUALITY_ACKNOWLEDGE,
        Capability.AUDIT_READ,
        Capability.AI_STATUS_VIEW,
        Capability.AI_SETTINGS_MANAGE,
        Capability.SYSTEM_HEALTH_VIEW,
        # Configura a agenda e lê indicadores agregados; não vê quem está agendado.
        Capability.SCHEDULE_CONFIGURE,
        # Monta o formulário; não lê o que foi escrito nele.
        Capability.RECORD_TEMPLATE_MANAGE,
        Capability.PORTAL_MANAGE,
        Capability.FINANCE_RECEIVE,
        Capability.FINANCE_MANAGE,
        Capability.SUBSCRIPTION_MANAGE,
        Capability.STOCK_MANAGE,
    ),
    # Só agenda e identificação administrativa: nenhuma capacidade clínica, de pesquisa ou painel.
    Profession.RECEPTION: (
        Capability.SCHEDULE_READ_UNIT,
        Capability.SCHEDULE_MANAGE,
        Capability.PORTAL_MANAGE,
        Capability.FINANCE_RECEIVE,
    ),
    Profession.MEDICINE: (
        Capability.DASHBOARD_VIEW,
        Capability.PATIENT_CREATE,
        Capability.PATIENT_READ,
        Capability.PATIENT_WRITE,
        Capability.PRESCRIPTION_CHECK,
        Capability.PRESCRIPTION_OVERRIDE,
        Capability.MEDICATION_READ,
        Capability.REPORT_READ,
        Capability.REPORT_CREATE,
        Capability.PATIENT_GUIDANCE_CREATE,
        Capability.BREAK_GLASS_INVOKE,
        Capability.PATIENT_TIMELINE_READ,
        Capability.CLINICAL_PROTOCOL_READ,
        Capability.PHARMACY_INTERVENTION_DECIDE,
        Capability.AI_STATUS_VIEW,
        Capability.SCHEDULE_READ_OWN,
        Capability.ENCOUNTER_CONDUCT,
        Capability.RECORD_READ,
        Capability.RECORD_WRITE,
        Capability.PORTAL_SHARE,
    ),
    Profession.NURSING: (
        Capability.DASHBOARD_VIEW,
        Capability.PATIENT_READ,
        Capability.PATIENT_WRITE,
        Capability.ADMINISTRATION_REVIEW,
        Capability.NURSING_PROTOCOL_PRESCRIBE,
        Capability.STOCK_USE,
        Capability.PRESCRIPTION_CHECK,
        Capability.CLINICAL_PROTOCOL_READ,
        Capability.MEDICATION_READ,
        Capability.REPORT_READ,
        Capability.PATIENT_GUIDANCE_CREATE,
        Capability.BREAK_GLASS_INVOKE,
        Capability.PATIENT_TIMELINE_READ,
        Capability.AI_STATUS_VIEW,
        Capability.SCHEDULE_READ_OWN,
        Capability.ENCOUNTER_CONDUCT,
        Capability.RECORD_READ,
        Capability.RECORD_WRITE,
        Capability.PORTAL_SHARE,
    ),
    Profession.PHARMACY: (
        Capability.DASHBOARD_VIEW,
        Capability.PATIENT_READ,
        Capability.MEDICATION_READ,
        Capability.RECONCILIATION_REVIEW,
        Capability.PHARMACY_INTERVENTION_READ,
        Capability.PHARMACY_INTERVENTION_WRITE,
        Capability.PHARMACY_RECONCILIATION_WRITE,
        Capability.PHARMACY_FORMULATION_REVIEW,
        Capability.STOCK_MANAGE,
        Capability.PRESCRIPTION_CHECK,
        Capability.REPORT_READ,
        Capability.REPORT_CREATE,
        Capability.PATIENT_GUIDANCE_CREATE,
        Capability.BREAK_GLASS_INVOKE,
        Capability.PATIENT_TIMELINE_READ,
        Capability.AI_STATUS_VIEW,
        Capability.RECORD_READ,
        Capability.RECORD_WRITE,
        Capability.PORTAL_SHARE,
    ),
    Profession.PSYCHOLOGY: (
        Capability.DASHBOARD_VIEW,
        Capability.PATIENT_READ,
        Capability.PATIENT_SENSITIVE_PSYCHOLOGY_READ,
        Capability.PSYCHOLOGY_CONTEXT_WRITE,
        Capability.BREAK_GLASS_INVOKE,
        Capability.SCHEDULE_READ_OWN,
        Capability.ENCOUNTER_CONDUCT,
        Capability.PATIENT_CREATE,
        Capability.PATIENT_WRITE,
        Capability.RECORD_READ,
        Capability.RECORD_WRITE,
        Capability.PORTAL_SHARE,
        Capability.RECORD_RESTRICTED,
    ),
    Profession.AUDIT: (
        Capability.DASHBOARD_VIEW,
        Capability.AUDIT_READ,
        Capability.REPORT_READ,
        Capability.AI_STATUS_VIEW,
        Capability.RESEARCH_STUDY_READ,
        Capability.RESEARCH_COHORT_READ,
        Capability.RESEARCH_CONCEPT_SET_READ,
        Capability.RESEARCH_ANALYSIS_READ,
        Capability.TERMINOLOGY_READ,
        Capability.EVIDENCE_READ,
        Capability.DATA_QUALITY_READ,
    ),
    Profession.RESEARCH: (
        Capability.DASHBOARD_VIEW,
        Capability.RESEARCH_STUDY_READ,
        Capability.RESEARCH_STUDY_CREATE,
        Capability.RESEARCH_STUDY_WRITE,
        Capability.RESEARCH_STUDY_REVIEW,
        Capability.RESEARCH_COHORT_READ,
        Capability.RESEARCH_COHORT_WRITE,
        Capability.RESEARCH_COHORT_EXECUTE,
        Capability.RESEARCH_CONCEPT_SET_READ,
        Capability.RESEARCH_CONCEPT_SET_WRITE,
        Capability.RESEARCH_ANALYSIS_READ,
        Capability.RESEARCH_ANALYSIS_WRITE,
        Capability.RESEARCH_ANALYSIS_EXECUTE,
        Capability.RESEARCH_PATIENT_JOURNEY_READ,
        Capability.RESEARCH_PACKAGE_EXPORT,
        Capability.RESEARCH_AI_USE,
        Capability.RESEARCH_AGENT_USE,
        Capability.TERMINOLOGY_READ,
        Capability.TERMINOLOGY_MAPPING_PROPOSE,
        Capability.TERMINOLOGY_MAPPING_REVIEW,
        Capability.OMOP_PREVIEW,
        Capability.OMOP_EXPORT,
        Capability.EVIDENCE_READ,
        Capability.EVIDENCE_WRITE,
        Capability.DATA_QUALITY_READ,
        Capability.DATA_QUALITY_RUN,
        Capability.DATA_QUALITY_ACKNOWLEDGE,
        Capability.AI_STATUS_VIEW,
    ),
    Profession.CLINICAL_SAFETY: (
        Capability.DASHBOARD_VIEW,
        Capability.AUDIT_READ,
        Capability.SAFETY_REVIEW,
        Capability.RULESET_REVIEW,
        Capability.CLINICAL_PROTOCOL_READ,
        Capability.CLINICAL_PROTOCOL_MANAGE,
        Capability.CLINICAL_PROTOCOL_REVIEW,
        Capability.MEDICATION_READ,
        Capability.REPORT_READ,
        Capability.ACCESS_MANAGE,
        Capability.RESEARCH_STUDY_READ,
        Capability.RESEARCH_STUDY_REVIEW,
        Capability.RESEARCH_COHORT_READ,
        Capability.RESEARCH_CONCEPT_SET_READ,
        Capability.TERMINOLOGY_READ,
        Capability.TERMINOLOGY_MAPPING_REVIEW,
        Capability.OMOP_PREVIEW,
        Capability.EVIDENCE_READ,
        Capability.EVIDENCE_WRITE,
        Capability.DATA_QUALITY_READ,
        Capability.DATA_QUALITY_RUN,
        Capability.DATA_QUALITY_ACKNOWLEDGE,
        Capability.AI_STATUS_VIEW,
        Capability.SYSTEM_HEALTH_VIEW,
    ),
    Profession.PHYSIOTHERAPY: _THERAPY,
    Profession.SPEECH_THERAPY: _THERAPY,
    Profession.NUTRITION: _THERAPY,
    Profession.DENTISTRY: _THERAPY,
    Profession.OTHER_HEALTH: _THERAPY,
}


# Em consultório pequeno, quem atende também marca, recebe e convida para o portal. Só a
# administração concede, pessoa por pessoa: nenhuma conta nasce com isso.
FRONT_DESK = PROFESSION_CAPABILITY_TEMPLATES[Profession.RECEPTION]
OPTIONAL_CAPABILITIES: dict[Profession, tuple[Capability, ...]] = {
    profession: FRONT_DESK
    for profession, template in PROFESSION_CAPABILITY_TEMPLATES.items()
    if Capability.ENCOUNTER_CONDUCT in template
}


def capability_values(profession: Profession | str) -> list[str]:
    normalized = Profession(profession)
    return [capability.value for capability in PROFESSION_CAPABILITY_TEMPLATES[normalized]]
