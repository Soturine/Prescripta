import { cloneElement, useId, type HTMLAttributes, type ReactElement } from "react";

type FormFieldProps = {
  label: string;
  error?: string;
  hint?: string;
  children: ReactElement<HTMLAttributes<HTMLElement>>;
};

// O erro e a dica ficam fora do rótulo: dentro dele, o leitor de tela os leria como nome do campo.
export default function FormField({ label, error, hint, children }: FormFieldProps) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div className="grid content-start gap-1.5">
      <label className="label" htmlFor={id}>{label}</label>
      {cloneElement(children, {
        id,
        ...(note ? { "aria-describedby": `${id}-note` } : {}),
        ...(error ? { "aria-invalid": true } : {}),
      })}
      {note ? (
        <span className={error ? "field-error" : "field-hint"} id={`${id}-note`} role={error ? "alert" : undefined}>
          {note}
        </span>
      ) : null}
    </div>
  );
}
