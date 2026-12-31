import { useTranslation } from "react-i18next";

import StatusPanel from "./ui/StatusPanel";

/** Explicações das regras e relatórios saem em português. Quem usa outro idioma precisa saber antes de gerar. */
export default function PortugueseTextNotice() {
  const { t, i18n } = useTranslation();
  if (i18n.language.startsWith("pt")) return null;
  return <StatusPanel title={t("portugueseText.title")} tone="info">{t("portugueseText.body")}</StatusPanel>;
}
