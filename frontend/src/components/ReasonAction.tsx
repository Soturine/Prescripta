import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import FormField from "./FormField";

/** Botão que, antes de agir, abre o pedido do motivo. O motivo fica guardado junto do que mudou. */
export default function ReasonAction({ label, about, describe, busy, error, onOpen, onSend, minLength = 3, maxLength = 200, children }: {
  label: string;
  /** Nome completo para quem não vê ao lado de que item o botão está. */
  about?: string;
  describe?: string;
  busy: boolean;
  error?: string | null;
  onOpen?: () => void;
  onSend: (reason: string, done: () => void) => void;
  minLength?: number;
  maxLength?: number;
  children?: ReactNode;
}) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) return <button aria-label={about} className="btn-secondary" onClick={() => { setReason(""); onOpen?.(); setOpen(true); }} type="button">{label}</button>;
  return (
    <form aria-label={about ?? label} className="subtle-panel grid w-full gap-4 p-4 text-left" onSubmit={(event: FormEvent) => { event.preventDefault(); onSend(reason.trim(), () => setOpen(false)); }}>
      {describe ? <p className="text-sm">{describe}</p> : null}
      {children}
      <FormField label={t("common.reason")}>
        <input autoComplete="off" className="field" maxLength={maxLength} minLength={minLength} onChange={(event) => setReason(event.target.value)} required value={reason} />
      </FormField>
      {error ? <p className="field-error" role="alert">{error}</p> : null}
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" disabled={busy} type="submit">{label}</button>
        <button className="btn-secondary" onClick={() => setOpen(false)} type="button">{t("common.cancel")}</button>
      </div>
    </form>
  );
}
