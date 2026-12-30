import type { InputHTMLAttributes } from "react";

import { splitList } from "../utils/formatters";
import FormField from "./FormField";

type TagInputProps = InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  valuePreview?: string;
  error?: string;
};

export default function TagInput({ label, valuePreview, error, ...props }: TagInputProps) {
  const tags = splitList(valuePreview ?? String(props.defaultValue ?? ""));
  return (
    <div className="grid content-start gap-1.5">
      <FormField error={error} label={label}>
        <input className="field" {...props} />
      </FormField>
      {tags.length ? (
        <span className="flex flex-wrap gap-1.5">
          {tags.map((tag) => (
            <span
              className="rounded-lg bg-slate-100 px-2 py-1 text-xs font-semibold text-slate-700"
              key={tag}
            >
              {tag}
            </span>
          ))}
        </span>
      ) : null}
    </div>
  );
}
