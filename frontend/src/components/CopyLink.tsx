import { useTranslation } from "react-i18next";

/** Aparece uma vez: o servidor guarda só o resumo do código, e não há como mostrar de novo. */
export default function CopyLink({ link, label, hint }: { link: string; label: string; hint: string }) {
  const { t } = useTranslation();
  return (
    <div className="subtle-panel grid gap-2 p-4" role="status">
      <label className="grid gap-1.5">
        <span className="label">{label}</span>
        <input className="field" onFocus={(event) => event.target.select()} readOnly value={link} />
      </label>
      <p className="field-hint">{hint}</p>
      <button className="btn-secondary justify-self-start" onClick={() => void navigator.clipboard?.writeText(link)} type="button">{t("common.copy")}</button>
    </div>
  );
}
