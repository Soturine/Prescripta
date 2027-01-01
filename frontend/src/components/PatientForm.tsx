import { zodResolver } from "@hookform/resolvers/zod";
import type { TFunction } from "i18next";
import { Plus, Save } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useForm, type DefaultValues } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import { useUnsavedWork } from "../hooks/useUnsavedWork";
import type { Patient, PatientPayload } from "../types/patient";
import {
  answers,
  confirmableLists,
  fromAnswer,
  toAnswer,
  withCurrentValue,
} from "../utils/clinicalAnswers";
import {
  cardiacOptions,
  gastrointestinalOptions,
  hepaticOptions,
  renalOptions,
} from "../utils/clinicalVocabulary";
import { joinList, splitList } from "../utils/formatters";
import { AnswerSelect, KnownListField } from "./ClinicalAnswerFields";
import ControlledSelect from "./ControlledSelect";
import FormField from "./FormField";

const createPatientSchema = (t: TFunction) => z
  .object({
    name: z.string().min(2, t("patientForm.errors.name")),
    birth_date: z.string().optional(),
    age: z.number().int().min(0).max(130).optional(),
    weight_kg: z.number({ error: t("patientForm.errors.weight") }).positive(t("patientForm.errors.weight")).optional(),
    height_cm: z.number().min(1).max(260).optional(),
    sex_for_dosing_calculation: z.enum(["male", "female"]).or(z.literal("")).optional(),
    phone: z.string().optional(),
    email: z.string().optional(),
    mother_name: z.string().optional(),
    allergies: z.string().optional(),
    comorbidities: z.string().optional(),
    current_medications: z.string().optional(),
    renal_condition: z.string().optional(),
    hepatic_condition: z.string().optional(),
    cardiac_condition: z.string().optional(),
    gastrointestinal_history: z.string().optional(),
    hypertension: z.enum(answers),
    diabetes: z.enum(answers),
    pregnancy_or_lactation: z.enum(answers),
    none_allergies: z.boolean(),
    none_comorbidities: z.boolean(),
    none_current_medications: z.boolean(),
    none_adverse_reactions: z.boolean(),
    mental_health_factors: z.string().optional(),
    reproductive_gynecologic_factors: z.string().optional(),
    adverse_reactions: z.string().optional(),
    clinical_notes: z.string().optional(),
  })
  .refine((data) => data.age !== undefined || Boolean(data.birth_date), {
    message: t("patientForm.errors.ageOrBirth"),
    path: ["age"],
  });

type PatientFormValues = z.infer<ReturnType<typeof createPatientSchema>>;

// `reset` não limpa um campo cujo valor é undefined: os números do cadastro anterior ficariam na tela.
const BLANK = "" as unknown as undefined;

function initialValues(patient?: Patient): DefaultValues<PatientFormValues> {
  const known = (value: string | null | undefined) => (!value || value === "sem_informacao" ? "" : value);
  const none = (field: (typeof confirmableLists)[number]) => patient?.clinical_states[field] === "confirmed_absent";
  return {
    name: patient?.name ?? "",
    birth_date: patient?.birth_date ?? "",
    age: patient?.age ?? BLANK,
    // Sem peso sugerido: a dose depende dele, e um valor de exemplo salvo por engano parece medido.
    weight_kg: patient?.weight_kg ?? BLANK,
    height_cm: patient?.height_cm ?? BLANK,
    sex_for_dosing_calculation: patient?.sex_for_dosing_calculation ?? "",
    phone: patient?.phone ?? "",
    email: patient?.email ?? "",
    mother_name: patient?.mother_name ?? "",
    allergies: joinList(patient?.allergies),
    comorbidities: joinList(patient?.comorbidities),
    current_medications: joinList(patient?.current_medications),
    renal_condition: known(patient?.renal_condition),
    hepatic_condition: known(patient?.hepatic_condition),
    cardiac_condition: known(patient?.cardiac_condition),
    gastrointestinal_history: known(patient?.gastrointestinal_history),
    hypertension: toAnswer(patient?.hypertension),
    diabetes: toAnswer(patient?.diabetes),
    pregnancy_or_lactation: toAnswer(patient?.pregnancy_or_lactation),
    none_allergies: none("allergies"),
    none_comorbidities: none("comorbidities"),
    none_current_medications: none("current_medications"),
    none_adverse_reactions: none("adverse_reactions"),
    mental_health_factors: joinList(patient?.mental_health_factors),
    reproductive_gynecologic_factors: joinList(patient?.reproductive_gynecologic_factors),
    adverse_reactions: joinList(patient?.adverse_reactions),
    clinical_notes: patient?.clinical_notes ?? "",
  };
}

type PatientFormProps = {
  initialPatient?: Patient;
  submitLabel: string;
  /** Na edição vai junto a versão em que a ficha foi aberta. Se rejeitar, o que foi digitado fica. */
  onSubmit: (payload: PatientPayload & { expected_revision?: string }) => Promise<void> | void;
};

export default function PatientForm({ initialPatient, submitLabel, onSubmit }: PatientFormProps) {
  const { t } = useTranslation();
  const schema = useMemo(() => createPatientSchema(t), [t]);
  const {
    formState: { errors, isDirty, isSubmitting },
    handleSubmit,
    register,
    reset,
    setValue,
  } = useForm<PatientFormValues>({
    resolver: zodResolver(schema),
    defaultValues: initialValues(initialPatient),
  });

  // A versão que preencheu os campos, e não a mais nova que a tela conhece: com a mais nova, o que outra
  // pessoa gravou nesse meio tempo seria apagado sem ninguém ver.
  const [opened, setOpened] = useState(initialPatient);
  useEffect(() => {
    if (!initialPatient || isDirty || initialPatient.revision === opened?.revision) return;
    reset(initialValues(initialPatient));
    setOpened(initialPatient);
  }, [initialPatient, isDirty, opened, reset]);

  useUnsavedWork(isDirty && !isSubmitting);

  const Icon = initialPatient ? Save : Plus;

  async function submit(values: PatientFormValues) {
    const payload = {
      name: values.name,
      birth_date: values.birth_date || null,
      // Com data de nascimento, a idade é calculada; reenviar a antiga recusaria a edição após o aniversário.
      age: values.birth_date ? null : (values.age ?? null),
      weight_kg: values.weight_kg ?? null,
      height_cm: values.height_cm ?? null,
      sex_for_dosing_calculation: values.sex_for_dosing_calculation || null,
      phone: values.phone || null,
      email: values.email || null,
      mother_name: values.mother_name || null,
      allergies: splitList(values.allergies ?? ""),
      comorbidities: splitList(values.comorbidities ?? ""),
      current_medications: splitList(values.current_medications ?? ""),
      renal_condition: values.renal_condition || null,
      hepatic_condition: values.hepatic_condition || null,
      cardiac_condition: values.cardiac_condition || null,
      gastrointestinal_history: values.gastrointestinal_history || null,
      hypertension: fromAnswer(values.hypertension),
      diabetes: fromAnswer(values.diabetes),
      pregnancy_or_lactation: fromAnswer(values.pregnancy_or_lactation),
      mental_health_factors: splitList(values.mental_health_factors ?? ""),
      reproductive_gynecologic_factors: splitList(
        values.reproductive_gynecologic_factors ?? "",
      ),
      adverse_reactions: splitList(values.adverse_reactions ?? ""),
      clinical_notes: values.clinical_notes || null,
      confirmed_absent: [
        ...(opened?.confirmed_absent ?? []).filter(
          (field) => !confirmableLists.some((item) => item === field),
        ),
        ...confirmableLists.filter((field) => values[`none_${field}`]),
      ],
    };
    try {
      await onSubmit(opened ? { ...payload, expected_revision: opened.revision } : payload);
    } catch {
      // Quem enviou mostra o motivo.
      return;
    }
    reset(opened ? values : initialValues());
  }

  return (
    <form className="grid gap-4" noValidate onSubmit={handleSubmit(submit)}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <FormField error={errors.name?.message} label={t("patientForm.name")}>
          <input className="field" {...register("name")} />
        </FormField>

        <FormField error={errors.age?.message} label={t("patientForm.age")}>
          <input
            className="field"
            min="0"
            type="number"
            {...register("age", {
              setValueAs: (value) => (value === "" ? undefined : Number(value)),
            })}
          />
        </FormField>

        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.birthDate")}</span>
          <input className="field" type="date" {...register("birth_date")} />
        </label>

        <FormField error={errors.weight_kg?.message} hint={t("patientForm.weightHint")} label={t("patientForm.weightKg")}>
          <input
            className="field"
            min="0"
            step="0.1"
            type="number"
            {...register("weight_kg", {
              setValueAs: (value) => (value === "" || value === undefined ? undefined : Number(value)),
            })}
          />
        </FormField>

        <FormField error={errors.height_cm?.message} label={t("patientForm.heightCm")}>
          <input
            className="field"
            min="0"
            step="0.1"
            type="number"
            {...register("height_cm", {
              setValueAs: (value) => (value === "" ? undefined : Number(value)),
            })}
          />
        </FormField>

        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.dosingSex")}</span>
          <select className="field" {...register("sex_for_dosing_calculation")}>
            <option value="">{t("patientForm.notReported")}</option>
            <option value="female">{t("patientForm.femalePhysiology")}</option>
            <option value="male">{t("patientForm.malePhysiology")}</option>
          </select>
          <span className="text-xs text-muted">
            {t("patientForm.dosingSexHint")}
          </span>
        </label>

        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.phone")}</span>
          <input className="field" placeholder={t("patientForm.demoPlaceholder")} {...register("phone")} />
        </label>

        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.email")}</span>
          <input className="field" placeholder="paciente@demo.local" {...register("email")} />
        </label>

        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.motherName")}</span>
          <input className="field" placeholder={t("patientForm.matchingHint")} {...register("mother_name")} />
        </label>

        <KnownListField
          input={register("allergies", { onChange: () => setValue("none_allergies", false) })}
          label={t("patientForm.allergies")}
          none={register("none_allergies")}
          noneLabel={t("clinicalStates.none_allergies")}
          placeholder="dipirona"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <KnownListField
          input={register("comorbidities", { onChange: () => setValue("none_comorbidities", false) })}
          label={t("patientForm.comorbidities")}
          none={register("none_comorbidities")}
          noneLabel={t("clinicalStates.none_comorbidities")}
        />
        <KnownListField
          input={register("current_medications", { onChange: () => setValue("none_current_medications", false) })}
          label={t("patientForm.currentMedications")}
          none={register("none_current_medications")}
          noneLabel={t("clinicalStates.none_current_medications")}
        />
        <KnownListField
          input={register("adverse_reactions", { onChange: () => setValue("none_adverse_reactions", false) })}
          label={t("patientForm.adverseReactions")}
          none={register("none_adverse_reactions")}
          noneLabel={t("clinicalStates.none_adverse_reactions")}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.neuropsychiatric")}</span>
          <input
            className="field"
            placeholder={t("common.catalogTermExample", { terms: "uso de ISRS, epilepsia" })}
            {...register("mental_health_factors")}
          />
        </label>

        <label className="grid gap-1.5">
          <span className="label">{t("patientForm.reproductive")}</span>
          <input
            className="field"
            placeholder={t("common.catalogTermExample", { terms: "anticoncepcional hormonal, gestante" })}
            {...register("reproductive_gynecologic_factors")}
          />
        </label>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <ControlledSelect label={t("patientForm.renal")} options={withCurrentValue(renalOptions, initialPatient?.renal_condition)} {...register("renal_condition")} />
        <ControlledSelect label={t("patientForm.hepatic")} options={withCurrentValue(hepaticOptions, initialPatient?.hepatic_condition)} {...register("hepatic_condition")} />
        <ControlledSelect label={t("patientForm.cardiovascular")} options={withCurrentValue(cardiacOptions, initialPatient?.cardiac_condition)} {...register("cardiac_condition")} />
        <ControlledSelect
          label={t("patientForm.gastrointestinal")}
          options={withCurrentValue(gastrointestinalOptions, initialPatient?.gastrointestinal_history)}
          {...register("gastrointestinal_history")}
        />
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <AnswerSelect label={t("patientForm.hypertension")} {...register("hypertension")} />
        <AnswerSelect label={t("patientForm.diabetes")} {...register("diabetes")} />
        <AnswerSelect label={t("patientForm.pregnancyLactation")} {...register("pregnancy_or_lactation")} />
      </div>

      <label className="grid gap-1.5">
        <span className="label">{t("patientForm.clinicalNotes")}</span>
        <textarea className="field min-h-20 resize-y" {...register("clinical_notes")} />
      </label>

      <div className="flex justify-end">
        <button className="btn-primary" disabled={isSubmitting} title={submitLabel} type="submit">
          <Icon aria-hidden="true" className="h-4 w-4" />
          {submitLabel}
        </button>
      </div>
    </form>
  );
}
