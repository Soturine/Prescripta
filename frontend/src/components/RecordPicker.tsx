import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useId, useState, type Ref } from "react";
import { useTranslation } from "react-i18next";

import { useSettled } from "../hooks/useSettled";
import type { Listed } from "../services/api";

type Item = { id: number };
type Props<T extends Item> = {
  label: string;
  /** Nome da consulta em cache. A busca entra no fim da chave. */
  name: string;
  find: (query: { q?: string }) => Promise<Listed<T>>;
  describe: (item: T) => string;
  value: number | null;
  onChange: (item: T | null) => void;
  /** Texto de nenhuma escolha. */
  none: string;
  error?: string;
  hint?: string;
  disabled?: boolean;
  searchLabel: string;
  /** Nome do campo no formulário. */
  field?: string;
  /** O campo que recebe o foco quando a escolha falta. */
  ref?: Ref<HTMLSelectElement>;
};

/**
 * Escolha de uma lista que pode ser maior do que a página do servidor. Cabendo tudo, é só a lista; não
 * cabendo, aparece a busca, que pergunta ao servidor. O que já foi escolhido nunca some da lista.
 */
export default function RecordPicker<T extends Item>({
  label, name, find, describe, value, onChange, none, error, hint, disabled, searchLabel, field, ref,
}: Props<T>) {
  const { t } = useTranslation();
  const id = useId();
  const [text, setText] = useState("");
  const [chosen, setChosen] = useState<T | null>(null);
  const q = useSettled(text.trim());
  const query = useQuery({
    queryKey: [name, "picker", q], queryFn: () => find(q ? { q } : {}), placeholderData: keepPreviousData, staleTime: 20_000,
  });
  const found = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const selected = value ? found.find((item) => item.id === value) ?? (chosen?.id === value ? chosen : null) : null;
  const options = selected && !found.includes(selected) ? [selected, ...found] : found;
  const searching = text !== "" || total > found.length;
  const note = error ?? hint;

  return (
    <div className="grid content-start gap-1.5">
      <label className="label" htmlFor={id}>{label}</label>
      {searching ? (
        <input
          aria-label={searchLabel}
          autoComplete="off"
          className="field"
          disabled={disabled}
          onChange={(event) => { event.stopPropagation(); setText(event.target.value); }}
          // Dentro de um formulário, Enter na busca o enviaria.
          onKeyDown={(event) => { if (event.key === "Enter") event.preventDefault(); }}
          placeholder={searchLabel}
          type="search"
          value={text}
        />
      ) : null}
      <select
        aria-describedby={note || searching ? `${id}-note` : undefined}
        aria-invalid={Boolean(error)}
        className="field"
        disabled={disabled}
        id={id}
        name={field}
        ref={ref}
        onChange={(event) => {
          const item = options.find((option) => option.id === Number(event.target.value)) ?? null;
          setChosen(item);
          onChange(item);
        }}
        value={selected?.id ?? 0}
      >
        <option value={0}>{none}</option>
        {options.map((item) => <option key={item.id} value={item.id}>{describe(item)}</option>)}
      </select>
      <div aria-live="polite" id={`${id}-note`}>
        {error ? <span className="field-error" role="alert">{error}</span> : null}
        {query.isError ? <span className="field-error">{t("picker.failed")} <button className="font-bold underline" onClick={() => void query.refetch()} type="button">{t("common.tryAgain")}</button></span> : null}
        {searching && !query.isError ? (
          <span className="field-hint">{total ? t("picker.shown", { shown: found.length, count: total }) : t("picker.nothing")}</span>
        ) : null}
        {hint && !error ? <span className="field-hint block">{hint}</span> : null}
      </div>
    </div>
  );
}
