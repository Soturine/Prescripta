import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, CheckCircle, Database, ExternalLink, Pencil, RefreshCw, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import EmptyState from "../components/EmptyState";
import ForeignCatalogNotice from "../components/ForeignCatalogNotice";
import LoadingState from "../components/LoadingState";
import MedicationForm from "../components/MedicationForm";
import PageHeader from "../components/PageHeader";
import SourceBadge from "../components/SourceBadge";
import Badge from "../components/ui/Badge";
import ClinicalPictogram from "../components/ui/ClinicalPictogram";
import StatusPanel from "../components/ui/StatusPanel";
import TechnicalDetails from "../components/ui/TechnicalDetails";
import { useAuth } from "../context/AuthContext";
import {
  createMedication,
  bulkImportMedicationKnowledge,
  fetchAdverseEffectTaxonomy,
  fetchActiveIngredients,
  fetchMedicationCurationQueue,
  fetchMedicationCounselingSummary,
  fetchMedications,
  generateMedicationCounselingSummary,
  lookupMedicationKnowledge,
  lookupAnvisaSource,
  reviewMedicationKnowledge,
  reviewMedicationCounselingSummary,
  searchMedicationCatalog,
  updateMedication,
} from "../services/api";
import type {
  AdverseEffectTaxonomyEntry,
  Medication,
  MedicationKnowledgeCurationItem,
  MedicationCounselingSummary,
  MedicationPayload,
} from "../types/medication";
import {
  formatAdverseEffect,
  formatDose,
  formatValidationStatus,
  joinList,
  translateCode,
} from "../utils/formatters";

export default function Medications() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const canManageMedication = can("medication.manage");
  const canReviewCounseling = can("medication.manage");
  const [selectedMedication, setSelectedMedication] = useState<Medication | undefined>();
  const [counselingMedication, setCounselingMedication] = useState<Medication | undefined>();
  const [catalogQuery, setCatalogQuery] = useState("Novalgina");
  const [medicationFilter, setMedicationFilter] = useState("");
  const [sourceFilter, setSourceFilter] = useState("todos");
  const [knowledgeSourceText, setKnowledgeSourceText] = useState("");
  const [bulkImportText, setBulkImportText] = useState(
    '[{"active_ingredient":"amoxicilina","therapeutic_class":"antibiotico","jurisdiction":"BR"}]',
  );
  const queryClient = useQueryClient();
  const { data: medications = [], isLoading, isError, refetch } = useQuery({
    queryKey: ["medications"],
    queryFn: fetchMedications,
  });
  const { data: activeIngredients = [] } = useQuery({
    queryKey: ["active-ingredients"],
    queryFn: fetchActiveIngredients,
  });
  const { data: adverseEffectTaxonomy = [] } = useQuery({
    queryKey: ["adverse-effect-taxonomy"],
    queryFn: fetchAdverseEffectTaxonomy,
  });
  const { data: curationQueue = [] } = useQuery({
    queryKey: ["medication-curation-queue"],
    queryFn: () => fetchMedicationCurationQueue("pending_review"),
  });
  const { data: counselingSummary } = useQuery({
    queryKey: ["medications", counselingMedication?.id, "counseling-summary"],
    queryFn: () => fetchMedicationCounselingSummary(Number(counselingMedication?.id)),
    enabled: Boolean(counselingMedication),
  });
  const { data: catalogResults = [], isFetching: searchingCatalog } = useQuery({
    queryKey: ["medication-catalog", catalogQuery],
    queryFn: () => searchMedicationCatalog(catalogQuery),
    enabled: catalogQuery.trim().length >= 2,
  });
  const { data: anvisaLookup } = useQuery({
    queryKey: ["anvisa-lookup", catalogQuery],
    queryFn: () => lookupAnvisaSource(catalogQuery),
    enabled: catalogQuery.trim().length >= 2,
  });
  const filteredMedications = useMemo(() => {
    const query = medicationFilter.trim().toLowerCase();
    return medications.filter((medication) => {
      const matchesQuery =
        !query ||
        [
          medication.brand_name,
          medication.active_ingredient,
          medication.therapeutic_class,
          ...(medication.commercial_aliases ?? []),
        ]
          .join(" ")
          .toLowerCase()
          .includes(query);
      const matchesSource =
        sourceFilter === "todos" || medication.validation_status === sourceFilter;
      return matchesQuery && matchesSource;
    });
  }, [medications, medicationFilter, sourceFilter]);
  const createMutation = useMutation({
    mutationFn: createMedication,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["medications"] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
  const updateMutation = useMutation({
    mutationFn: (payload: MedicationPayload) =>
      updateMedication(Number(selectedMedication?.id), payload),
    onSuccess: async () => {
      setSelectedMedication(undefined);
      await queryClient.invalidateQueries({ queryKey: ["medications"] });
    },
  });
  const generateCounselingMutation = useMutation({
    mutationFn: () =>
      generateMedicationCounselingSummary(Number(counselingMedication?.id), {
        force_regenerate: false,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["medications", counselingMedication?.id, "counseling-summary"],
      });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const reviewCounselingMutation = useMutation({
    mutationFn: (validation_status: "curated" | "validated") =>
      reviewMedicationCounselingSummary(Number(counselingMedication?.id), {
        summary_id: counselingSummary?.id,
        validation_status,
        justification: "Revisão demonstrativa.",
      }),
    // Também na recusa: ela costuma significar que já existe um texto mais novo.
    onSettled: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["medications", counselingMedication?.id, "counseling-summary"],
      });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const lookupKnowledgeMutation = useMutation({
    mutationFn: () =>
      lookupMedicationKnowledge({
        query: catalogQuery,
        source_name: "fonte_informada",
        source_url: anvisaLookup?.source_url ?? null,
        source_text: knowledgeSourceText || null,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["medication-curation-queue"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const bulkImportMutation = useMutation({
    mutationFn: () =>
      bulkImportMedicationKnowledge({
        source_name: "importacao_lote_v083",
        items: JSON.parse(bulkImportText) as Array<Record<string, unknown>>,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["medication-curation-queue"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const reviewKnowledgeMutation = useMutation({
    mutationFn: (payload: { item: MedicationKnowledgeCurationItem; decision: "approve" | "reject" }) =>
      reviewMedicationKnowledge(payload.item.id, {
        decision: payload.decision,
        edited_payload: payload.item.extracted_payload,
        justification: `Curadoria ${payload.decision}.`,
      }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["medication-curation-queue"] });
      await queryClient.invalidateQueries({ queryKey: ["active-ingredients"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  async function handleSubmit(payload: MedicationPayload) {
    if (selectedMedication) {
      await updateMutation.mutateAsync(payload);
      return;
    }
    await createMutation.mutateAsync(payload);
  }

  return (
    <div className="grid gap-6">
      <PageHeader
        description={t("medicationsPage.description")}
        title={t("medicationsPage.title")}
      />
      <ForeignCatalogNotice />
      <div className="inline-flex items-center gap-2 text-sm font-bold text-ocean"><ClinicalPictogram kind="medicines" />{t("medicationsPage.governed")}</div>

      <StatusPanel title={t("medicationsPage.statusVisible")} tone="info">
        {t("medicationsPage.statusVisibleBody")}
      </StatusPanel>

      <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h2 className="text-lg font-bold text-ink">{t("medicationsPage.searchTitle")}</h2>
            <p className="mt-1 text-sm leading-6 text-slate-600">
              {t("medicationsPage.searchBody")}
            </p>
          </div>
          <label className="grid min-w-[260px] gap-1.5">
            <span className="label">{t("medicationsPage.search")}</span>
            <span className="relative">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400"
              />
              <input
                className="field pl-9"
                onChange={(event) => setCatalogQuery(event.target.value)}
                placeholder="Novalgina, Anador, dipirona"
                value={catalogQuery}
              />
            </span>
          </label>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-[1.2fr_0.8fr]">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-4">
            <div className="flex items-center justify-between gap-3">
              <h3 className="text-sm font-bold text-ink">{t("medicationsPage.results")}</h3>
              {searchingCatalog ? (
                <span className="text-xs font-semibold text-slate-500">{t("medicationsPage.searching")}</span>
              ) : null}
            </div>
            <div className="mt-3 grid gap-3">
              {catalogResults.length ? (
                catalogResults.map((result) => (
                  <article className="rounded-lg border border-slate-200 bg-surface p-3" key={result.active_ingredient.id}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <p className="text-sm font-bold text-ink">
                          {result.active_ingredient.dcb_name}
                        </p>
                        <p className="mt-1 text-xs font-semibold text-slate-500">
                          {result.match_type === "brand_alias"
                            ? t("medicationsPage.aliasResolved")
                            : t("medicationsPage.activeIngredient")}
                        </p>
                      </div>
                      <SourceBadge
                        jurisdiction={result.active_ingredient.jurisdiction}
                        source={result.active_ingredient.source}
                        status={result.active_ingredient.validation_status}
                      />
                    </div>
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {result.active_ingredient.common_brands.map((brand) => (
                        <span className="rounded-lg bg-cyan-50 px-2 py-1 text-xs font-bold text-cyan-900" key={brand}>
                          {brand}
                        </span>
                      ))}
                    </div>
                    <p className="mt-3 text-sm text-slate-600">
                      {t("medicationsPage.classes", { classes: joinList(result.active_ingredient.therapeutic_classes) || "-" })}
                    </p>
                  </article>
                ))
              ) : (
                <p className="text-sm text-slate-500">{t("medicationsPage.noResults")}</p>
              )}
            </div>
          </div>

          <div className="rounded-lg border border-amber-100 bg-amber-50 p-4">
            <div className="flex items-center gap-2">
              <Database aria-hidden="true" className="h-4 w-4 text-amber-800" />
              <h3 className="text-sm font-bold text-amber-950">{t("medicationsPage.officialSource")}</h3>
            </div>
            {anvisaLookup ? (
              <div className="mt-3 grid gap-2 text-sm leading-6 text-amber-950">
                <SourceBadge
                  jurisdiction={anvisaLookup.jurisdiction}
                  source={anvisaLookup.source}
                  status={anvisaLookup.validation_status}
                />
                <p>{t("medicationsPage.lookupStatus", { status: translateCode("medicationsPage.lookupStatuses", anvisaLookup.status) })}</p>
                <p>{t("ragEvidence.activeIngredient", { name: anvisaLookup.active_ingredient ?? t("evidenceSource.pending") })}</p>
                <p>{anvisaLookup.guidance}</p>
                <a
                  className="inline-flex w-fit items-center gap-2 text-sm font-bold text-amber-950 underline"
                  href={anvisaLookup.source_url}
                  rel="noreferrer"
                  target="_blank"
                >
                  {t("medicationsPage.openOfficial")}
                  <ExternalLink aria-hidden="true" className="h-4 w-4" />
                </a>
              </div>
            ) : null}
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_1fr]">
        <div className="rounded-lg border border-cyan-100 bg-surface p-5 shadow-sm">
          <div className="flex items-start gap-3">
            <RefreshCw aria-hidden="true" className="mt-1 h-5 w-5 text-ocean" />
            <div>
              <h2 className="text-lg font-bold text-ink">{t("medicationsPage.assisted")}</h2>
              <p className="mt-1 text-sm leading-6 text-slate-600">
                {t("medicationsPage.assistedBody")}
              </p>
            </div>
          </div>
          <label className="mt-4 grid gap-1.5">
            <span className="label">{t("medicationsPage.sourceText")}</span>
            <textarea
              className="field min-h-28"
              onChange={(event) => setKnowledgeSourceText(event.target.value)}
              placeholder={t("medicationsPage.sourceTextPlaceholder")}
              value={knowledgeSourceText}
            />
          </label>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              className="btn-primary"
              disabled={!canManageMedication || lookupKnowledgeMutation.isPending}
              onClick={() => lookupKnowledgeMutation.mutate()}
              type="button"
            >
              <Search aria-hidden="true" className="h-4 w-4" />
              {t("medicationsPage.structure")}
            </button>
            <button
              className="btn-secondary"
              disabled={!canManageMedication || bulkImportMutation.isPending}
              onClick={() => bulkImportMutation.mutate()}
              type="button"
            >
              <Database aria-hidden="true" className="h-4 w-4" />
              {t("medicationsPage.importBatch")}
            </button>
          </div>
          <label className="mt-4 grid gap-1.5">
            <span className="label">{t("medicationsPage.batchLabel")}</span>
            <textarea
              className="field min-h-24 font-mono text-xs"
              onChange={(event) => setBulkImportText(event.target.value)}
              value={bulkImportText}
            />
          </label>
          {lookupKnowledgeMutation.data ? (
            <div className="mt-4 rounded-lg border border-cyan-100 bg-cyan-50 p-3 text-sm text-cyan-950">
              {t("medicationsPage.sentToCuration", {
                id: lookupKnowledgeMutation.data.id,
                status: formatValidationStatus(lookupKnowledgeMutation.data.review_status),
              })}
            </div>
          ) : null}
          {lookupKnowledgeMutation.isError || bulkImportMutation.isError ? (
            <p className="mt-3 text-sm font-semibold text-danger">
              {t("medicationsPage.structureError")}
            </p>
          ) : null}
        </div>

        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <h2 className="text-lg font-bold text-ink">{t("medicationsPage.curationQueue")}</h2>
          <div className="mt-4 grid max-h-[420px] gap-3 overflow-auto pr-1">
            {curationQueue.length ? (
              curationQueue.map((item) => (
                <article className="rounded-lg border border-slate-100 bg-slate-50 p-4" key={item.id}>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                      <p className="font-bold text-ink">{item.query}</p>
                      <p className="mt-1 text-xs font-semibold text-slate-500">
                        {item.provider}, {formatValidationStatus(item.validation_status)}, {item.source_name}
                      </p>
                    </div>
                    {canManageMedication ? (
                      <div className="flex gap-2">
                        <button
                          className="btn-secondary bg-surface"
                          disabled={reviewKnowledgeMutation.isPending}
                          onClick={() => reviewKnowledgeMutation.mutate({ item, decision: "approve" })}
                          type="button"
                        >
                          <CheckCircle aria-hidden="true" className="h-4 w-4" />
                          {t("medicationsPage.approve")}
                        </button>
                        <button
                          className="btn-secondary bg-surface"
                          disabled={reviewKnowledgeMutation.isPending}
                          onClick={() => reviewKnowledgeMutation.mutate({ item, decision: "reject" })}
                          type="button"
                        >
                          {t("pharmacy.reject")}
                        </button>
                      </div>
                    ) : null}
                  </div>
                  <div className="mt-3">
                    <TechnicalDetails
                      copyValue={JSON.stringify(item.extracted_payload, null, 2)}
                      label={t("medicationsPage.extractedData")}
                    >
                      <pre className="max-h-36 overflow-auto rounded-lg bg-surface p-3 text-xs text-slate-700" tabIndex={0}>
                        {JSON.stringify(item.extracted_payload, null, 2)}
                      </pre>
                    </TechnicalDetails>
                  </div>
                </article>
              ))
            ) : (
              <p className="text-sm text-slate-600">{t("medicationsPage.queueEmpty")}</p>
            )}
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_1fr]">
        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <h2 className="text-lg font-bold text-ink">{t("medicationsPage.ingredients")}</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {activeIngredients.map((ingredient) => (
              <span
                className="inline-flex min-h-9 items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-slate-700"
                key={ingredient.id}
              >
                {ingredient.dcb_name}
                <SourceBadge
                  jurisdiction={ingredient.jurisdiction}
                  source={ingredient.source}
                  status={ingredient.validation_status}
                />
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <h2 className="text-lg font-bold text-ink">{t("medicationsPage.conflictPolicy")}</h2>
          <div className="mt-3 grid gap-2 text-sm leading-6 text-slate-600">
            <p>{t("medicationsPage.conflictBr")}</p>
            <p>{t("medicationsPage.conflictIntl")}</p>
            <p>{t("medicationsPage.conflictDipyrone")}</p>
          </div>
        </div>
      </section>

      <MedicationCounselingPanel
        canReview={canReviewCounseling}
        isGenerating={generateCounselingMutation.isPending}
        isReviewing={reviewCounselingMutation.isPending}
        medication={counselingMedication}
        onGenerate={() => generateCounselingMutation.mutate()}
        onReview={(status) => reviewCounselingMutation.mutate(status)}
        summary={counselingSummary ?? null}
        taxonomy={adverseEffectTaxonomy}
      />
      {generateCounselingMutation.isError || reviewCounselingMutation.isError ? (
        <p className="text-sm font-semibold text-danger" role="alert">
          {t("medicationsPage.counselingError")}
        </p>
      ) : null}

      {canManageMedication ? (
        <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
          <h2 className="text-lg font-bold text-ink">
            {selectedMedication ? t("medicationsPage.edit") : t("medicationsPage.new")}
          </h2>
          <div className="mt-5">
            <MedicationForm
              activeIngredients={activeIngredients}
              key={selectedMedication?.id ?? "new"}
              initialMedication={selectedMedication}
              onSubmit={handleSubmit}
              submitLabel={selectedMedication ? t("medicationsPage.save") : t("medicationsPage.create")}
            />
          </div>
          {selectedMedication ? (
            <button
              className="btn-secondary mt-3"
              onClick={() => setSelectedMedication(undefined)}
              type="button"
            >
              {t("medicationsPage.cancelEdit")}
            </button>
          ) : null}
          {createMutation.isError || updateMutation.isError ? (
            <p className="mt-3 text-sm font-semibold text-danger">
              {t("medicationsPage.saveError")}
            </p>
          ) : null}
        </section>
      ) : null}

      <section className="grid gap-3">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <h2 className="text-lg font-bold text-ink">{t("medicationsPage.list")}</h2>
          <div className="grid gap-3 sm:grid-cols-[minmax(220px,1fr)_180px]">
            <label className="grid gap-1.5">
              <span className="label">{t("medicationsPage.filter")}</span>
              <input
                className="field"
                onChange={(event) => setMedicationFilter(event.target.value)}
                placeholder={t("medicationsPage.filterPlaceholder")}
                value={medicationFilter}
              />
            </label>
            <label className="grid gap-1.5">
              <span className="label">{t("medicationsPage.sourceStatus")}</span>
              <select
                className="field"
                onChange={(event) => setSourceFilter(event.target.value)}
                value={sourceFilter}
              >
                <option value="todos">{t("medicationsPage.all")}</option>
                <option value="demo">{t("validationStatus.demo")}</option>
                <option value="pending_review">{t("medicationsPage.pending")}</option>
                <option value="curated">{t("validationStatus.curated")}</option>
                <option value="validated">{t("validationStatus.validated")}</option>
              </select>
            </label>
          </div>
        </div>
        {isLoading ? <LoadingState label={t("medicationsPage.loading")} /> : null}
        {isError ? (
          <StatusPanel actions={<button className="btn-secondary" onClick={() => void refetch()} type="button">{t("common.tryAgain")}</button>} title={t("medicationsPage.loadError")} tone="danger">
            {t("medicationsPage.loadErrorBody")}
          </StatusPanel>
        ) : null}
        {!isLoading && medications.length === 0 ? (
          <EmptyState title={t("medicationsPage.empty")} />
        ) : null}
        {!isLoading && medications.length > 0 && filteredMedications.length === 0 ? (
          <EmptyState title={t("medicationsPage.noMatches")} />
        ) : null}
        {!isLoading && !isError && filteredMedications.length > 0 ? (
          <>
          <div className="grid gap-3 lg:hidden">
            {filteredMedications.map((medication) => (
              <article className="rounded-2xl border border-slate-200 bg-surface p-4 shadow-sm" key={medication.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div><h3 className="font-bold text-ink">{medication.brand_name}</h3><p className="mt-1 text-sm text-slate-600">{medication.active_ingredient}, {medication.therapeutic_class}</p></div>
                  <SourceBadge jurisdiction={medication.source_jurisdiction} source={medication.evidence_source_type} status={medication.validation_status} />
                </div>
                <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                  <div><dt className="label">{t("medicationsPage.maxDose")}</dt><dd className="mt-1 font-bold text-ink">{formatDose(medication.max_daily_dose_mg)}</dd></div>
                  <div><dt className="label">{t("medicationsPage.routes")}</dt><dd className="mt-1 text-slate-700">{joinList(medication.allowed_routes) || "-"}</dd></div>
                  <div className="col-span-2"><dt className="label">{t("medicationsPage.aliases")}</dt><dd className="mt-1 text-slate-700">{joinList(medication.commercial_aliases) || "-"}</dd></div>
                </dl>
                <div className="mt-3 flex flex-wrap gap-2">
                  {medication.dose_by_weight_enabled ? <Badge tone="warning">{t("medicationsPage.weightRule")}</Badge> : null}
                  {medication.validation_status !== "validated" ? <Badge tone="warning">{t("medicationsPage.notValidated")}</Badge> : <Badge tone="success">{t("validationStatus.validated")}</Badge>}
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <button className="btn-secondary" onClick={() => setCounselingMedication(medication)} type="button"><BookOpen aria-hidden="true" className="h-4 w-4" />{t("medicationsPage.guidance")}</button>
                  {canManageMedication ? <button className="btn-secondary" onClick={() => setSelectedMedication(medication)} type="button"><Pencil aria-hidden="true" className="h-4 w-4" />{t("medicationsPage.editShort")}</button> : null}
                </div>
              </article>
            ))}
          </div>
          <div className="hidden overflow-hidden rounded-lg border border-slate-200 bg-surface shadow-sm lg:block">
            <div className="overflow-x-auto" tabIndex={0}>
              <table className="w-full min-w-[1240px] text-left text-sm">
                <thead className="bg-slate-50 text-xs font-bold text-slate-500">
                  <tr>
                    <th className="px-4 py-3">{t("medicationsPage.name")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.activeIngredient")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.aliases")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.source")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.class")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.maxDose")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.cautionsTitle")}</th>
                    <th className="px-4 py-3">{t("medicationsPage.routes")}</th>
                    <th className="px-4 py-3 text-right">{t("medicationsPage.action")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredMedications.map((medication) => (
                    <tr key={medication.id} className="text-slate-700">
                      <td className="px-4 py-3 font-semibold text-ink">{medication.brand_name}</td>
                      <td className="px-4 py-3">{medication.active_ingredient}</td>
                      <td className="px-4 py-3">{joinList(medication.commercial_aliases) || "-"}</td>
                      <td className="px-4 py-3">
                        <SourceBadge
                          jurisdiction={medication.source_jurisdiction}
                          source={medication.evidence_source_type}
                          status={medication.validation_status}
                        />
                      </td>
                      <td className="px-4 py-3">{medication.therapeutic_class}</td>
                      <td className="px-4 py-3">
                        {formatDose(medication.max_daily_dose_mg)}
                        {medication.dose_by_weight_enabled && medication.dose_mg_per_kg ? (
                          <span className="mt-1 block text-xs font-semibold text-cyan-800">
                            {medication.dose_mg_per_kg} mg/kg
                          </span>
                        ) : null}
                      </td>
                      <td className="px-4 py-3">
                        {[
                          medication.renal_caution ? t("medicationsPage.cautions.renal") : "",
                          medication.hepatic_caution ? t("medicationsPage.cautions.hepatic") : "",
                          medication.gastrointestinal_caution ? t("medicationsPage.cautions.gastrointestinal") : "",
                          medication.elderly_caution ? t("medicationsPage.cautions.elderly") : "",
                        ]
                          .filter(Boolean)
                          .join(", ") || "-"}
                      </td>
                      <td className="px-4 py-3">{joinList(medication.allowed_routes)}</td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-2">
                          <button
                            className="btn-secondary"
                            onClick={() => setCounselingMedication(medication)}
                            title={t("medicationsPage.guidanceOf", { name: medication.brand_name })}
                            type="button"
                          >
                            <BookOpen aria-hidden="true" className="h-4 w-4" />
                            {t("medicationsPage.guidance")}
                          </button>
                          {canManageMedication ? (
                          <button
                            className="btn-secondary"
                            onClick={() => setSelectedMedication(medication)}
                            title={t("medicationsPage.editOf", { name: medication.brand_name })}
                            type="button"
                          >
                            <Pencil aria-hidden="true" className="h-4 w-4" />
                            {t("medicationsPage.editShort")}
                          </button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          </>
        ) : null}
      </section>
    </div>
  );
}

function MedicationCounselingPanel({
  medication,
  summary,
  taxonomy,
  canReview,
  isGenerating,
  isReviewing,
  onGenerate,
  onReview,
}: {
  medication: Medication | undefined;
  summary: MedicationCounselingSummary | null;
  taxonomy: AdverseEffectTaxonomyEntry[];
  canReview: boolean;
  isGenerating: boolean;
  isReviewing: boolean;
  onGenerate: () => void;
  onReview: (status: "curated" | "validated") => void;
}) {
  const { t } = useTranslation();
  const [tab, setTab] = useState<"practical" | "taxonomy">("practical");
  const taxonomyGroups = taxonomy.reduce<Record<string, AdverseEffectTaxonomyEntry[]>>(
    (groups, item) => {
      groups[item.category] = [...(groups[item.category] ?? []), item];
      return groups;
    },
    {},
  );

  return (
    <section className="rounded-lg border border-slate-200 bg-surface p-5 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <h2 className="text-lg font-bold text-ink">{t("medicationsPage.practicalSummary")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">
            {medication
              ? `${medication.brand_name} (${medication.active_ingredient})`
              : t("medicationsPage.selectMedication")}
          </p>
        </div>
        <div className="flex rounded-lg border border-slate-200 bg-slate-50 p-1">
          <button
            className={[
              "rounded-md px-3 py-2 text-sm font-semibold",
              tab === "practical" ? "bg-surface text-ocean shadow-sm" : "text-slate-600",
            ].join(" ")}
            onClick={() => setTab("practical")}
            type="button"
          >
            {t("medicationsPage.practicalGuidance")}
          </button>
          <button
            className={[
              "rounded-md px-3 py-2 text-sm font-semibold",
              tab === "taxonomy" ? "bg-surface text-ocean shadow-sm" : "text-slate-600",
            ].join(" ")}
            onClick={() => setTab("taxonomy")}
            type="button"
          >
            {t("medicationsPage.taxonomy")}
          </button>
        </div>
      </div>

      {tab === "practical" ? (
        <div className="mt-5 grid gap-4">
          {medication ? (
            <div className="flex flex-wrap items-center gap-2">
              <button
                className="btn-secondary"
                disabled={!canReview || isGenerating}
                onClick={onGenerate}
                title={t("medicationsPage.generateTitle")}
                type="button"
              >
                <RefreshCw aria-hidden="true" className="h-4 w-4" />
                {isGenerating ? t("common.generating") : t("medicationsPage.generate")}
              </button>
              <button
                className="btn-primary"
                disabled={!canReview || !summary || isReviewing}
                onClick={() => onReview("validated")}
                title={t("medicationsPage.reviewTitle")}
                type="button"
              >
                <CheckCircle aria-hidden="true" className="h-4 w-4" />
                {isReviewing ? t("medicationsPage.reviewing") : t("medicationsPage.approveSummary")}
              </button>
              {summary ? (
                <SourceBadge
                  jurisdiction={summary.jurisdiction}
                  source={summary.generated_by}
                  status={summary.validation_status}
                />
              ) : null}
            </div>
          ) : null}

          {summary ? (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.1fr_0.9fr]">
              <article className="rounded-lg border border-slate-100 bg-slate-50 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-ink">{t("medicationsPage.patientGuidance")}</h3>
                  <span className="rounded-lg bg-surface px-3 py-1 text-xs font-bold text-slate-700">
                    {t("medicationsPage.confidence", { level: translateCode("clinicalLevel", summary.confidence) })}
                  </span>
                </div>
                <p className="mt-3 text-sm leading-6 text-slate-600">
                  {summary.patient_friendly_summary}
                </p>
                <div className="mt-4 grid gap-3">
                  <EffectChips title={t("medicationsPage.mainEffects")} values={summary.main_adverse_effects} />
                  <EffectChips title={t("medicationsPage.activities")} values={summary.activity_warnings} />
                  <EffectChips title={t("medicationsPage.redFlags")} values={summary.red_flags} />
                </div>
              </article>

              <article className="rounded-lg border border-slate-100 bg-slate-50 p-4">
                <h3 className="text-sm font-bold text-ink">{t("medicationsPage.professionalSummary")}</h3>
                <p className="mt-3 text-sm leading-6 text-slate-600">
                  {summary.professional_summary}
                </p>
                <dl className="mt-4 grid gap-2 text-sm text-slate-600">
                  <div>
                    <dt className="label">{t("medicationsPage.source")}</dt>
                    <dd className="mt-1 font-semibold text-ink">
                      {summary.source_name} [{summary.jurisdiction}]
                    </dd>
                  </div>
                  <div>
                    <dt className="label">{t("medicationsPage.status")}</dt>
                    <dd className="mt-1 font-semibold text-ink">
                      {formatValidationStatus(summary.validation_status)}
                      {summary.requires_review ? ` (${t("medicationsPage.reviewPending")})` : ""}
                    </dd>
                  </div>
                </dl>
                <div className="mt-4 grid gap-2">
                  <EffectChips title={t("medicationsPage.sleep")} values={summary.sleep_effects} />
                  <EffectChips title={t("medicationsPage.mood")} values={summary.mood_behavior_effects} />
                  <EffectChips title={t("medicationsPage.sexual")} values={summary.libido_sexual_effects} />
                  <EffectChips title={t("medicationsPage.neurologic")} values={summary.neurologic_effects} />
                  <EffectChips
                    title={t("medicationsPage.temperature")}
                    values={summary.temperature_regulation_effects}
                  />
                </div>
              </article>
            </div>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
              {t("medicationsPage.noSummary")}
            </div>
          )}
        </div>
      ) : (
        <div className="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {Object.entries(taxonomyGroups).map(([category, entries]) => (
            <article className="rounded-lg border border-slate-100 bg-slate-50 p-4" key={category}>
              <h3 className="text-sm font-bold text-ink">{translateCode("adverseEffectCategories", category)}</h3>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {entries.map((entry) => (
                  <span
                    className="rounded-lg bg-surface px-2 py-1 text-xs font-semibold text-slate-700"
                    key={entry.code}
                  >
                    {formatAdverseEffect(entry.code)}
                  </span>
                ))}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

function EffectChips({ title, values }: { title: string; values: string[] }) {
  return (
    <div>
      <p className="text-xs font-bold text-slate-500">{title}</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {values.length ? (
          values.map((value) => (
            <span
              className="rounded-lg border border-slate-200 bg-surface px-2 py-1 text-xs font-semibold text-slate-700"
              key={value}
            >
              {formatAdverseEffect(value)}
            </span>
          ))
        ) : (
          <span className="text-sm text-slate-500">-</span>
        )}
      </div>
    </div>
  );
}
