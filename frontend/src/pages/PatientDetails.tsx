import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ShieldCheck, UsersRound } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import ClinicalContextGraphCard from "../components/ClinicalContextGraphCard";
import ClinicalProfileCard from "../components/ClinicalProfileCard";
import FollowUpNotice from "../components/FollowUpNotice";
import FunctionalProfileCard from "../components/FunctionalProfileCard";
import IdentifierDialog from "../components/IdentifierDialog";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import PatientDocuments from "../components/PatientDocuments";
import Releases from "../components/portal/Releases";
import PatientTimeline from "../components/PatientTimeline";
import PatientForm from "../components/PatientForm";
import QuickTriageForm from "../components/QuickTriageForm";
import Badge from "../components/ui/Badge";
import Modal from "../components/ui/Modal";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import {
  createPatientAccessGrant,
  fetchPatient,
  fetchPatientAccessGrants,
  fetchPatientCareTeam,
  fetchPatientClinicalContext,
  fetchPatientFunctionalProfile,
  fetchPatientKnowledgeBundle,
  fetchPatientPsychologicalContext,
  revokePatientAccessGrant,
  quickTriagePatient,
  updatePatientPsychologicalContext,
  updatePatientFunctionalProfile,
  updatePatient,
} from "../services/api";
import { isConflict } from "../services/clinic";
import { refused } from "../services/network";
import type { CareTeamMembership, PatientAccessGrant } from "../types/access";
import type {
  PatientFunctionalProfilePayload,
  PatientPayload,
  PatientPsychologicalContext,
  PatientPsychologicalContextPayload,
  QuickTriagePayload,
} from "../types/patient";
import type { Capability } from "../types/user";
import { formatPatientList } from "../utils/clinicalAnswers";
import { formatCapability, formatDateTime, translateCode } from "../utils/formatters";

export default function PatientDetails() {
  const { can } = useAuth();
  const { t } = useTranslation();
  const canManagePatient = can("patient.write");
  const canReadPsychology = can("patient.sensitive_psychology.read");
  const canWritePsychology = can("psychology.context.write");
  const canManageAccess = can("access.manage");
  const queryClient = useQueryClient();
  const params = useParams();
  const patientId = Number(params.patientId);
  const [addingIdentifier, setAddingIdentifier] = useState(false);
  const [timesReloaded, setTimesReloaded] = useState(0);
  const { data: patient, error: patientError, isLoading, refetch: reloadPatient } = useQuery({
    queryKey: ["patients", patientId],
    queryFn: () => fetchPatient(patientId),
    enabled: Number.isFinite(patientId),
  });
  const { data: clinicalContext } = useQuery({
    queryKey: ["patients", patientId, "clinical-context"],
    queryFn: () => fetchPatientClinicalContext(patientId),
    enabled: Number.isFinite(patientId),
  });
  const { data: functionalProfile } = useQuery({
    queryKey: ["patients", patientId, "functional-profile"],
    queryFn: () => fetchPatientFunctionalProfile(patientId),
    enabled: Number.isFinite(patientId),
  });
  const { data: knowledgeBundle } = useQuery({
    queryKey: ["patients", patientId, "knowledge-bundle"],
    queryFn: () => fetchPatientKnowledgeBundle(patientId),
    enabled: Number.isFinite(patientId),
  });
  const psychologyQuery = useQuery({
    queryKey: ["patients", patientId, "psychological-context"],
    queryFn: () => fetchPatientPsychologicalContext(patientId),
    enabled: Number.isFinite(patientId) && canReadPsychology,
    retry: false,
  });
  const { data: accessGrants = [] } = useQuery({
    queryKey: ["patients", patientId, "access-grants"],
    queryFn: () => fetchPatientAccessGrants(patientId),
    enabled: Number.isFinite(patientId) && canManageAccess,
  });
  const { data: careTeam = [] } = useQuery({
    queryKey: ["patients", patientId, "care-team"],
    queryFn: () => fetchPatientCareTeam(patientId),
    enabled: Number.isFinite(patientId) && canManageAccess,
  });
  const updateMutation = useMutation({
    mutationFn: (payload: PatientPayload & { expected_revision?: string }) => updatePatient(patientId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["patients"] });
      await queryClient.invalidateQueries({ queryKey: ["patients", patientId] });
    },
  });
  const quickTriageMutation = useMutation({
    mutationFn: (payload: QuickTriagePayload) => quickTriagePatient(patientId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["patients"] });
      await queryClient.invalidateQueries({ queryKey: ["patients", patientId] });
      await queryClient.invalidateQueries({ queryKey: ["patients", patientId, "clinical-context"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const functionalProfileMutation = useMutation({
    mutationFn: (payload: PatientFunctionalProfilePayload) =>
      updatePatientFunctionalProfile(patientId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["patients", patientId, "functional-profile"] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const psychologyMutation = useMutation({
    mutationFn: (payload: PatientPsychologicalContextPayload) =>
      updatePatientPsychologicalContext(patientId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["patients", patientId, "psychological-context"],
      });
      await queryClient.invalidateQueries({ queryKey: ["patients", patientId] });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const grantMutation = useMutation({
    mutationFn: (payload: {
      user_id: number;
      capability: string;
      purpose: string;
      reason: string;
    }) => createPatientAccessGrant(patientId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["patients", patientId, "access-grants"],
      });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });
  const revokeGrantMutation = useMutation({
    mutationFn: ({ grantId, reason }: { grantId: number; reason: string }) =>
      revokePatientAccessGrant(grantId, reason),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["patients", patientId, "access-grants"],
      });
      await queryClient.invalidateQueries({ queryKey: ["audit"] });
    },
  });

  if (isLoading) {
    return <LoadingState label={t("patients.loading")} />;
  }

  if (!patient) {
    return (
      <div className="grid gap-4">
        <Link className="btn-secondary w-fit" to="/patients">
          <ArrowLeft aria-hidden="true" className="h-4 w-4" />
          {t("patients.back")}
        </Link>
        {patientError && !refused(patientError) ? (
          <StatusPanel actions={<button className="btn-secondary" onClick={() => void reloadPatient()} type="button">{t("common.tryAgain")}</button>} title={t("patientDetails.loadError")} tone="danger">{t("patientDetails.loadErrorBody")}</StatusPanel>
        ) : (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm font-semibold text-red-700">{t("patients.notFound")}</div>
        )}
      </div>
    );
  }

  return (
    <div className="grid gap-6">
      <PageHeader
        actions={
          <div className="flex flex-wrap gap-2">
            <Link className="btn-secondary w-fit" to="/patients">
              <ArrowLeft aria-hidden="true" className="h-4 w-4" />
              {t("patients.backList")}
            </Link>
            {can("record.read") ? <Link className="btn-primary w-fit" to={`/patients/${patientId}/records`}>{t("patientDetails.records")}</Link> : null}
          </div>
        }
        description={t("patients.workspaceDescription")}
        title={patient.name}
      />
      <FollowUpNotice patientId={patientId} />

      <nav aria-label={t("patients.sections")} className="overflow-x-auto rounded-2xl border border-slate-200 bg-surface p-2 shadow-sm">
        <div className="flex min-w-max gap-1">
          {([
            ["profile", t("patients.profile"), true],
            ["activity", t("careTimeline.title"), true],
            ["documents", t("patients.documents"), true],
            ["functional", t("patients.functional"), true],
            ["psychology", t("patients.psychology"), canReadPsychology],
            ["access", t("patients.access"), canManageAccess],
          ] as const).map(([section, label, shown]) => shown ? (
            // Botão, e não âncora: na demonstração o endereço depois do # é a própria tela.
            <button className="rounded-xl px-3 py-2 text-sm font-bold text-slate-600 hover:bg-slate-100 hover:text-ink" key={section} onClick={() => document.getElementById(section)?.scrollIntoView()} type="button">
              {label}
            </button>
          ) : null)}
        </div>
      </nav>

      <ClinicalProfileCard onAddIdentifier={canManagePatient ? () => setAddingIdentifier(true) : undefined} patient={patient} />
      {addingIdentifier ? <IdentifierDialog onClose={() => setAddingIdentifier(false)} patientId={patientId} /> : null}

      <section className="scroll-mt-28 rounded-2xl border border-slate-200 bg-surface p-5 shadow-sm" id="profile">
        {canManagePatient ? (
          <details>
            <summary className="flex min-h-11 cursor-pointer items-center text-lg font-bold text-ocean">{t("patients.edit")}</summary>
            <div className="mt-4" />
            <PatientForm
              key={`${patient.id}-${timesReloaded}`}
              initialPatient={patient}
              onSubmit={async (payload) => {
                await updateMutation.mutateAsync(payload);
              }}
              submitLabel={t("patientDetails.savePatient")}
            />
            {updateMutation.isError && isConflict(updateMutation.error) ? (
              <StatusPanel
                actions={<button className="btn-secondary" onClick={async () => { await reloadPatient(); updateMutation.reset(); setTimesReloaded((times) => times + 1); }} type="button">{t("patientDetails.bringCurrent")}</button>}
                title={t("patientDetails.changedByOther")}
                tone="warning"
              >
                {t("patientDetails.changedByOtherBody")}
              </StatusPanel>
            ) : updateMutation.isError ? (
              <p className="mt-3 text-sm font-semibold text-danger" role="alert">{t("patientDetails.saveError")}</p>
            ) : null}
            {updateMutation.isSuccess ? (
              <p className="mt-3 text-sm font-semibold text-mint">{t("patientDetails.saved")}</p>
            ) : null}
          </details>
        ) : (
          <dl className="grid gap-4 text-sm md:grid-cols-2">
            <div>
              <dt className="label">{t("patientForm.age")}</dt>
              <dd className="mt-1 font-semibold text-ink">{patient.age ?? "-"}</dd>
            </div>
            <div>
              <dt className="label">{t("protocolsPage.weight")}</dt>
              <dd className="mt-1 font-semibold text-ink">{patient.weight_kg === null ? t("patientDetails.noWeight") : `${patient.weight_kg} kg`}</dd>
            </div>
            <div>
              <dt className="label">{t("patientForm.allergies")}</dt>
              <dd className="mt-1 font-semibold text-ink">
                {formatPatientList(patient, "allergies", t("clinicalStates.none_allergies"))}
              </dd>
            </div>
            <div>
              <dt className="label">{t("patientForm.comorbidities")}</dt>
              <dd className="mt-1 font-semibold text-ink">
                {patient.comorbidities.join(", ") || "-"}
              </dd>
            </div>
            <div className="md:col-span-2">
              <dt className="label">{t("patientForm.currentMedications")}</dt>
              <dd className="mt-1 font-semibold text-ink">
                {formatPatientList(patient, "current_medications", t("clinicalStates.none_current_medications"))}
              </dd>
            </div>
          </dl>
        )}
      </section>

      <PatientTimeline patientId={patientId} />

      <Releases patientId={patientId} />

      <div className="scroll-mt-28 grid items-start gap-4 xl:grid-cols-[minmax(0,1.6fr)_minmax(18rem,.8fr)]" id="documents">
        <PatientDocuments canManage={canManagePatient} patientId={patientId} />
        <aside className="grid gap-4">
          <section className="surface-card p-5">
            <h2 className="text-lg font-bold text-ink">{t("documents.history")}</h2>
            <dl className="mt-3 divide-y divide-slate-200 text-sm">
              {([
                ["reviewedDocuments", knowledgeBundle?.reviewed_documents.length ?? 0],
                ["reviewedExtractions", knowledgeBundle?.reviewed_extractions.length ?? 0],
                ["medicationHistory", knowledgeBundle?.medication_history.length ?? 0],
              ] as const).map(([key, value]) => (
                <div className="flex items-baseline justify-between gap-4 py-2.5" key={key}>
                  <dt className="text-slate-600">{t(`documents.${key}`)}</dt>
                  <dd className="tabular-number font-bold text-ink">{value}</dd>
                </div>
              ))}
              <div className="py-2.5">
                <dt className="text-slate-600">{t("documents.missing")}</dt>
                <dd className="mt-1 font-semibold text-ink">{knowledgeBundle?.missing_data.join(", ") || t("documents.review.none")}</dd>
              </div>
            </dl>
          </section>
        </aside>
      </div>

      <div className="scroll-mt-28" id="functional">
        {functionalProfile ? (
          <FunctionalProfileCard
            canManage={canManagePatient}
            isSaving={functionalProfileMutation.isPending}
            onSubmit={async (payload) => {
              await functionalProfileMutation.mutateAsync(payload);
            }}
            profile={functionalProfile}
          />
        ) : null}
      </div>

      <PsychologySection
        canRead={canReadPsychology}
        canWrite={canWritePsychology}
        context={psychologyQuery.data}
        isError={psychologyQuery.isError}
        isLoading={psychologyQuery.isLoading}
        isSaving={psychologyMutation.isPending}
        onSave={async (payload) => psychologyMutation.mutateAsync(payload)}
        saveError={psychologyMutation.isError}
        saveSuccess={psychologyMutation.isSuccess}
      />

      <AccessSection
        canManage={canManageAccess}
        careTeam={careTeam}
        grants={accessGrants}
        isCreating={grantMutation.isPending}
        isRevoking={revokeGrantMutation.isPending}
        mutationError={grantMutation.isError || revokeGrantMutation.isError}
        onCreate={async (payload) => grantMutation.mutateAsync(payload)}
        onRevoke={async (grantId, reason) =>
          revokeGrantMutation.mutateAsync({ grantId, reason })
        }
      />

      {canManagePatient ? (
        <section className="surface-card p-5">
          <h2 className="text-lg font-bold text-ink">{t("patientDetails.quickTriage")}</h2>
          <div className="mt-5">
            <QuickTriageForm
              onSubmit={async (payload) => {
                await quickTriageMutation.mutateAsync(payload);
              }}
            />
          </div>
          {quickTriageMutation.isSuccess ? (
            <p className="mt-3 text-sm font-semibold text-mint">{t("patientDetails.triageUpdated")}</p>
          ) : null}
        </section>
      ) : null}

      {clinicalContext ? <ClinicalContextGraphCard graph={clinicalContext} /> : null}
    </div>
  );
}

function PsychologySection({
  canRead,
  canWrite,
  context,
  isError,
  isLoading,
  isSaving,
  onSave,
  saveError,
  saveSuccess,
}: {
  canRead: boolean;
  canWrite: boolean;
  context?: PatientPsychologicalContext;
  isError: boolean;
  isLoading: boolean;
  isSaving: boolean;
  onSave: (payload: PatientPsychologicalContextPayload) => Promise<unknown>;
  saveError: boolean;
  saveSuccess: boolean;
}) {
  const { t } = useTranslation();
  if (!canRead) {
    return (
      <div className="scroll-mt-28" id="psychology">
        <StatusPanel title={t("patientDetails.psychologyProtected")} tone="info">
          {t("patientDetails.psychologyDenied")}
        </StatusPanel>
      </div>
    );
  }

  return (
    <section className="scroll-mt-28 rounded-2xl border border-violet-200 bg-surface p-5 shadow-sm" id="psychology">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck aria-hidden="true" className="h-5 w-5 text-violet-700" />
            <h2 className="text-lg font-bold text-ink">{t("patientDetails.psychologyTitle")}</h2>
          </div>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
            {t("patientDetails.psychologyBody")}
          </p>
        </div>
        <Badge tone="ai">{t("patientDetails.sensitive")}</Badge>
      </div>

      {isLoading ? <div className="skeleton mt-5 h-28 rounded-xl" aria-label={t("patientDetails.psychologyLoading")} /> : null}
      {!isLoading && isError && !canWrite ? (
        <p className="mt-5 text-sm text-slate-600">{t("patientDetails.psychologyEmpty")}</p>
      ) : null}
      {!isLoading && (context || canWrite) ? (
        <form
          className="mt-5 grid gap-4"
          key={context?.updated_at ?? "new-context"}
          onSubmit={async (event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            await onSave({
              purpose: "treatment",
              medication_safety_factors: String(data.get("medication_safety_factors") ?? "")
                .split(",")
                .map((item) => item.trim())
                .filter(Boolean),
              confidential_notes: String(data.get("confidential_notes") ?? "").trim() || null,
              consent_status: String(data.get("consent_status")) as PatientPsychologicalContextPayload["consent_status"],
              policy_reference: String(data.get("policy_reference") ?? "").trim() || null,
            });
          }}
        >
          <label className="grid gap-1.5">
            <span className="label">{t("patientDetails.safetyFactors")}</span>
            <input className="field" defaultValue={context?.medication_safety_factors.join(", ") ?? ""} disabled={!canWrite} name="medication_safety_factors" placeholder={t("patientDetails.safetyFactorsPlaceholder")} />
            <span className="text-xs text-slate-500">{t("patientDetails.safetyFactorsHint")}</span>
          </label>
          <label className="grid gap-1.5">
            <span className="label">{t("patientDetails.confidentialNotes")}</span>
            <textarea className="field min-h-28" defaultValue={context?.confidential_notes ?? ""} disabled={!canWrite} name="confidential_notes" />
          </label>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <label className="grid gap-1.5">
              <span className="label">{t("patientDetails.consentBasis")}</span>
              <select className="field" defaultValue={context?.consent_status ?? "policy_required"} disabled={!canWrite} name="consent_status">
                <option value="recorded">{t("patientDetails.consentRecorded")}</option>
                <option value="waived_by_policy">{t("patientDetails.consentWaived")}</option>
                <option value="policy_required">{t("patientDetails.consentRequired")}</option>
              </select>
            </label>
            <label className="grid gap-1.5">
              <span className="label">{t("patientDetails.policyReference")}</span>
              <input className="field" defaultValue={context?.policy_reference ?? ""} disabled={!canWrite} name="policy_reference" />
            </label>
          </div>
          {canWrite ? (
            <button className="btn-primary w-fit" disabled={isSaving} type="submit">
              {isSaving ? t("common.saving") : t("patientDetails.savePsychology")}
            </button>
          ) : null}
          {saveError ? <p className="text-sm font-semibold text-danger" role="alert">{t("patientDetails.psychologySaveError")}</p> : null}
          {saveSuccess ? <p className="text-sm font-semibold text-mint" role="status">{t("patientDetails.psychologySaved")}</p> : null}
        </form>
      ) : null}
    </section>
  );
}

const hasEnded = (member: CareTeamMembership) =>
  Boolean(member.revoked_at || (member.expires_at && new Date(member.expires_at) <= new Date()));

const GRANTABLE_CAPABILITIES: Capability[] = [
  "patient.read",
  "patient.write",
  "patient.sensitive_psychology.read",
  "psychology.context.write",
  "prescription.check",
];

function AccessSection({
  canManage,
  careTeam,
  grants,
  isCreating,
  isRevoking,
  mutationError,
  onCreate,
  onRevoke,
}: {
  canManage: boolean;
  careTeam: CareTeamMembership[];
  grants: PatientAccessGrant[];
  isCreating: boolean;
  isRevoking: boolean;
  mutationError: boolean;
  onCreate: (payload: { user_id: number; capability: string; purpose: string; reason: string }) => Promise<unknown>;
  onRevoke: (grantId: number, reason: string) => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [revoking, setRevoking] = useState<PatientAccessGrant | null>(null);

  if (!canManage) {
    return (
      <div className="scroll-mt-28" id="access">
        <StatusPanel title={t("patientDetails.accessApplied")} tone="success">
          {t("patientDetails.accessAppliedBody")}
        </StatusPanel>
      </div>
    );
  }

  return (
    <section className="scroll-mt-28 rounded-2xl border border-slate-200 bg-surface p-5 shadow-sm" id="access">
      <div className="flex items-start gap-3">
        <UsersRound aria-hidden="true" className="mt-0.5 h-5 w-5 text-ocean" />
        <div>
          <h2 className="text-lg font-bold text-ink">{t("patientDetails.accessTitle")}</h2>
          <p className="mt-1 text-sm leading-6 text-slate-600">{t("patientDetails.accessBody")}</p>
        </div>
      </div>

      <form
        className="mt-5 grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 md:grid-cols-2 xl:grid-cols-4"
        onSubmit={async (event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const data = new FormData(form);
          await onCreate({
            user_id: Number(data.get("user_id")),
            capability: String(data.get("capability")),
            purpose: "treatment",
            reason: String(data.get("reason")),
          });
          form.reset();
        }}
      >
        <label className="grid gap-1.5">
          <span className="label">{t("patientDetails.professionalId")}</span>
          <input className="field" min="1" name="user_id" required type="number" />
        </label>
        <label className="grid gap-1.5">
          <span className="label">{t("patientDetails.capability")}</span>
          <select className="field" name="capability">
            {GRANTABLE_CAPABILITIES.map((capability) => <option key={capability} value={capability}>{formatCapability(capability)}</option>)}
          </select>
        </label>
        <label className="grid gap-1.5 md:col-span-2">
          <span className="label">{t("patientDetails.linkReason")}</span>
          <input className="field" minLength={8} name="reason" placeholder={t("patientDetails.linkReasonPlaceholder")} required />
        </label>
        <button className="btn-primary w-fit" disabled={isCreating} type="submit">{isCreating ? t("patientDetails.granting") : t("patientDetails.grantAccess")}</button>
      </form>
      {mutationError ? <p className="mt-3 text-sm font-semibold text-danger" role="alert">{t("patientDetails.accessError")}</p> : null}

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
        <div>
          <h3 className="text-sm font-bold text-ink">{t("patientDetails.grants", { total: grants.length })}</h3>
          <div className="mt-3 grid gap-2">
            {grants.length ? grants.map((grant) => (
              <article className="rounded-xl border border-slate-200 p-3" key={grant.id}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div><p className="font-bold text-ink">{t("patientDetails.professional", { id: grant.user_id })}</p><p className="mt-1 text-sm text-slate-600">{formatCapability(grant.capability)} ({translateCode("patientDetails.purposes", grant.purpose)})</p></div>
                  <Badge tone={grant.revoked_at ? "neutral" : "success"}>{grant.revoked_at ? t("patientDetails.revoked") : t("status.active")}</Badge>
                </div>
                {grant.reason ? <p className="mt-2 text-sm text-slate-600">{grant.reason}</p> : null}
                {!grant.revoked_at ? <button className="btn-secondary mt-3" onClick={() => setRevoking(grant)} type="button">{t("patientDetails.revokeGrant")}</button> : null}
              </article>
            )) : <p className="text-sm text-slate-600">{t("patientDetails.noGrants")}</p>}
          </div>
        </div>
        <div>
          <h3 className="text-sm font-bold text-ink">{t("patientDetails.careTeam", { total: careTeam.length })}</h3>
          <div className="mt-3 grid gap-2">
            {careTeam.length ? careTeam.map((member) => (
              <article className="rounded-xl border border-slate-200 p-3" key={member.id}>
                <div className="flex flex-wrap items-start justify-between gap-2"><p className="font-bold text-ink">{t("patientDetails.professional", { id: member.user_id })}</p><Badge tone={hasEnded(member) ? "neutral" : "info"}>{hasEnded(member) ? t("patientDetails.ended") : translateCode("patientDetails.careRoles", member.care_role, member.care_role)}</Badge></div>
                <p className="mt-1 text-sm text-slate-600">{translateCode("patientDetails.careRoles", member.team_code, member.team_code)}: {member.capabilities.map(formatCapability).join(", ")}</p>
                {member.expires_at && !hasEnded(member) ? <p className="mt-1 text-sm text-slate-600">{t("patientDetails.teamUntil", { date: formatDateTime(member.expires_at) })}</p> : null}
              </article>
            )) : <p className="text-sm text-slate-600">{t("patientDetails.noTeam")}</p>}
          </div>
        </div>
      </div>

      <Modal onClose={() => setRevoking(null)} open={Boolean(revoking)} title={t("patientDetails.revokeTitle")}>
        <form
          className="grid gap-4"
          onSubmit={async (event) => {
            event.preventDefault();
            if (!revoking) return;
            const reason = String(new FormData(event.currentTarget).get("reason"));
            await onRevoke(revoking.id, reason);
            setRevoking(null);
          }}
        >
          <p className="text-sm leading-6 text-slate-600">{t("patientDetails.revokeBody")}</p>
          <label className="grid gap-1.5"><span className="label">{t("patientDetails.revokeReason")}</span><textarea className="field min-h-24" minLength={8} name="reason" required /></label>
          <div className="flex flex-wrap justify-end gap-2"><button className="btn-secondary" onClick={() => setRevoking(null)} type="button">{t("common.cancel")}</button><button className="btn-danger" disabled={isRevoking} type="submit">{isRevoking ? t("patientDetails.revoking") : t("patientDetails.confirmRevoke")}</button></div>
        </form>
      </Modal>
    </section>
  );
}
