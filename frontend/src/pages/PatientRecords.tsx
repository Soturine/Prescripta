import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";

import EmptyState from "../components/EmptyState";
import FormField from "../components/FormField";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import RecordList from "../components/records/RecordList";
import StatusPanel from "../components/ui/StatusPanel";
import { useAuth } from "../context/AuthContext";
import { fetchPatient } from "../services/api";
import { refused } from "../services/network";
import { createRecord, fetchPatientRecords, fetchTemplates, recordErrorMessage } from "../services/records";

export default function PatientRecords() {
  const { t } = useTranslation();
  const { can } = useAuth();
  const navigate = useNavigate();
  const client = useQueryClient();
  const patientId = Number(useParams().patientId);
  const [search] = useSearchParams();
  const encounterId = Number(search.get("encounter")) || null;
  const writes = can("record.write");
  const records = useQuery({ queryKey: ["records", "patient", patientId], queryFn: () => fetchPatientRecords(patientId), retry: false });
  const patient = useQuery({ queryKey: ["patients", patientId], queryFn: () => fetchPatient(patientId), retry: false });
  const templates = useQuery({ queryKey: ["record-templates"], queryFn: fetchTemplates, enabled: writes });
  const usable = (templates.data ?? []).filter((item) => item.active && item.published);
  const [templateId, setTemplateId] = useState<number | null>(null);
  const chosen = templateId ?? usable[0]?.id ?? null;
  const start = useMutation({
    mutationFn: () => createRecord(patientId, chosen!, encounterId),
    onSuccess: async (record) => {
      await client.invalidateQueries({ queryKey: ["records"] });
      navigate(`/records/${record.id}`);
    },
  });

  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader description={t("records.patientDescription")} title={patient.data ? t("records.titleOf", { name: patient.data.name }) : t("records.patientTitle")} />

      {writes ? (
        <section aria-labelledby="new-record" className="surface-card grid gap-4 p-4 sm:p-5">
          <h2 className="text-lg font-bold" id="new-record">{t("records.new")}</h2>
          {templates.isPending ? <LoadingState label={t("common.loading")} /> : null}
          {templates.data && !usable.length ? <p className="text-sm text-slate-600">{t("records.noTemplate")}</p> : null}
          {usable.length ? (
            <form className="flex flex-wrap items-end gap-3" onSubmit={(event: FormEvent) => { event.preventDefault(); start.mutate(); }}>
              <FormField label={t("records.template")}>
                <select className="field min-w-64" onChange={(event) => setTemplateId(Number(event.target.value))} value={chosen ?? ""}>
                  {usable.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
                </select>
              </FormField>
              <button className="btn-primary" disabled={start.isPending} type="submit">{t("records.start")}</button>
            </form>
          ) : null}
          {start.isError ? <p className="field-error" role="alert">{recordErrorMessage(start.error)}</p> : null}
        </section>
      ) : null}

      <section aria-labelledby="patient-records" className="grid gap-3">
        <h2 className="text-lg font-bold" id="patient-records">{t("records.history")}</h2>
        {records.isPending ? <LoadingState label={t("common.loading")} /> : null}
        {records.isError && !refused(records.error) ? <StatusPanel title={t("records.loadError")} tone="danger">{recordErrorMessage(records.error)}</StatusPanel> : null}
        {refused(records.error) ? <StatusPanel title={t("records.noAccess")} tone="warning">{t("records.noAccessHint")}</StatusPanel> : null}
        {records.data?.length === 0 ? <EmptyState title={t("records.empty")} /> : null}
        {records.data?.length ? <RecordList label={t("records.history")} records={records.data} /> : null}
      </section>
    </div>
  );
}
