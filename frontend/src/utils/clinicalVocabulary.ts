import i18n from "../i18n";

export type VocabularyOption = {
  value: string;
  label: string;
};

function clinicalLabel(value: string) {
  const key = `clinicalVocabulary.${value || "not_reported"}`;
  return i18n.exists(key) ? i18n.t(key) : null;
}

// O valor persistido é fixo; o rótulo é lido do catálogo a cada renderização para seguir o idioma ativo.
function vocabulary(values: string[]): VocabularyOption[] {
  return values.map((value) => ({
    value,
    get label() {
      return clinicalLabel(value) ?? value;
    },
  }));
}

export const renalOptions = vocabulary([
  "",
  "sem_doenca_renal_conhecida",
  "doenca_renal_cronica",
  "drc_estagio_1",
  "drc_estagio_2",
  "drc_estagio_3",
  "drc_estagio_4",
  "drc_estagio_5",
  "hemodialise",
  "transplante_renal",
  "calculo_renal_recorrente",
  "funcao_renal_a_revisar",
]);

export const hepaticOptions = vocabulary([
  "",
  "sem_doenca_hepatica_conhecida",
  "esteatose_hepatica",
  "hepatite",
  "cirrose",
  "insuficiencia_hepatica",
  "enzimas_hepaticas_alteradas",
  "funcao_hepatica_a_revisar",
]);

export const cardiacOptions = vocabulary([
  "",
  "sem_doenca_cardiaca_conhecida",
  "arritmia",
  "insuficiencia_cardiaca",
  "doenca_arterial_coronariana",
  "historico_de_infarto",
  "hipertensao",
  "risco_cardiovascular_a_revisar",
]);

export const gastrointestinalOptions = vocabulary([
  "",
  "sem_historico_gastrointestinal_conhecido",
  "gastrite",
  "ulcera",
  "sangramento_gastrointestinal",
  "refluxo_importante",
  "doenca_inflamatoria_intestinal",
  "historico_gastrointestinal_a_revisar",
]);

export function formatClinicalValue(value: string | null | undefined) {
  if (!value) {
    return "-";
  }
  return clinicalLabel(value) ?? value;
}
