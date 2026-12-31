import type { Profession } from "./user";

export type FieldType = "text" | "long_text" | "number" | "date" | "yes_no" | "choice" | "multi_choice";
export type Absence = "not_asked" | "unknown" | "declined";
export type RecordClass = "chart" | "restricted";
export type Answer = string | number | boolean | string[];
export type Answers = Record<string, Answer>;
export type Absences = Record<string, Absence>;

export type FormFieldDefinition = {
  key: string;
  label: string;
  type: FieldType;
  help: string | null;
  required: boolean;
  options: { value: string; label: string }[];
  unit: string | null;
  minimum: number | null;
  maximum: number | null;
  show_if: { field: string; is_any_of: (string | boolean)[] } | null;
  visible_to: Profession[];
};

export type RecordForm = { sections: { key: string; title: string; fields: FormFieldDefinition[] }[] };

export type TemplateVersion = {
  id: number;
  number: number;
  status: "draft" | "published";
  form: RecordForm;
  form_sha256: string;
  published_at: string | null;
};

type TemplateBase = {
  title: string;
  profession: Profession | null;
  record_class: RecordClass;
  retention_years: number | null;
  retention_basis: string | null;
};

export type RecordTemplate = TemplateBase & {
  id: number;
  active: boolean;
  published: TemplateVersion | null;
  draft: TemplateVersion | null;
};

export type TemplateStarter = TemplateBase & { key: string; form: RecordForm };
export type TemplatePayload = TemplateBase & { form: RecordForm };

export type RecordSummary = {
  id: number;
  patient_id: number;
  encounter_id: number | null;
  title: string;
  record_class: RecordClass;
  status: "draft" | "signed" | "discarded";
  author_name: string;
  author_profession: Profession;
  author_is_me: boolean;
  created_at: string;
  signed_at: string | null;
  addenda: number;
};

export type OwnRecord = RecordSummary & { patient_name: string };

export type Addendum = {
  id: number;
  kind: "addendum" | "correction";
  field_key: string | null;
  text: string;
  reason: string | null;
  author_name: string;
  created_at: string;
};

export type ClinicalRecord = RecordSummary & {
  template_id: number;
  version: number;
  form: RecordForm;
  template_version: number;
  answers: Answers;
  patient_name: string;
  absences: Absences;
  hidden_fields: string[];
  document_ids: number[];
  addenda_list: Addendum[];
  integrity: "draft" | "intact" | "broken";
  retention_years: number | null;
  retention_basis: string | null;
};

export type AddendumPayload = {
  kind: Addendum["kind"];
  field_key: string | null;
  text: string;
  reason: string | null;
};

export type Custody = { user_id: number; name: string; active: boolean; records: number };
