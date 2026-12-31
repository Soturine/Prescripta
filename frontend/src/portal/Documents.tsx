import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import FormField from "../components/FormField";
import RecordReading from "../components/records/RecordReading";
import { readAsBase64 } from "../utils/readAsBase64";
import { fetchShares, fetchUploads, ME, openShare, saveShare, sendUpload } from "./client";
import { MAX_PHOTOS, photosToPdf, readPhoto } from "./photoPdf";
import Screen, { Loaded, Problem } from "./Screen";
import { usePerson, useSession, useTitle } from "./session";
import { lastDay, onDate } from "./when";

const MAX_BYTES = 10 * 1024 * 1024;

export function Documents() {
  const { t } = useTranslation();
  const { me } = useSession();
  const person = usePerson();
  const shares = useQuery({ queryKey: ["shares", person.patient_id], queryFn: () => fetchShares(person.patient_id) });
  const title = useTitle(t("portal.documents.title"));
  return (
    <Screen title={title}>
      <Loaded query={shares}>
        {(items) => items.length === 0 ? <p>{t("portal.documents.none")}</p> : (
          <ul className="portal-list">
            {items.map((item) => (
              <li key={item.id}>
                <Link to={String(item.id)}>{item.title}</Link>
                <span className="portal-meta">
                  {t("portal.documents.releasedBy", { name: item.shared_by_name, date: onDate(item.created_at) })}
                  {item.valid_until ? ` ${t("portal.documents.until", { date: lastDay(item.valid_until, me.timezone) })}` : null}
                </span>
                {item.opened ? null : <span className="portal-new">{t("portal.documents.new")}</span>}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      <section>
        <h2>{t("portal.uploads.title")}</h2>
        <p>{t("portal.uploads.intro")}</p>
        {me.read_only ? null : <SendFile />}
        <Uploads />
      </section>
    </Screen>
  );
}

export function DocumentReading() {
  const { t } = useTranslation();
  const { me, choose } = useSession();
  const person = usePerson();
  const client = useQueryClient();
  const id = Number(useParams().id);
  const query = useQuery({
    queryKey: ["share", id],
    queryFn: async () => {
      const content = await openShare(id);
      void client.invalidateQueries({ queryKey: ["shares"] });
      return content;
    },
    // Um conteúdo pode deixar de estar liberado: cada abertura pergunta ao servidor.
    gcTime: 0,
    staleTime: Infinity,
  });
  const download = useMutation({
    // O código de um arquivo vale poucos minutos. Quem demora lendo recebe outro ao tocar no botão.
    mutationFn: async () => {
      const code = (await openShare(id)).download_code;
      if (code) await saveShare(id, code);
    },
  });
  const back = `/portal/${me.institution_id}/documentos`;
  const owner = query.data?.patient_id;
  const mismatch = owner !== undefined && owner !== person.patient_id;
  useEffect(() => {
    if (!mismatch) return;
    // O endereço pode ter vindo de um aviso sobre outra pessoa: a tela inteira passa a ser dela.
    if (me.people.some((item) => item.patient_id === owner)) choose(owner);
    else void client.invalidateQueries({ queryKey: ME });
  }, [mismatch, owner, me, choose, client]);
  const title = useTitle(query.data?.title ?? t("portal.documents.title"));
  return (
    <Screen back={back} title={title}>
      <Loaded query={mismatch ? { ...query, data: undefined } : query}>
        {(item) => (
          <>
            <p className="portal-meta">{t("portal.documents.releasedBy", { name: item.shared_by_name, date: onDate(item.created_at) })}</p>
            {item.outdated ? <p className="portal-note" role="status">{t("portal.documents.outdated")}</p> : null}
            {item.record ? (
              <>
                <p>{t("portal.documents.signedBy", { name: item.record.author_name, profession: t(`professions.${item.record.author_profession}`), date: onDate(item.record.signed_at) })}</p>
                <RecordReading record={{ ...item.record, addenda_list: item.record.addenda }} />
              </>
            ) : null}
            {item.text ? <p className="portal-text">{item.text}</p> : null}
            {item.download_code ? (
              <button className="btn-primary" disabled={download.isPending} onClick={() => download.mutate()} type="button">{t("portal.documents.download")}</button>
            ) : null}
            <Problem error={download.error} />
            <p className="portal-meta">{t("portal.documents.questions")}</p>
          </>
        )}
      </Loaded>
    </Screen>
  );
}

function SendFile() {
  const { t } = useTranslation();
  const person = usePerson();
  const client = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [picker, setPicker] = useState(0);
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const send = useMutation({
    mutationFn: async (pdf: Blob) =>
      sendUpload(person.patient_id, { title: title.trim(), note: note.trim() || null, content_base64: await readAsBase64(pdf) }),
    onSuccess: () => {
      setFiles([]);
      setPicker(picker + 1);
      setTitle("");
      setNote("");
      return client.invalidateQueries({ queryKey: ["uploads"] });
    },
  });

  const prepare = useMutation({
    mutationFn: async () => {
      const pdfs = files.filter((file) => file.type === "application/pdf");
      if (pdfs.length && files.length > 1) return setProblem("mixed");
      if (files.length > MAX_PHOTOS) return setProblem("tooMany");
      let pdf: Blob = files[0];
      if (!pdfs.length) {
        try {
          pdf = photosToPdf(await Promise.all(files.map(readPhoto)));
        } catch {
          return setProblem("unreadable");
        }
      }
      if (pdf.size > MAX_BYTES) return setProblem("tooBig");
      setProblem("");
      await send.mutateAsync(pdf).catch(() => undefined);
    },
  });

  return (
    <form className="grid gap-5" onSubmit={(event) => { event.preventDefault(); setProblem(""); send.reset(); prepare.mutate(); }}>
      <FormField error={problem ? t(`portal.uploads.problems.${problem}`, { count: MAX_PHOTOS }) : undefined} hint={t("portal.uploads.fileHint")} label={t("portal.uploads.file")}>
        <input
          accept="application/pdf,image/*" className="field" key={picker} multiple required type="file"
          onChange={(event) => { setProblem(""); setFiles([...(event.target.files ?? [])]); }}
        />
      </FormField>
      <FormField hint={t("portal.uploads.nameHint")} label={t("portal.uploads.name")}>
        <input className="field" maxLength={180} minLength={2} onChange={(event) => setTitle(event.target.value)} required value={title} />
      </FormField>
      <FormField hint={t("portal.uploads.noteHint")} label={t("portal.uploads.note")}>
        <textarea className="field" maxLength={500} onChange={(event) => setNote(event.target.value)} rows={3} value={note} />
      </FormField>
      <Problem error={send.error} />
      <button className="btn-primary" disabled={prepare.isPending} type="submit">{t(prepare.isPending ? "portal.uploads.sending" : "portal.uploads.submit")}</button>
      <p aria-live="polite" className="portal-done">{send.isSuccess ? t("portal.uploads.sent") : null}</p>
    </form>
  );
}

function Uploads() {
  const { t } = useTranslation();
  const person = usePerson();
  const query = useQuery({ queryKey: ["uploads", person.patient_id], queryFn: () => fetchUploads(person.patient_id) });
  return (
    <Loaded query={query}>
      {(items) => items.length === 0 ? null : (
        <>
          <h3>{t("portal.uploads.mine")}</h3>
          <ul className="portal-list">
            {items.map((item) => (
              <li key={item.id}>
                <strong>{item.title}</strong>
                <span className="portal-meta">{t("portal.sentOn", { date: onDate(item.created_at) })} {t("portal.uploads.pages", { count: item.pages })}</span>
                <span>{t(`portal.uploads.status.${item.status}`)}</span>
                {item.reason ? <span className="portal-text">{t("portal.uploads.reason", { reason: item.reason })}</span> : null}
              </li>
            ))}
          </ul>
        </>
      )}
    </Loaded>
  );
}
