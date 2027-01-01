import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import { Download, FileText, FileUp, ScanText } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  createPatientDocument,
  downloadPatientDocument,
  extractPatientDocument,
  fetchPatientDocumentExtraction,
  fetchPatientDocuments,
  readPatientDocumentScans,
  reviewPatientDocumentExtraction,
  uploadPatientDocument,
} from "../services/api";
import type {
  ExtractionCandidate,
  ExtractionCoverage,
  PatientClinicalDocument,
  PatientDocumentExtraction,
  PatientDocumentReviewPayload,
} from "../types/patient";
import { readAsBase64 } from "../utils/readAsBase64";
import LoadingState from "./LoadingState";
import ReleaseButton from "./portal/ReleaseButton";
import Badge from "./ui/Badge";
import StatusPanel from "./ui/StatusPanel";
import { nothingToShow } from "../services/network";
import { instantOf } from "../utils/formatters";

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const PREGNANCY = "pregnancy_or_lactation";
const CATEGORIES = [
  "allergies",
  "medications",
  "conditions",
  "lab_results",
  "adverse_reactions",
  "reproductive_factors",
  "mental_health_factors",
  "past_medications",
  "observations",
  "notes",
] as const;

type Item = { key: string; category: string; value: string; candidate?: ExtractionCandidate };

const itemKey = (category: string, value: string) => `${category}\u0000${value}`;

function toItems(entities: Record<string, unknown> | null, candidates: ExtractionCandidate[] = []): Item[] {
  if (!entities) return [];
  const items: Item[] = [];
  for (const category of CATEGORIES) {
    const values = entities[category];
    if (!Array.isArray(values)) continue;
    for (const value of values.filter((entry): entry is string => typeof entry === "string")) {
      items.push({
        key: itemKey(category, value),
        category,
        value,
        candidate: candidates.find((entry) =>
          entry.value === value &&
          (entry.category === category || (category === "past_medications" && entry.category === "medications")) &&
          (entry.assertion === "affirmed" || entry.assertion === "historical"),
        ),
      });
    }
  }
  if (entities[PREGNANCY] === true) {
    items.push({ key: PREGNANCY, category: PREGNANCY, value: PREGNANCY });
  }
  return items;
}

function toEntities(items: Item[]): Record<string, unknown> {
  const entities: Record<string, unknown> = {};
  for (const item of items) {
    if (item.category === PREGNANCY) entities[PREGNANCY] = true;
    else entities[item.category] = [...((entities[item.category] as string[]) ?? []), item.value];
  }
  return entities;
}

/** O motor lê "1,2" como "12" sem demonstrar dúvida; por isso número de imagem se confere um a um. */
function needsOwnCheck({ value, candidate }: Item): boolean {
  return Boolean(candidate?.from_image && (candidate.uncertain || /\d/.test(value)));
}

function errorKey(error: unknown): string {
  const status = axios.isAxiosError(error) ? error.response?.status : undefined;
  if (status === 429) return "documents.error.scansBusy";
  if (status === 503) return "documents.error.scansFailed";
  if (status === 413) return "documents.error.tooLarge";
  if (status === 422) return "documents.error.invalid";
  return "documents.error.generic";
}

function useRefreshHistory(patientId: number) {
  const queryClient = useQueryClient();
  return async () => {
    await queryClient.invalidateQueries({ queryKey: ["patients", patientId] });
    await queryClient.invalidateQueries({ queryKey: ["audit"] });
  };
}

export default function PatientDocuments({ patientId, canManage }: { patientId: number; canManage: boolean }) {
  const { t } = useTranslation();
  const [openId, setOpenId] = useState<number | null>(null);
  const refresh = useRefreshHistory(patientId);
  const { data: documents = [], isLoading, isError } = useQuery({
    queryKey: ["patients", patientId, "documents"],
    queryFn: () => fetchPatientDocuments(patientId),
  });
  const extract = useMutation({
    mutationFn: (documentId: number) => extractPatientDocument(patientId, documentId),
    onSuccess: async (extraction, documentId) => {
      await refresh();
      if (extraction) setOpenId(documentId);
    },
  });
  const readScans = useMutation({
    mutationFn: async (documentId: number) => {
      await readPatientDocumentScans(patientId, documentId);
      return extractPatientDocument(patientId, documentId);
    },
    onSuccess: (_extraction, documentId) => setOpenId(documentId),
    onSettled: refresh,
  });
  const download = useMutation({
    mutationFn: (documentId: number) => downloadPatientDocument(patientId, documentId),
  });

  return (
    <section aria-labelledby="documents-title" className="surface-card p-5 sm:p-6">
      <h2 className="text-xl font-bold text-ink" id="documents-title">{t("documents.title")}</h2>
      <p className="mt-1 max-w-[68ch] text-sm leading-6 text-slate-600">{t("documents.description")}</p>

      {canManage ? <AttachForm onAttached={refresh} patientId={patientId} /> : null}

      {isLoading ? <div className="mt-6"><LoadingState label={t("documents.title")} /></div> : null}
      {isError || extract.isError || download.isError ? (
        <p className="mt-4 text-sm font-semibold text-danger" role="alert">{t("documents.error.generic")}</p>
      ) : null}
      {readScans.isError ? (
        <p className="mt-4 text-sm font-semibold text-danger" role="alert">{t(errorKey(readScans.error))}</p>
      ) : null}

      <ul className="mt-6 divide-y divide-slate-200 border-t border-slate-200">
        {documents.map((document) => (
          <li className="py-4" key={document.id}>
            <DocumentRow
              canManage={canManage}
              document={document}
              patientId={patientId}
              extracting={extract.isPending && extract.variables === document.id}
              onDownload={() => download.mutate(document.id)}
              onExtract={() => extract.mutate(document.id)}
              onReadScans={() => readScans.mutate(document.id)}
              onToggle={() => setOpenId(openId === document.id ? null : document.id)}
              open={openId === document.id}
              readingScans={readScans.isPending && readScans.variables === document.id}
            />
            {openId === document.id ? (
              <ExtractionReview canManage={canManage} documentId={document.id} documents={documents} patientId={patientId} />
            ) : null}
          </li>
        ))}
      </ul>
      {!isLoading && !isError && !documents.length ? (
        <p className="py-6 text-sm text-slate-600">{t("documents.empty")}</p>
      ) : null}
    </section>
  );
}

function AttachForm({ patientId, onAttached }: { patientId: number; onAttached: () => Promise<void> }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<"pdf" | "text">("pdf");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [fileInputKey, setFileInputKey] = useState(0);
  const [localError, setLocalError] = useState<string | null>(null);
  const attach = useMutation({
    mutationFn: async () => {
      if (mode === "pdf" && file) {
        return uploadPatientDocument(patientId, { title: title.trim(), content_base64: await readAsBase64(file) });
      }
      return createPatientDocument(patientId, {
        document_type: "clinical_note",
        title: title.trim(),
        source_type: "manual_text",
        source_system: "prescripta",
        raw_text: text,
      });
    },
    onSuccess: async () => {
      setTitle("");
      setText("");
      setFile(null);
      setFileInputKey((value) => value + 1);
      await onAttached();
    },
  });

  function chooseFile(next: File | null) {
    attach.reset();
    if (next && next.size > MAX_FILE_BYTES) {
      setFile(null);
      setLocalError("documents.error.tooLarge");
    } else if (next && next.type !== "application/pdf") {
      setFile(null);
      setLocalError("documents.error.notPdf");
    } else {
      setFile(next);
      setLocalError(null);
      if (next && !title.trim()) setTitle(next.name.replace(/\.pdf$/i, "").slice(0, 180));
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    attach.mutate();
  }

  const conflict = axios.isAxiosError(attach.error) && attach.error.response?.status === 409;
  const message = localError ?? (attach.isError ? (conflict ? "documents.error.duplicate" : errorKey(attach.error)) : null);
  const ready = title.trim().length >= 2 && (mode === "pdf" ? Boolean(file) : Boolean(text.trim()));

  return (
    <form className="mt-5 grid gap-4 rounded-lg bg-slate-50 p-4 sm:p-5" onSubmit={submit}>
      <fieldset className="flex flex-wrap gap-x-6 gap-y-2">
        <legend className="sr-only">{t("documents.mode")}</legend>
        {(["pdf", "text"] as const).map((option) => (
          <label className="flex min-h-11 items-center gap-2 text-sm font-semibold text-ink" key={option}>
            <input checked={mode === option} className="h-4 w-4 accent-ocean" name="document-mode" onChange={() => { setMode(option); setLocalError(null); attach.reset(); }} type="radio" />
            {t(option === "pdf" ? "documents.modePdf" : "documents.modeText")}
          </label>
        ))}
      </fieldset>
      {mode === "pdf" ? (
        <label className="grid gap-1.5">
          <span className="label">{t("documents.file")}</span>
          <input accept="application/pdf,.pdf" className="field file:mr-3 file:rounded-md file:border-0 file:bg-cyan-50 file:px-3 file:py-1.5 file:text-sm file:font-semibold file:text-ocean" key={fileInputKey} onChange={(event) => chooseFile(event.target.files?.[0] ?? null)} type="file" />
          <span className="text-xs text-slate-600">{t("documents.fileHint")}</span>
        </label>
      ) : (
        <label className="grid gap-1.5">
          <span className="label">{t("documents.text")}</span>
          <textarea className="field min-h-32" maxLength={20000} onChange={(event) => setText(event.target.value)} value={text} />
          <span className="text-xs text-slate-600">{t("documents.textHint")}</span>
        </label>
      )}
      <label className="grid gap-1.5">
        <span className="label">{t("documents.documentTitle")}</span>
        <input className="field" maxLength={180} onChange={(event) => setTitle(event.target.value)} value={title} />
      </label>
      {message ? <p className="text-sm font-semibold text-danger" role="alert">{t(message)}</p> : null}
      <button className="btn-primary w-fit" disabled={!ready || attach.isPending} type="submit">
        <FileUp aria-hidden="true" className="h-4 w-4" />
        {t(attach.isPending ? "documents.attaching" : "documents.attach")}
      </button>
    </form>
  );
}

function DocumentRow({ document, patientId, open, extracting, readingScans, canManage, onToggle, onExtract, onReadScans, onDownload }: {
  document: PatientClinicalDocument;
  open: boolean;
  extracting: boolean;
  readingScans: boolean;
  canManage: boolean;
  patientId: number;
  onToggle: () => void;
  onExtract: () => void;
  onReadScans: () => void;
  onDownload: () => void;
}) {
  const { t, i18n } = useTranslation();
  const extracted = Object.keys(document.extracted_entities ?? {}).length > 0;
  const scans = document.scans?.pending.length ?? 0;
  const pending = document.review_status === "pending_review";
  const status = extracted ? document.review_status : "pending";
  const tone = !extracted ? "neutral" : pending ? "warning" : document.review_status === "rejected" ? "neutral" : "success";

  return (
    <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
      <div className="flex min-w-0 items-start gap-3">
        <FileText aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-ocean" />
        <div className="min-w-0">
          <h3 className="font-bold text-ink">{document.title}</h3>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-slate-600">
            <Badge tone={tone}>{t(`documents.status.${status}`, { defaultValue: t("documents.status.reviewed") })}</Badge>
            <span>{new Intl.DateTimeFormat(i18n.language, { dateStyle: "medium" }).format(instantOf(document.uploaded_at))}</span>
            {document.file ? <span>{t("documents.pages", { count: document.file.pages_total })}</span> : null}
          </p>
          {scans && !document.scans?.available ? (
            <p className="mt-1 max-w-[60ch] text-sm font-semibold text-amber-900">{t("documents.scans.unavailable", { count: scans })}</p>
          ) : null}
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        {document.file ? (
          <button className="btn-secondary" onClick={onDownload} type="button"><Download aria-hidden="true" className="h-4 w-4" />{t("documents.download")}</button>
        ) : null}
        <ReleaseButton documentId={document.id} patientId={patientId} title={document.title} />
        {canManage && scans && document.scans?.available ? (
          <button className="btn-secondary" disabled={readingScans || extracting} onClick={onReadScans} type="button">
            <ScanText aria-hidden="true" className="h-4 w-4" />
            {t(readingScans ? "documents.scans.reading" : "documents.scans.read", { count: scans })}
          </button>
        ) : null}
        {canManage ? (
          <button className={extracted ? "btn-secondary" : "btn-primary"} disabled={extracting || readingScans} onClick={onExtract} type="button">
            {t(extracting ? "documents.extracting" : extracted ? "documents.extractAgain" : "documents.extract")}
          </button>
        ) : null}
        {extracted ? (
          <button aria-expanded={open} className={pending && !open ? "btn-primary" : "btn-secondary"} onClick={onToggle} type="button">
            {t(open ? "documents.closeReview" : pending && canManage ? "documents.openReview" : "documents.seeReview")}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function ExtractionReview({ patientId, documentId, documents, canManage }: {
  patientId: number;
  documentId: number;
  documents: PatientClinicalDocument[];
  canManage: boolean;
}) {
  const { t } = useTranslation();
  const { data: extraction, isLoading, error } = useQuery({
    queryKey: ["patients", patientId, "documents", documentId, "extraction"],
    queryFn: () => fetchPatientDocumentExtraction(patientId, documentId),
  });
  if (isLoading) return <LoadingState label={t("documents.review.title")} />;
  if (!extraction || nothingToShow({ data: extraction, error })) return <p className="mt-4 text-sm font-semibold text-danger" role="alert">{t("documents.error.load")}</p>;

  return (
    <div className="mt-4 rounded-lg border border-slate-200 p-4 sm:p-5">
      <CheckNotice coverage={extraction.coverage} documents={documents} />
      <CoverageNotice coverage={extraction.coverage} />
      <p className="text-sm text-slate-600">
        {t("documents.review.source")}: {extraction.provider === "fallback" ? t("documents.review.deterministic") : t("documents.review.ai", { provider: extraction.provider })}
      </p>
      {extraction.review_status === "pending_review" && canManage
        ? <ReviewForm extraction={extraction} key={extraction.id} patientId={patientId} />
        : <ReviewOutcome extraction={extraction} />}
      <NotProposed candidates={extraction.candidates ?? []} />
    </div>
  );
}

function CheckNotice({ coverage, documents }: { coverage: ExtractionCoverage | null; documents: PatientClinicalDocument[] }) {
  const { t } = useTranslation();
  const { identity, conflicts = [], same_text_as: same = [], pages } = coverage ?? {};
  const list = (numbers?: number[]) => (numbers?.length ? numbers.join(", ") : null);
  const image = list(pages?.pages_from_image);
  const columns = list(pages?.pages_in_columns);
  const twins = documents.filter((document) => same.includes(document.id)).map((document) => document.title);
  return (
    <>
      {identity?.status === "mismatch" ? (
        <div className="mb-4">
          <StatusPanel title={t("documents.check.otherName")} tone="danger">
            {t("documents.check.otherNameDetail", { name: identity.stated })}
          </StatusPanel>
        </div>
      ) : null}
      {conflicts.length || twins.length || image || columns ? (
        <div className="mb-4">
          <StatusPanel title={t("documents.check.title")} tone="warning">
            <ul className="grid gap-1">
              {conflicts.map((conflict) => (
                <li key={itemKey(conflict.category, conflict.value)}>{t(`documents.check.conflict.${conflict.with}`, { value: conflict.value })}</li>
              ))}
              {twins.length ? <li>{t("documents.check.sameText", { titles: twins.join(", ") })}</li> : null}
              {image ? <li>{t("documents.check.fromImage", { pages: image })}</li> : null}
              {columns ? <li>{t("documents.check.columns", { pages: columns })}</li> : null}
            </ul>
          </StatusPanel>
        </div>
      ) : null}
    </>
  );
}

function CoverageNotice({ coverage }: { coverage: ExtractionCoverage | null }) {
  const { t } = useTranslation();
  const omitted = Object.values(coverage?.omitted_over_limit ?? {}).reduce((sum, value) => sum + value, 0);
  const pages = coverage?.pages;
  if ((!pages || pages.complete) && !omitted) return null;
  return (
    <div className="mb-4">
      <StatusPanel title={t("documents.coverage.title")} tone="warning">
        <ul className="grid gap-1">
          {pages?.pages_needing_ocr.length ? <li>{t("documents.coverage.ocr", { pages: pages.pages_needing_ocr.join(", ") })}</li> : null}
          {pages?.pages_unreadable?.length ? <li>{t("documents.coverage.unreadable", { pages: pages.pages_unreadable.join(", ") })}</li> : null}
          {pages?.pages_failed.length ? <li>{t("documents.coverage.failed", { pages: pages.pages_failed.join(", ") })}</li> : null}
          {pages?.pages_truncated.length ? <li>{t("documents.coverage.truncated", { pages: pages.pages_truncated.join(", ") })}</li> : null}
          {pages?.pages_not_read ? <li>{t("documents.coverage.notRead", { count: pages.pages_not_read })}</li> : null}
          {omitted ? <li>{t("documents.coverage.omitted", { count: omitted })}</li> : null}
        </ul>
        <p className="mt-1 font-semibold">{t("documents.coverage.advice")}</p>
      </StatusPanel>
    </div>
  );
}

function groupByCategory(items: Item[]): Array<[string, Item[]]> {
  const groups = new Map<string, Item[]>();
  for (const item of items) groups.set(item.category, [...(groups.get(item.category) ?? []), item]);
  return [...groups];
}

function ReviewForm({ extraction, patientId }: { extraction: PatientDocumentExtraction; patientId: number }) {
  const { t } = useTranslation();
  const refresh = useRefreshHistory(patientId);
  const items = useMemo(() => toItems(extraction.extracted_entities, extraction.candidates ?? []), [extraction]);
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set());
  const [justification, setJustification] = useState("");
  const review = useMutation({
    mutationFn: (payload: PatientDocumentReviewPayload) =>
      reviewPatientDocumentExtraction(patientId, extraction.id, payload),
    onSettled: refresh,
  });
  const note = justification.trim() || null;

  function toggle(keys: string[], checked: boolean) {
    setSelected((current) => {
      const next = new Set(current);
      for (const key of keys) {
        if (checked) next.add(key);
        else next.delete(key);
      }
      return next;
    });
  }

  if (!items.length) return <p className="mt-4 text-sm text-slate-600">{t("documents.review.nothing")}</p>;

  const conflict = axios.isAxiosError(review.error) && review.error.response?.status === 409;
  return (
    <form
      className="mt-4"
      onSubmit={(event) => {
        event.preventDefault();
        review.mutate({
          decision: "accept",
          accepted_entities: toEntities(items.filter((item) => selected.has(item.key))),
          justification: note,
        });
      }}
    >
      <h3 className="text-lg font-bold text-ink">{t("documents.review.title")}</h3>
      <p className="mt-1 max-w-[68ch] text-sm leading-6 text-slate-600">{t("documents.review.instruction")}</p>
      {groupByCategory(items).map(([category, group]) => {
        const label = t(`documents.category.${category}`);
        const bulk = group.filter((item) => !needsOwnCheck(item));
        const all = bulk.every((item) => selected.has(item.key));
        return (
          <fieldset className="mt-5" key={category}>
            <legend className="text-sm font-bold text-ink">{label}</legend>
            {bulk.length > 1 ? (
              <label className="mt-1 flex min-h-9 w-fit items-center gap-2 text-sm text-slate-600">
                <input checked={all} className="h-4 w-4 accent-ocean" onChange={(event) => toggle(bulk.map((item) => item.key), event.target.checked)} type="checkbox" />
                {t(bulk.length < group.length ? "documents.review.selectRest" : "documents.review.selectGroup", { group: label.toLocaleLowerCase() })}
              </label>
            ) : null}
            <ul className="mt-1 divide-y divide-slate-200 border-y border-slate-200">
              {group.map((item) => (
                <li key={item.key}>
                  <label className="flex cursor-pointer items-start gap-3 py-3 has-checked:bg-cyan-50 sm:px-2">
                    <input checked={selected.has(item.key)} className="mt-1 h-5 w-5 shrink-0 accent-ocean" onChange={(event) => toggle([item.key], event.target.checked)} type="checkbox" />
                    <span className="min-w-0">
                      <span className="block font-semibold text-ink">{item.category === PREGNANCY ? t("documents.pregnancyValue") : item.value}</span>
                      <Excerpt candidate={item.candidate} />
                      {needsOwnCheck(item) ? (
                        <span className="mt-1 block text-sm font-semibold text-amber-900">
                          {t(item.candidate?.uncertain ? "documents.review.uncertainReading" : "documents.review.numberFromImage")}
                        </span>
                      ) : null}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        );
      })}
      <label className="mt-5 grid gap-1.5">
        <span className="label">{t("documents.review.justification")}</span>
        <textarea className="field min-h-20" maxLength={1000} onChange={(event) => setJustification(event.target.value)} value={justification} />
      </label>
      {review.isError ? <p className="mt-3 text-sm font-semibold text-danger" role="alert">{t(conflict ? "documents.error.conflict" : "documents.error.generic")}</p> : null}
      <div className="mt-4 flex flex-wrap gap-2">
        <button className="btn-primary" disabled={review.isPending || !selected.size} type="submit">
          {t(review.isPending ? "documents.review.saving" : "documents.review.submit", { accepted: selected.size, rejected: items.length - selected.size })}
        </button>
        <button className="btn-secondary" disabled={review.isPending} onClick={() => review.mutate({ decision: "reject", justification: note })} type="button">{t("documents.review.rejectAll")}</button>
      </div>
    </form>
  );
}

function Excerpt({ candidate }: { candidate?: ExtractionCandidate }) {
  const { t } = useTranslation();
  if (!candidate) return <span className="mt-1 block text-sm text-slate-600">{t("documents.review.noExcerpt")}</span>;
  return (
    <span className="mt-1 block text-sm leading-6 text-slate-600">
      <span className="sr-only">{t("documents.review.excerpt")}: </span>
      {candidate.excerpt === candidate.value ? null : <><q>{candidate.excerpt}</q>{" "}</>}
      <span className="font-semibold text-slate-700">{t("documents.review.page", { page: candidate.page })}</span>
    </span>
  );
}

function ReviewOutcome({ extraction }: { extraction: PatientDocumentExtraction }) {
  const { t } = useTranslation();
  if (extraction.review_status === "pending_review") {
    return <ItemList items={toItems(extraction.extracted_entities)} title={t("documents.review.title")} />;
  }
  return (
    <div className="mt-4 grid grid-cols-1 gap-5 sm:grid-cols-2">
      <ItemList items={toItems(extraction.accepted_entities)} title={t("documents.review.acceptedList")} />
      <ItemList items={toItems(extraction.rejected_entities)} title={t("documents.review.rejectedList")} />
      {extraction.review_justification ? <p className="text-sm text-slate-600 sm:col-span-2">{extraction.review_justification}</p> : null}
    </div>
  );
}

function ItemList({ title, items }: { title: string; items: Item[] }) {
  const { t } = useTranslation();
  return (
    <div className="mt-2">
      <h3 className="font-bold text-ink">{title} ({items.length})</h3>
      {items.length ? (
        <ul className="mt-2 grid gap-1.5 text-sm text-slate-700">
          {items.map((item) => (
            <li key={item.key}>
              <span className="text-slate-600">{t(`documents.category.${item.category}`)}: </span>
              <span className="font-semibold text-ink">{item.category === PREGNANCY ? t("documents.pregnancyValue") : item.value}</span>
            </li>
          ))}
        </ul>
      ) : <p className="mt-2 text-sm text-slate-600">{t("documents.review.none")}</p>}
    </div>
  );
}

function NotProposed({ candidates }: { candidates: ExtractionCandidate[] }) {
  const { t } = useTranslation();
  const mentions = candidates.filter((item) =>
    item.assertion !== "affirmed" && !(item.assertion === "historical" && item.category === "medications"));
  if (!mentions.length) return null;
  return (
    <details className="mt-5 border-t border-slate-200 pt-4">
      <summary className="cursor-pointer text-sm font-bold text-ocean">{t("documents.review.notProposed", { count: mentions.length })}</summary>
      <p className="mt-2 text-sm text-slate-600">{t("documents.review.notProposedHint")}</p>
      <ul className="mt-2 grid gap-3">
        {mentions.map((item, index) => (
          <li className="text-sm" key={`${item.category}-${item.value}-${item.page}-${index}`}>
            <span className="font-semibold text-ink">{item.value}</span>{" "}
            <Badge>{t(`documents.assertion.${item.assertion}`)}</Badge>
            <Excerpt candidate={item} />
          </li>
        ))}
      </ul>
    </details>
  );
}
