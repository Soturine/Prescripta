import axios from "axios";

import i18n from "../i18n";
import type {
  Absences,
  AddendumPayload,
  Answers,
  ClinicalRecord,
  Custody,
  OwnRecord,
  RecordForm,
  RecordSummary,
  RecordTemplate,
  TemplatePayload,
  TemplateStarter,
} from "../types/record";
import { api, saveResponse } from "./api";

export const fetchTemplates = async () => (await api.get<RecordTemplate[]>("/record-templates")).data;
export const fetchStarters = async () => (await api.get<TemplateStarter[]>("/record-templates/starters")).data;
export const createTemplate = async (payload: TemplatePayload) =>
  (await api.post<RecordTemplate>("/record-templates", payload)).data;
export const createFromStarter = async (starter: string) =>
  (await api.post<RecordTemplate>("/record-templates/from-starter", { starter })).data;
export const saveTemplateDraft = async (id: number, form: RecordForm, based_on: string) =>
  (await api.put<RecordTemplate>(`/record-templates/${id}/draft`, { form, based_on })).data;
export const changeTemplate = async (id: number, action: "publish" | "archive" | "restore") =>
  (await api.post<RecordTemplate>(`/record-templates/${id}/${action}`)).data;
export const changeRetention = async (id: number, retention_years: number | null, retention_basis: string | null) =>
  (await api.put<RecordTemplate>(`/record-templates/${id}/retention`, { retention_years, retention_basis })).data;

type PackAbout = { id: string; version: string; name: string; publisher: string; license: string; locale: string; description?: string | null };
/** Modelos em um arquivo, sem código: docs/interoperability/extending.md. */
export type TemplatePack = PackAbout & { format: "prescripta.pack/1"; templates: { title: string }[] };
export const addPack = async (pack: TemplatePack) => (await api.post<RecordTemplate[]>("/record-templates/packs", pack)).data;
export const exportPack = async (request: PackAbout & { template_ids: number[] }) =>
  saveResponse(await api.post<Blob>("/record-templates/packs/export", request, { responseType: "blob" }), `${request.id}-${request.version}.json`);

export const OWN_RECORDS_PAGE = 100;
export const fetchOwnRecords = async (status: "draft" | "signed", offset = 0) =>
  (await api.get<OwnRecord[]>("/records", { params: { status, offset } })).data;
export const fetchPatientRecords = async (patientId: number) =>
  (await api.get<RecordSummary[]>(`/patients/${patientId}/records`)).data;
export const createRecord = async (patientId: number, template_id: number, encounter_id: number | null) =>
  (await api.post<ClinicalRecord>(`/patients/${patientId}/records`, { template_id, encounter_id })).data;
export const fetchRecord = async (id: number) => (await api.get<ClinicalRecord>(`/records/${id}`)).data;
export const saveRecord = async (
  record: Pick<ClinicalRecord, "id" | "version">,
  content: { answers: Answers; absences: Absences; document_ids: number[] },
) => (await api.put<ClinicalRecord>(`/records/${record.id}`, { ...content, expected_version: record.version })).data;
export const signRecord = async (record: Pick<ClinicalRecord, "id" | "version">) =>
  (await api.post<ClinicalRecord>(`/records/${record.id}/sign`, { expected_version: record.version })).data;
export const discardRecord = async (id: number) => {
  await api.delete(`/records/${id}`);
};
export const addToRecord = async (id: number, payload: AddendumPayload) =>
  (await api.post<ClinicalRecord>(`/records/${id}/addenda`, payload)).data;

export const fetchCustody = async () => (await api.get<Custody[]>("/records/custody")).data;
export const transferCustody = async (payload: { from_user_id: number; to_user_id: number; reason: string }) =>
  (await api.post<{ moved: number }>("/records/custody/transfer", payload)).data;

type Detail = { code?: string; fields?: Record<string, string> };

function detailOf(error: unknown): Detail {
  const detail: unknown = axios.isAxiosError(error) ? error.response?.data?.detail : null;
  return detail && typeof detail === "object" && !Array.isArray(detail) ? (detail as Detail) : {};
}

/** Problema por campo, como o servidor devolveu. */
export const recordFieldProblems = (error: unknown) => detailOf(error).fields ?? {};

export function recordErrorMessage(error: unknown) {
  const key = `records.errors.${detailOf(error).code}`;
  return i18n.exists(key) ? i18n.t(key) : i18n.t("records.errors.generic");
}
