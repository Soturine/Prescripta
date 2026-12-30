import type { SelectHTMLAttributes } from "react";
import type { UseFormRegisterReturn } from "react-hook-form";
import { useTranslation } from "react-i18next";

import { answers } from "../utils/clinicalAnswers";
import ControlledSelect from "./ControlledSelect";
import FormField from "./FormField";

type AnswerSelectProps = SelectHTMLAttributes<HTMLSelectElement> & { label: string };

export function AnswerSelect(props: AnswerSelectProps) {
  const { t } = useTranslation();
  const options = answers.map((value) => ({
    value,
    label: t(value ? `common.${value}` : "clinicalStates.unknown"),
  }));
  return <ControlledSelect {...props} options={options} />;
}

type KnownListFieldProps = {
  label: string;
  noneLabel: string;
  placeholder?: string;
  input: UseFormRegisterReturn;
  none: UseFormRegisterReturn;
};

export function KnownListField({ label, noneLabel, placeholder, input, none }: KnownListFieldProps) {
  return (
    <div className="grid content-start gap-1.5">
      <FormField label={label}>
        <input className="field" placeholder={placeholder} {...input} />
      </FormField>
      <label className="flex min-h-11 items-center gap-2 text-sm text-slate-700">
        <input className="h-4 w-4 shrink-0 accent-ocean" type="checkbox" {...none} />
        {noneLabel}
      </label>
    </div>
  );
}
