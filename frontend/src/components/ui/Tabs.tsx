import { useEffect, useRef, type KeyboardEvent } from "react";

export type TabOption = { id: string; label: string; badge?: string | number };

export default function Tabs({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: TabOption[];
  value: string;
  onChange: (value: string) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);
  // Em tela estreita a faixa rola: a aba aberta pelo endereço ficaria fora da vista.
  useEffect(() => {
    const tab = strip.current?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (strip.current && tab) strip.current.scrollLeft = tab.offsetLeft - strip.current.offsetLeft - (strip.current.clientWidth - tab.offsetWidth) / 2;
  }, [value]);

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const nextIndex = event.key === 'Home'
      ? 0
      : event.key === 'End'
        ? options.length - 1
        : (index + (event.key === 'ArrowRight' ? 1 : -1) + options.length) % options.length;
    onChange(options[nextIndex].id);
    strip.current?.querySelectorAll<HTMLElement>('[role="tab"]')[nextIndex]?.focus();
  }

  return (
    <div aria-label={label} className="flex gap-1 overflow-x-auto rounded-xl bg-slate-100 p-1" ref={strip} role="tablist">
      {options.map((option, index) => (
        <button
          aria-selected={value === option.id}
          className={`min-h-10 shrink-0 rounded-lg px-3 py-2 text-sm font-bold transition ${value === option.id ? 'bg-surface text-ink shadow-xs' : 'text-slate-600 hover:text-ink'}`}
          id={`tab-${option.id}`}
          key={option.id}
          onClick={() => onChange(option.id)}
          onKeyDown={(event) => handleKeyDown(event, index)}
          role="tab"
          tabIndex={value === option.id ? 0 : -1}
          type="button"
        >
          {option.label}{option.badge !== undefined ? <span className="ml-2 text-xs text-slate-500">{option.badge}</span> : null}
        </button>
      ))}
    </div>
  );
}
