import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import FormField from "../components/FormField";
import { fetchProfile, fetchRequests, sendRequest } from "./client";
import Screen, { Loaded, Problem } from "./Screen";
import { usePerson, useSession, useTitle } from "./session";
import { REQUEST_KINDS, type RequestKind } from "./types";
import { onDate, onDay } from "./when";

export default function Requests() {
  const { t } = useTranslation();
  const { me } = useSession();
  const person = usePerson();
  const client = useQueryClient();
  const [kind, setKind] = useState<RequestKind>("correction");
  const [text, setText] = useState("");
  const query = useQuery({ queryKey: ["requests", person.patient_id], queryFn: () => fetchRequests(person.patient_id) });
  const profile = useQuery({ queryKey: ["profile", person.patient_id], queryFn: () => fetchProfile(person.patient_id) });
  const send = useMutation({
    mutationFn: () => sendRequest(person.patient_id, { kind, text: text.trim() }),
    onSuccess: () => { setText(""); return client.invalidateQueries({ queryKey: ["requests"] }); },
  });
  const title = useTitle(t("portal.requests.title"));
  return (
    <Screen title={title}>
      <p>{t("portal.requests.intro")}</p>
      {me.read_only ? null : (
        <form className="grid gap-5" onSubmit={(event) => { event.preventDefault(); send.mutate(); }}>
          <fieldset className="portal-choices">
            <legend>{t("portal.requests.kind")}</legend>
            {REQUEST_KINDS.map((item) => (
              <label key={item}>
                <input checked={kind === item} name="kind" onChange={() => setKind(item)} type="radio" />
                {t(`portal.requests.kinds.${item}`)}
              </label>
            ))}
          </fieldset>
          <FormField hint={t("portal.requests.textHint")} label={t("portal.requests.text")}>
            <textarea className="field" maxLength={2000} minLength={3} onChange={(event) => setText(event.target.value)} required rows={5} value={text} />
          </FormField>
          <Problem error={send.error} />
          <button className="btn-primary" disabled={send.isPending} type="submit">{t("portal.requests.submit")}</button>
          <p aria-live="polite" className="portal-done">{send.isSuccess ? t("portal.requests.sent") : null}</p>
        </form>
      )}

      <section>
        <h2>{t("portal.requests.mine")}</h2>
        <Loaded query={query}>
          {(items) => items.length === 0 ? <p>{t("portal.requests.none")}</p> : (
            <ul className="portal-list">
              {items.map((item) => (
                <li key={item.id}>
                  <strong>{t(`portal.requests.kinds.${item.kind}`)}</strong>
                  <span className="portal-text">{item.text}</span>
                  <span className="portal-meta">
                    {t("portal.sentOn", { date: onDate(item.created_at) })}{" "}
                    {item.outcome ? null : item.responsible ? t("portal.requests.with", { name: item.responsible }) : t("portal.requests.waiting")}
                  </span>
                  {item.outcome ? (
                    <div className="portal-answer">
                      <strong>{t(`portal.requests.outcomes.${item.outcome}`)}</strong>
                      <p className="portal-text">{item.answer}</p>
                      <p className="portal-meta">{t("portal.requests.answeredBy", { name: item.answered_by, date: item.answered_at ? onDate(item.answered_at) : "" })}</p>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </section>

      <section>
        <h2>{t("portal.profile.title")}</h2>
        <p>{t("portal.profile.hint")}</p>
        <Loaded query={profile}>
          {(data) => (
            <dl className="portal-facts">
              {(["name", "birth_date", "phone", "email"] as const).map((key) => (
                <div key={key}>
                  <dt>{t(`portal.profile.${key}`)}</dt>
                  <dd>{data[key] ? (key === "birth_date" ? onDay(data[key]) : data[key]) : t("portal.profile.empty")}</dd>
                </div>
              ))}
            </dl>
          )}
        </Loaded>
      </section>
    </Screen>
  );
}
