import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import { addPack, exportPack, recordErrorMessage, type TemplatePack } from "../../services/records";
import type { RecordTemplate } from "../../types/record";
import FormField from "../FormField";

/** O servidor confere o pacote inteiro. Aqui basta saber se dá para mostrar o que ele traz. */
function read(text: string): TemplatePack | null {
  try {
    const found = JSON.parse(text) as TemplatePack | null;
    if (found?.format !== "prescripta.pack/1" || !Array.isArray(found.templates)) return null;
    const shown: unknown[] = [found.name, found.version, found.publisher, found.license, found.description ?? "", ...found.templates.map((item) => item?.title)];
    return shown.every((text) => typeof text === "string") ? found : null;
  } catch {
    return null;
  }
}

export default function TemplatePacks({ templates }: { templates: RecordTemplate[] }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [pack, setPack] = useState<TemplatePack | "invalid" | null>(null);
  const [exporting, setExporting] = useState(false);
  const add = useMutation({
    mutationFn: addPack,
    onSuccess: () => { setPack(null); return client.invalidateQueries({ queryKey: ["record-templates"] }); },
  });
  const published = templates.filter((item) => item.published);

  return (
    <section aria-labelledby="template-packs" className="surface-card grid gap-4 p-4 sm:p-5">
      <div>
        <h2 className="text-lg font-bold" id="template-packs">{t("packs.title")}</h2>
        <p className="mt-1 max-w-[72ch] text-sm text-slate-600">{t("packs.hint")}</p>
      </div>
      <FormField label={t("packs.file")}>
        <input
          accept="application/json,.json"
          className="field"
          onChange={(event) => {
            add.reset();
            const file = event.target.files?.[0];
            if (file) void file.text().then((text) => setPack(read(text) ?? "invalid"));
            else setPack(null);
          }}
          type="file"
        />
      </FormField>
      {pack === "invalid" ? <p className="field-error" role="alert">{t("packs.invalid")}</p> : pack ? (
        <div className="subtle-panel grid gap-3 p-4">
          <div>
            <h3 className="font-bold">{pack.name}</h3>
            <p className="text-sm text-slate-600">{t("packs.about", { version: pack.version, publisher: pack.publisher, license: pack.license })}</p>
            {pack.description ? <p className="mt-2 text-sm">{pack.description}</p> : null}
          </div>
          <ul className="list-disc pl-5 text-sm">{pack.templates.map((item) => <li key={item.title}>{item.title}</li>)}</ul>
          {add.isError ? <p className="field-error" role="alert">{recordErrorMessage(add.error)}</p> : null}
          <button className="btn-primary justify-self-start" disabled={add.isPending} onClick={() => add.mutate(pack)} type="button">{t("packs.add")}</button>
        </div>
      ) : null}
      {add.isSuccess ? <p role="status">{t("packs.added")}</p> : null}
      {exporting ? <Export onDone={() => setExporting(false)} published={published} /> : published.length ? <button className="btn-secondary justify-self-start" onClick={() => setExporting(true)} type="button">{t("packs.export")}</button> : null}
    </section>
  );
}

function Export({ onDone, published }: { onDone: () => void; published: RecordTemplate[] }) {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<number[]>([]);
  const [about, setAbout] = useState({ name: "", id: "", version: "1.0.0", publisher: "", license: "CC-BY-4.0" });
  const save = useMutation({ mutationFn: () => exportPack({ ...about, locale: currentLocale(), template_ids: chosen }), onSuccess: onDone });
  const field = (key: keyof typeof about, extra: object = {}) => (
    <FormField hint={key === "id" ? t("packs.idHint") : undefined} label={t(`packs.${key}`)}>
      <input className="field" onChange={(event) => setAbout({ ...about, [key]: event.target.value })} required value={about[key]} {...extra} />
    </FormField>
  );
  return (
    <form className="grid gap-4 border-t border-slate-200 pt-4" onSubmit={(event: FormEvent) => { event.preventDefault(); save.mutate(); }}>
      <fieldset className="grid gap-1">
        <legend className="label mb-1">{t("packs.which")}</legend>
        {published.map(({ id, title }) => (
          <label className="flex min-h-11 items-center gap-3 text-sm" key={id}>
            <input checked={chosen.includes(id)} className="h-5 w-5" onChange={(event) => setChosen(event.target.checked ? [...chosen, id] : chosen.filter((item) => item !== id))} type="checkbox" />
            {title}
          </label>
        ))}
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        {field("name", { maxLength: 200 })}
        {field("id", { maxLength: 120, pattern: "[a-z0-9\\-]+(\\.[a-z0-9\\-]+)+" })}
        {field("publisher", { maxLength: 200 })}
        {field("version", { pattern: "\\d{1,4}\\.\\d{1,4}\\.\\d{1,4}" })}
        {field("license", { maxLength: 60 })}
      </div>
      {save.isError ? <p className="field-error" role="alert">{recordErrorMessage(save.error)}</p> : null}
      <div className="flex flex-wrap gap-3">
        <button className="btn-primary" disabled={!chosen.length || save.isPending} type="submit">{t("packs.download")}</button>
        <button className="btn-secondary" onClick={onDone} type="button">{t("common.cancel")}</button>
      </div>
    </form>
  );
}
