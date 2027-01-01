import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Filter, Plus, Search, UsersRound } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import Pager from "../components/Pager";
import PatientForm from "../components/PatientForm";
import Badge from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import { leavingIsGuarded } from "../hooks/useUnsavedWork";
import { useSettled } from "../hooks/useSettled";
import { createPatient, fetchPatients, type PatientFilter } from "../services/api";
import { nothingToShow } from "../services/network";
import type { PatientPayload } from "../types/patient";
import { formatPatientList, profileLevel } from "../utils/clinicalAnswers";

const pageSize = 20;

export default function Patients() {
  const { can } = useAuth();
  const { t } = useTranslation();
  const canCreatePatient = can("patient.create");
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<"all" | PatientFilter>("all");
  const [page, setPage] = useState(1);
  const q = useSettled(search.trim());
  const query = useQuery({
    queryKey: ["patients", "list", q, filter, page],
    queryFn: () => fetchPatients({ q: q || undefined, filter: filter === "all" ? undefined : filter, page, page_size: pageSize }),
    placeholderData: keepPreviousData,
    staleTime: 20_000,
  });
  const { isLoading, refetch } = query;
  const error = nothingToShow(query);
  const visiblePatients = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const narrowed = Boolean(q) || filter !== "all";
  const createMutation = useMutation({
    mutationFn: createPatient,
    onSuccess: async () => {
      setCreateOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["patients"] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  async function handleCreate(payload: PatientPayload) {
    await createMutation.mutateAsync(payload);
  }

  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader
        title={t("patients.title")}
        description={t("patients.description")}
        actions={canCreatePatient ? <button className="btn-primary" onClick={() => setCreateOpen(true)} type="button"><Plus aria-hidden="true" className="h-4 w-4" />{t("patients.new")}</button> : undefined}
      />

      <section aria-label={t("patients.filters")} className="surface-card p-4 sm:p-5">
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-[minmax(16rem,1fr)_auto_auto] lg:items-end">
          <label className="grid gap-1.5">
            <span className="label">{t("patients.search")}</span>
            <span className="relative">
              <Search aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input className="field pl-10" onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder={t("patients.searchPlaceholder")} type="search" value={search} />
            </span>
          </label>
          <label className="grid gap-1.5">
            <span className="label">{t("patients.clinicalFilter")}</span>
            <span className="relative">
              <Filter aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <select className="field min-w-56 pl-10" onChange={(event) => { setFilter(event.target.value as typeof filter); setPage(1); }} value={filter}>
                <option value="all">{t("patients.allScope")}</option>
                <option value="incomplete">{t("patients.incomplete")}</option>
                <option value="allergies">{t("patients.withAllergies")}</option>
              </select>
            </span>
          </label>
          <div className="flex min-h-11 items-center justify-end text-sm font-bold text-slate-600" aria-live="polite">
            {query.data ? t("patients.count", { count: total }) : null}
          </div>
        </div>
      </section>

      {isLoading ? <LoadingState label={t("patients.loading")} /> : null}
      {error ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void refetch()} type="button">{t("common.tryAgain")}</button>} title={t("patients.errorTitle")} tone="danger">{t("patients.errorBody")}</StatusPanel> : null}
      {!isLoading && !error && visiblePatients.length === 0 ? <EmptyState title={narrowed ? t("patients.noMatches") : t("patients.empty")} description={narrowed ? t("patients.changeFilters") : t("patients.requestAccess")} /> : null}

      {!isLoading && !error && visiblePatients.length > 0 ? (
        <section aria-label={t("patients.listLabel")}>
          <div className="hidden table-shell md:block">
            <div className="max-h-[42rem] overflow-auto" tabIndex={0}>
              <table className="data-table min-w-[860px]">
                <thead><tr><th>{t("patients.patient")}</th><th>{t("patients.context")}</th><th>{t("patients.allergies")}</th><th>{t("patients.continuousUse")}</th><th><span className="sr-only">{t("patients.action")}</span></th></tr></thead>
                <tbody>
                  {visiblePatients.map((patient) => (
                    <tr key={patient.id}>
                      <td>
                        <p className="font-bold text-ink">{patient.name}</p>
                        <p className="mt-1 text-xs text-slate-500">{patient.age !== null ? t("patients.years", { age: patient.age }) : t("patients.ageByBirth")}, {t("patients.authorizedLink")}</p>
                      </td>
                      <td><Completeness score={patient.clinical_profile_completeness_score} /></td>
                      <td className="max-w-64"><span className="block whitespace-normal leading-5 text-slate-700">{formatPatientList(patient, "allergies", t("clinicalStates.none_allergies"))}</span></td>
                      <td className="max-w-64"><span className="block whitespace-normal leading-5 text-slate-700">{formatPatientList(patient, "current_medications", t("clinicalStates.none_current_medications"))}</span></td>
                      <td className="text-right"><Link aria-label={t("patients.openWorkspace", { name: patient.name })} className="btn-secondary" to={`/patients/${patient.id}`}>{t("patients.open")} <ArrowRight aria-hidden="true" className="h-4 w-4" /></Link></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="grid gap-3 md:hidden">
            {visiblePatients.map((patient) => (
              <article className="surface-card p-4" key={patient.id}>
                <div className="flex items-start gap-3">
                  <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-cyan-50 text-ocean"><UsersRound aria-hidden="true" className="h-5 w-5" /></span>
                  <div className="min-w-0 flex-1">
                    <h2 className="font-bold text-ink">{patient.name}</h2>
                    <p className="mt-0.5 text-xs text-slate-500">{patient.age !== null ? t("patients.years", { age: patient.age }) : t("patients.ageByBirth")}</p>
                  </div>
                  <Badge tone="info">{t("patients.authorized")}</Badge>
                </div>
                <div className="mt-4"><Completeness score={patient.clinical_profile_completeness_score} /></div>
                <dl className="mt-4 grid gap-3 text-sm">
                  <div><dt className="text-xs font-bold text-slate-500">{t("patients.allergies")}</dt><dd className="mt-1 leading-5 text-slate-700">{formatPatientList(patient, "allergies", t("clinicalStates.none_allergies"))}</dd></div>
                  <div><dt className="text-xs font-bold text-slate-500">{t("patients.continuousUse")}</dt><dd className="mt-1 leading-5 text-slate-700">{formatPatientList(patient, "current_medications", t("clinicalStates.none_current_medications"))}</dd></div>
                </dl>
                <Link className="btn-secondary mt-4 w-full" to={`/patients/${patient.id}`}>{t("patients.open")} <ArrowRight aria-hidden="true" className="h-4 w-4" /></Link>
              </article>
            ))}
          </div>

          <Pager label={t("patients.pagination")} onPage={setPage} page={page} pageSize={pageSize} total={total} />
        </section>
      ) : null}

      <Modal description={t("patients.demoModal")} onClose={() => { if (!leavingIsGuarded("")) setCreateOpen(false); }} open={createOpen} title={t("patients.new")}>
        {createOpen ? <PatientForm onSubmit={handleCreate} submitLabel={t("patients.create")} /> : null}
        {createMutation.isError ? <p className="field-error mt-3" role="alert">{t("patients.createError")}</p> : null}
      </Modal>
    </div>
  );
}

function Completeness({ score }: { score: number }) {
  const { t } = useTranslation();
  const { level, tone } = profileLevel(score);
  return (
    <div className="min-w-40">
      <div className="flex items-center justify-between gap-2"><Badge tone={tone}>{t(`clinicalProfile.levels.${level}`)}</Badge><span className="text-xs font-bold text-slate-600">{score}%</span></div>
      <div aria-label={t("patients.completeness", { score })} aria-valuemax={100} aria-valuemin={0} aria-valuenow={score} className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200" role="progressbar"><span className={`block h-full rounded-full ${{ success: "bg-emerald-600", warning: "bg-amber-600", danger: "bg-red-600" }[tone]}`} style={{ width: `${Math.min(100, Math.max(0, score))}%` }} /></div>
    </div>
  );
}
