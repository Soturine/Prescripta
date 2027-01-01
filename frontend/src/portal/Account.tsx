import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import FormField from "../components/FormField";
import InstallButton from "../components/InstallButton";
import { currentLocale, SUPPORTED_LOCALES } from "../i18n";
import { changePassword, endDevice, exportData, fetchDevices, fetchPreferences, forget, logout, ME, savePreferences } from "./client";
import Screen, { Loaded, Problem } from "./Screen";
import { allows, useSession } from "./session";
import { TermsSection } from "./Terms";
import type { Person, Preferences } from "./types";
import { onDate } from "./when";

export default function Account() {
  const { t } = useTranslation();
  const { me, person } = useSession();
  const client = useQueryClient();
  const leave = useMutation({ mutationFn: logout, onSuccess: () => forget(client) });
  return (
    <Screen title={t("portal.account.title")}>
      <div className="grid justify-items-start gap-3">
        <p>{me.name}<br />{me.email}</p>
        <InstallButton />
        <button className="btn-secondary" disabled={leave.isPending} onClick={() => leave.mutate()} type="button">{t("portal.account.leave")}</button>
        <Problem error={leave.error} />
      </div>
      <Messages />
      <Password />
      <Devices />
      <TermsSection />
      {person && allows(person, "requests") ? <Export person={person} /> : null}
    </Screen>
  );
}

function Messages() {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["account", "preferences"], queryFn: fetchPreferences });
  return (
    <section>
      <h2>{t("portal.messages.title")}</h2>
      <p>{t("portal.messages.intro")}</p>
      <Loaded query={query}>{(current) => <MessagesForm current={current} />}</Loaded>
    </section>
  );
}

const WAYS = ["by_email", "by_sms", "by_whatsapp"] as const;
type Way = (typeof WAYS)[number];
const HOURS = Array.from({ length: 24 }, (_, hour) => hour);
const hourLabel = (hour: number) => `${String(hour).padStart(2, "0")}:00`;

function MessagesForm({ current }: { current: Preferences }) {
  const { t } = useTranslation();
  const { me } = useSession();
  const client = useQueryClient();
  const [values, setValues] = useState(current);
  const [locale, setLocale] = useState(me.locale);
  const byPhone = values.by_sms || values.by_whatsapp;
  const save = useMutation({
    mutationFn: () =>
      savePreferences({
        by_email: values.by_email, by_sms: values.by_sms, by_whatsapp: values.by_whatsapp,
        // Com os dois canais desligados o campo some: um número pela metade não pode impedir a escolha.
        phone: byPhone ? values.phone?.replace(/[\s().-]/g, "") || null : current.phone, timezone: values.timezone,
        quiet_start: values.quiet_start, quiet_end: values.quiet_end, locale,
      }),
    onSuccess: (saved) => { setValues(saved); client.setQueryData(["account", "preferences"], saved); return client.invalidateQueries({ queryKey: ME }); },
  });
  const change = (next: Partial<Preferences>) => { save.reset(); setValues({ ...values, ...next }); };
  const state = (key: Way) => current.channels?.[key.slice(3) as "email" | "sms" | "whatsapp"] ?? "simulated";
  // Canal desligado some, menos para quem o escolheu antes e ainda pode desfazer.
  const offered = WAYS.filter((key) => state(key) !== "off" || values[key]);
  const pretend = offered.filter((key) => state(key) === "simulated");
  const channel = (key: Way) => (
    <label key={key}>
      <input checked={values[key]} onChange={(event) => change({ [key]: event.target.checked })} type="checkbox" />
      {t(`portal.messages.${key}`, { email: me.email })}
    </label>
  );

  return (
    <form className="grid gap-5" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <fieldset className="portal-choices">
        <legend>{t("portal.messages.channels")}</legend>
        {offered.map(channel)}
        {offered.length ? null : <p>{t("portal.messages.noChannel")}</p>}
      </fieldset>
      {pretend.length ? <p className="portal-note">{pretend.length === offered.length ? t("portal.messages.simulated") : t("portal.messages.simulatedSome", { list: new Intl.ListFormat(currentLocale()).format(pretend.map((key) => t(`portalAdmin.messages.channels.${key.slice(3)}`))) })}</p> : null}
      {current.email_failed_at ? <p className="portal-note" role="status">{t("portal.messages.emailFailed")}</p> : null}
      {byPhone ? (
        <FormField
          error={current.phone_failed_at && values.phone === current.phone ? t("portal.messages.phoneFailed") : undefined}
          hint={t("portal.messages.phoneHint")} label={t("portal.messages.phone")}
        >
          <input autoComplete="tel" className="field" onChange={(event) => change({ phone: event.target.value })} pattern="\+[0-9 \(\)\-.]{8,24}" required title={t("portal.messages.phoneHint")} type="tel" value={values.phone ?? ""} />
        </FormField>
      ) : null}
      <FormField label={t("portal.messages.language")}>
        <select className="field" onChange={(event) => { save.reset(); setLocale(event.target.value); }} value={locale}>
          {SUPPORTED_LOCALES.map((item) => <option key={item} value={item}>{t(`locale.${item}`)}</option>)}
        </select>
      </FormField>
      <fieldset className="portal-hours">
        <legend>{t("portal.messages.quiet")}</legend>
        {(["quiet_start", "quiet_end"] as const).map((key) => (
          <label key={key}>
            {t(`portal.messages.${key}`)}
            <select className="field" onChange={(event) => change({ [key]: Number(event.target.value) })} value={values[key]}>
              {HOURS.map((hour) => <option key={hour} value={hour}>{hourLabel(hour)}</option>)}
            </select>
          </label>
        ))}
        <p className="field-hint">{t("portal.messages.quietHint", { zone: values.timezone })}</p>
      </fieldset>
      <Problem error={save.error} />
      <button className="btn-primary" disabled={save.isPending} type="submit">{t("portal.messages.save")}</button>
      <p aria-live="polite" className="portal-done">{save.isSuccess ? t("portal.messages.saved") : null}</p>
    </form>
  );
}

function Password() {
  const { t } = useTranslation();
  const { me } = useSession();
  const client = useQueryClient();
  const [values, setValues] = useState({ current: "", next: "" });
  const change = useMutation({
    mutationFn: () => changePassword(values.current, values.next),
    onSuccess: async () => {
      setValues({ current: "", next: "" });
      await Promise.all([client.invalidateQueries({ queryKey: ME }), client.invalidateQueries({ queryKey: ["account", "devices"] })]);
    },
  });
  return (
    <section>
      <h2>{t("portal.password.title")}</h2>
      {me.password_changed_at && me.password_changed_at !== me.password_reset_by_clinic_at ? <p>{t("portal.password.changedOn", { date: onDate(me.password_changed_at) })}</p> : null}
      {me.password_reset_by_clinic_at ? <p className="portal-note">{t("portal.password.byClinic", { date: onDate(me.password_reset_by_clinic_at) })}</p> : null}
      <form className="grid gap-5" onSubmit={(event: FormEvent) => { event.preventDefault(); change.mutate(); }}>
        <input autoComplete="username" hidden readOnly type="email" value={me.email} />
        <FormField label={t("account.currentPassword")}>
          <input autoComplete="current-password" className="field" maxLength={128} onChange={(event) => setValues({ ...values, current: event.target.value })} required type="password" value={values.current} />
        </FormField>
        <FormField hint={t("portal.invite.passwordNew")} label={t("account.newPassword")}>
          <input autoComplete="new-password" className="field" maxLength={128} minLength={8} onChange={(event) => setValues({ ...values, next: event.target.value })} required type="password" value={values.next} />
        </FormField>
        <Problem error={change.error} />
        <button className="btn-secondary" disabled={change.isPending} type="submit">{t("portal.password.submit")}</button>
        <p aria-live="polite" className="portal-done">{change.isSuccess ? t("portal.password.done") : null}</p>
      </form>
    </section>
  );
}

function Devices() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["account", "devices"], queryFn: fetchDevices });
  const end = useMutation({ mutationFn: endDevice, onSettled: () => client.invalidateQueries({ queryKey: ["account", "devices"] }) });
  return (
    <section>
      <h2>{t("portal.devices.title")}</h2>
      <Loaded query={query}>
        {(items) => (
          <ul className="portal-list">
            {items.map((item) => (
              <li key={item.id}>
                <strong>{item.device || t("portal.devices.unknown")}</strong>
                <span className="portal-meta">{t("portal.devices.since", { date: onDate(item.created_at) })}</span>
                {item.current ? <span>{t("portal.devices.current")}</span> : (
                  <button className="btn-secondary justify-self-start" disabled={end.isPending} onClick={() => end.mutate(item.id)} type="button">{t("portal.devices.end")}</button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      <Problem error={end.error} />
    </section>
  );
}

function Export({ person }: { person: Person }) {
  const { t } = useTranslation();
  const [password, setPassword] = useState("");
  const save = useMutation({ mutationFn: () => exportData(person.patient_id, password), onSettled: () => setPassword("") });
  return (
    <section>
      <h2>{t("portal.export.title")}</h2>
      <p>{t("portal.export.intro", { name: person.name })}</p>
      <form className="grid gap-5" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
        <FormField hint={t("portal.export.passwordHint")} label={t("auth.password")}>
          <input autoComplete="current-password" className="field" maxLength={128} onChange={(event) => setPassword(event.target.value)} required type="password" value={password} />
        </FormField>
        <Problem error={save.error} />
        <button className="btn-secondary" disabled={save.isPending} type="submit">{t("portal.export.submit")}</button>
        <p aria-live="polite" className="portal-done">{save.isSuccess ? t("portal.export.done") : null}</p>
      </form>
    </section>
  );
}
