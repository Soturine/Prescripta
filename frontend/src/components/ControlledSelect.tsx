import type { SelectHTMLAttributes } from "react";

import type { VocabularyOption } from "../utils/clinicalVocabulary";
import FormField from "./FormField";

type ControlledSelectProps = SelectHTMLAttributes<HTMLSelectElement> & {
  label: string;
  options: VocabularyOption[];
  error?: string;
};

export default function ControlledSelect({
  label,
  options,
  error,
  ...props
}: ControlledSelectProps) {
  return (
    <FormField error={error} label={label}>
      <select className="field" {...props}>
        {options.map((option) => (
          <option key={option.value || "empty"} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </FormField>
  );
}
