import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { fetchStatement, financeErrorMessage, ignoreLine, importStatement, matchLine, reopenLine } from "../../services/finance";
import type { StatementLine, StatementStatus } from "../../types/finance";
import EmptyState from "../EmptyState";
import FormField from "../FormField";
import LoadingState from "../LoadingState";
import ReasonAction from "../ReasonAction";
import Tabs from "../ui/Tabs";
import { Pager, Problem } from "./fields";
import { day, useBook } from "./useBook";

const STATUSES: StatementStatus[] = ["waiting", "matched", "ignored"];

/** Extrato do banco de um lado, livro do outro. A tela sugere; ligar é sempre decisão de alguém. */
export default function Statement() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [status, setStatus] = useState<StatementStatus>("waiting");
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["finance", "statement", status, page], queryFn: () => fetchStatement(page, status) });
  const bring = useMutation({
    mutationFn: async (file: File) => importStatement(await file.text()),
    onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }),
  });
  return (
    <div className="grid gap-5">
      <div className="grid gap-3">
        <FormField hint={t("finance.statement.fileHint")} label={t("finance.statement.file")}>
          <input
            accept=".csv,text/csv" className="field max-w-xl" disabled={bring.isPending}
            onChange={(event) => { const file = event.target.files?.[0]; event.target.value = ""; if (file) bring.mutate(file); }} type="file"
          />
        </FormField>
        <p aria-live="polite" className="text-sm font-bold empty:hidden">{bring.data ? t("finance.statement.imported", bring.data) : null}</p>
        <Problem error={bring.error} />
      </div>
      <Tabs label={t("finance.statement.show")} onChange={(value) => { setPage(1); setStatus(value as StatementStatus); }} options={STATUSES.map((id) => ({ id: `line-${id}`, label: t(`finance.statement.statuses.${id}`) }))} value={`line-${status}`} />
      <div aria-labelledby={`tab-line-${status}`} className="grid gap-4" role="tabpanel">
        {query.isPending ? <LoadingState /> : null}
        <Problem error={query.error} />
        {query.data?.total === 0 ? <EmptyState title={t(`finance.statement.empty.${status}`)} /> : null}
        <ul className="divide-y divide-slate-200 border-y border-slate-200 empty:hidden">
          {query.data?.items.map((line) => <Line key={line.id} line={line} />)}
        </ul>
        <Pager onChange={setPage} page={page} total={query.data?.total ?? 0} />
      </div>
    </div>
  );
}

function Line({ line }: { line: StatementLine }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const book = useBook();
  const after = { onSettled: () => client.invalidateQueries({ queryKey: ["finance"] }) };
  const match = useMutation({ mutationFn: (entryId: number) => matchLine(line.id, entryId), ...after });
  const ignore = useMutation({ mutationFn: (reason: string) => ignoreLine(line.id, reason), ...after });
  const reopen = useMutation({ mutationFn: () => reopenLine(line.id), ...after });
  return (
    <li className="grid gap-3 py-4 text-sm lg:grid-cols-2 lg:gap-8">
      <div className="flex justify-between gap-4">
        <div className="min-w-0"><p className="break-words font-bold">{line.description}</p><p className="text-slate-600">{day(line.occurred_on)}</p></div>
        <span className={`tabular-number shrink-0 font-bold ${line.amount < 0 ? "text-danger" : ""}`}>{book.money(line.amount)}</span>
      </div>
      <div className="grid content-start gap-2">
        {line.status === "waiting" ? (
          <>
            {line.candidates.length === 0 ? <p>{t("finance.statement.noCandidate")}</p> : null}
            {line.candidates.map((item) => (
              <div className="flex flex-wrap items-center justify-between gap-3" key={item.entry_id}>
                <span>{t("finance.statement.candidate", { party: item.party, date: day(item.occurred_on), what: item.method ? t(`finance.methods.${item.method}`) : t(`finance.entries.kind.${item.kind}`) })}</span>
                <button aria-label={t("finance.statement.matchWith", { line: line.description, party: item.party })} className="btn-secondary" disabled={match.isPending} onClick={() => match.mutate(item.entry_id)} type="button">{t("finance.statement.match")}</button>
              </div>
            ))}
            <ReasonAction busy={ignore.isPending} describe={t("finance.statement.ignoreHint")} error={ignore.isError ? financeErrorMessage(ignore.error) : null} label={t("finance.statement.ignore")} onSend={(reason, done) => ignore.mutate(reason, { onSuccess: done })} about={t("finance.statement.ignoreOf", { line: line.description })} />
          </>
        ) : (
          <>
            {line.ignored_reason ? <p>{t("common.reasonGiven", { reason: line.ignored_reason })}</p> : null}
            <button aria-label={t("finance.statement.reopenOf", { line: line.description })} className="btn-secondary justify-self-start" disabled={reopen.isPending} onClick={() => reopen.mutate()} type="button">{t("finance.statement.reopen")}</button>
          </>
        )}
        <Problem error={match.error ?? reopen.error} />
      </div>
    </li>
  );
}
