import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { clinicErrorMessage, registerPatient, searchDirectory } from "../../services/clinic";
import type { Named } from "../../types/clinic";
import { formatDay } from "../../utils/zonedTime";
import FormField from "../FormField";

const MIN_QUERY = 2;

/** Busca administrativa: devolve nome e nascimento, nada do prontuário. */
export default function PatientPicker({ value, onChange }: { value: Named | null; onChange: (patient: Named | null) => void }) {
  const { t } = useTranslation();
  const [text, setText] = useState("");
  const [term, setTerm] = useState("");

  useEffect(() => {
    const timer = window.setTimeout(() => setTerm(text.trim()), 250);
    return () => window.clearTimeout(timer);
  }, [text]);

  const query = useQuery({
    queryKey: ["clinic", "directory", term],
    queryFn: () => searchDirectory(term),
    enabled: !value && term.length >= MIN_QUERY,
  });

  if (value) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2">
        <p className="text-sm">
          <span className="label block">{t("schedule.patient")}</span>
          <strong>{value.name}</strong>
        </p>
        <button className="btn-secondary" onClick={() => onChange(null)} type="button">
          {t("schedule.booking.changePatient")}
        </button>
      </div>
    );
  }

  return (
    <div className="grid gap-2">
      <label className="grid gap-1">
        <span className="label">{t("schedule.patient")}</span>
        <input
          autoComplete="off"
          className="field"
          onChange={(event) => setText(event.target.value)}
          placeholder={t("schedule.booking.patientPlaceholder")}
          type="search"
          value={text}
        />
      </label>
      <div aria-live="polite">
        {query.isError ? <p className="field-error">{t("schedule.booking.searchFailed")}</p> : null}
        {query.data?.length === 0 ? <p className="field-hint">{t("schedule.booking.noPatient")}</p> : null}
        <ul className="grid gap-1">
          {query.data?.map((patient) => (
            <li key={patient.id}>
              <button
                className="flex min-h-11 w-full flex-wrap items-baseline justify-between gap-x-4 rounded-lg border border-slate-200 px-3 py-2 text-left text-sm hover:border-ocean"
                onClick={() => onChange(patient)}
                type="button"
              >
                <strong>{patient.name}</strong>
                <span className="text-slate-600">
                  {patient.birth_date
                    ? t("schedule.booking.bornOn", { date: formatDay(patient.birth_date, currentLocale(), { dateStyle: "short" }) })
                    : t("schedule.booking.noBirthDate")}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      {query.data ? <Registration key={term} name={term} onDone={onChange} /> : null}
    </div>
  );
}

/** Fica dentro do formulário de marcação, por isso não é outro `form`. */
function Registration({ name: typed, onDone }: { name: string; onDone: (patient: Named) => void }) {
  const { t } = useTranslation();
  const [form, setForm] = useState({ name: typed, birth_date: "", phone: "", email: "" });
  const register = useMutation({
    mutationFn: () => registerPatient({ ...form, phone: form.phone || null, email: form.email || null }),
    onSuccess: onDone,
  });
  const input = (key: keyof typeof form, type: string) => (
    <input className="field" onChange={(event) => setForm({ ...form, [key]: event.target.value })} type={type} value={form[key]} />
  );
  return (
    <details className="rounded-lg border border-slate-200 px-3">
      <summary className="flex min-h-11 cursor-pointer items-center text-sm font-bold text-ocean">{t("schedule.booking.register")}</summary>
      <div className="grid gap-3 pb-3">
        <p className="field-hint">{t("schedule.booking.registerHint")}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <FormField label={t("schedule.booking.patientName")}>{input("name", "text")}</FormField>
          <FormField label={t("schedule.booking.birthDate")}>{input("birth_date", "date")}</FormField>
          <FormField label={t("schedule.booking.phone")}>{input("phone", "tel")}</FormField>
          <FormField label={t("schedule.booking.email")}>{input("email", "email")}</FormField>
        </div>
        {register.isError ? <p className="field-error" role="alert">{clinicErrorMessage(register.error)}</p> : null}
        <button
          className="btn-secondary justify-self-start"
          disabled={register.isPending || form.name.trim().length < MIN_QUERY || !form.birth_date}
          onClick={() => register.mutate()}
          type="button"
        >
          {t("schedule.booking.registerSubmit")}
        </button>
      </div>
    </details>
  );
}
