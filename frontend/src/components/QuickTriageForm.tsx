import { zodResolver } from "@hookform/resolvers/zod";
import { Save } from "lucide-react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import type { QuickTriagePayload } from "../types/patient";
import { answers, fromAnswer } from "../utils/clinicalAnswers";
import {
  cardiacOptions,
  gastrointestinalOptions,
  hepaticOptions,
  renalOptions,
} from "../utils/clinicalVocabulary";
import { splitList } from "../utils/formatters";
import { AnswerSelect, KnownListField } from "./ClinicalAnswerFields";
import ControlledSelect from "./ControlledSelect";

const triageLists = ["allergies", "current_medications", "adverse_reactions"] as const;

const triageSchema = z.object({
  renal_condition: z.string().optional(),
  hepatic_condition: z.string().optional(),
  cardiac_condition: z.string().optional(),
  gastrointestinal_history: z.string().optional(),
  hypertension: z.enum(answers),
  diabetes: z.enum(answers),
  pregnancy_or_lactation: z.enum(answers),
  none_allergies: z.boolean(),
  none_current_medications: z.boolean(),
  none_adverse_reactions: z.boolean(),
  allergies: z.string().optional(),
  current_medications: z.string().optional(),
  adverse_reactions: z.string().optional(),
  condition_to_review: z.string().optional(),
  clinical_notes: z.string().optional(),
});

type QuickTriageValues = z.infer<typeof triageSchema>;

type QuickTriageFormProps = {
  onSubmit: (payload: QuickTriagePayload) => Promise<void> | void;
};

export default function QuickTriageForm({ onSubmit }: QuickTriageFormProps) {
  const { t } = useTranslation();
  const {
    formState: { isSubmitting },
    handleSubmit,
    register,
    reset,
    setValue,
  } = useForm<QuickTriageValues>({
    resolver: zodResolver(triageSchema),
    defaultValues: {
      renal_condition: "",
      hepatic_condition: "",
      cardiac_condition: "",
      gastrointestinal_history: "",
      hypertension: "",
      diabetes: "",
      pregnancy_or_lactation: "",
      none_allergies: false,
      none_current_medications: false,
      none_adverse_reactions: false,
      allergies: "",
      current_medications: "",
      adverse_reactions: "",
      condition_to_review: "",
      clinical_notes: "",
    },
  });

  async function submit(values: QuickTriageValues) {
    await onSubmit({
      renal_condition: values.renal_condition || null,
      hepatic_condition: values.hepatic_condition || null,
      cardiac_condition: values.cardiac_condition || null,
      gastrointestinal_history: values.gastrointestinal_history || null,
      hypertension: fromAnswer(values.hypertension),
      diabetes: fromAnswer(values.diabetes),
      pregnancy_or_lactation: fromAnswer(values.pregnancy_or_lactation),
      allergies: splitList(values.allergies ?? ""),
      current_medications: splitList(values.current_medications ?? ""),
      adverse_reactions: splitList(values.adverse_reactions ?? ""),
      condition_to_review: values.condition_to_review || null,
      clinical_notes: values.clinical_notes || null,
      confirmed_absent: triageLists.filter((field) => values[`none_${field}`]),
    });
    reset();
  }

  return (
    <form className="grid gap-4" onSubmit={handleSubmit(submit)}>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <ControlledSelect label={t("patientForm.renal")} options={renalOptions} {...register("renal_condition")} />
        <ControlledSelect label={t("patientForm.hepatic")} options={hepaticOptions} {...register("hepatic_condition")} />
        <ControlledSelect label={t("patientForm.cardiovascular")} options={cardiacOptions} {...register("cardiac_condition")} />
        <ControlledSelect
          label={t("patientForm.gastrointestinal")}
          options={gastrointestinalOptions}
          {...register("gastrointestinal_history")}
        />
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        <AnswerSelect label={t("patientForm.hypertension")} {...register("hypertension")} />
        <AnswerSelect label={t("patientForm.diabetes")} {...register("diabetes")} />
        <AnswerSelect label={t("quickTriage.pregnantBreastfeeding")} {...register("pregnancy_or_lactation")} />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <KnownListField
          input={register("allergies", { onChange: () => setValue("none_allergies", false) })}
          label={t("quickTriage.allergies")}
          none={register("none_allergies")}
          noneLabel={t("clinicalStates.none_allergies")}
          placeholder={t("common.catalogTermExample", { terms: "dipirona" })}
        />
        <KnownListField
          input={register("current_medications", { onChange: () => setValue("none_current_medications", false) })}
          label={t("patientForm.currentMedications")}
          none={register("none_current_medications")}
          noneLabel={t("clinicalStates.none_current_medications")}
        />
        <KnownListField
          input={register("adverse_reactions", { onChange: () => setValue("none_adverse_reactions", false) })}
          label={t("quickTriage.sideEffects")}
          none={register("none_adverse_reactions")}
          noneLabel={t("clinicalStates.none_adverse_reactions")}
        />
        <label className="grid gap-1.5">
          <span className="label">{t("quickTriage.conditionToReview")}</span>
          <input className="field" placeholder={t("common.catalogTermExample", { terms: "diabetes tipo 2" })} {...register("condition_to_review")} />
        </label>
      </div>
      <label className="grid gap-1.5">
        <span className="label">{t("quickTriage.notes")}</span>
        <textarea className="field min-h-20 resize-y" {...register("clinical_notes")} />
      </label>
      <div className="flex justify-end">
        <button className="btn-primary" disabled={isSubmitting} type="submit">
          <Save aria-hidden="true" className="h-4 w-4" />
          {t("quickTriage.save")}
        </button>
      </div>
    </form>
  );
}
