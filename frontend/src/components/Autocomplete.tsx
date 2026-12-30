import type { InputHTMLAttributes } from "react";

import FormField from "./FormField";

type AutocompleteProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  listId: string;
  options: string[];
  error?: string;
};

export default function Autocomplete({
  label,
  listId,
  options,
  error,
  ...props
}: AutocompleteProps) {
  return (
    <>
      <FormField error={error} label={label}>
        <input className="field" list={listId} {...props} />
      </FormField>
      <datalist id={listId}>
        {options.map((option) => (
          <option key={option} value={option} />
        ))}
      </datalist>
    </>
  );
}
