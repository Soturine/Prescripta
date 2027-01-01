import { Compass, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "../src/context/AuthContext";
import { leavingIsGuarded } from "../src/hooks/useUnsavedWork";
import { currentLocale, type SupportedLocale } from "../src/i18n";
import { TOURS, type Tour } from "./tours";

const TEXT: Record<SupportedLocale, Record<"open" | "title" | "hint" | "next" | "back" | "end" | "close" | "failed", string> & { step: (at: number, of: number) => string }> = {
  "pt-BR": { open: "Roteiros", title: "Escolha um roteiro", hint: "Cada um entra com a conta fictícia de quem faz aquele trabalho.", next: "Próximo", back: "Anterior", end: "Concluir", close: "Fechar roteiro", failed: "Não foi possível entrar com a conta deste roteiro. Use “Recomeçar” no alto da página.", step: (at, of) => `Passo ${at} de ${of}` },
  "en-US": { open: "Guided tours", title: "Choose a tour", hint: "Each one signs in with the made-up account of whoever does that job.", next: "Next", back: "Previous", end: "Finish", close: "Close tour", failed: "Could not sign in with the account of this tour. Use “Start over” at the top of the page.", step: (at, of) => `Step ${at} of ${of}` },
  "es-ES": { open: "Recorridos", title: "Elija un recorrido", hint: "Cada uno entra con la cuenta ficticia de quien hace ese trabajo.", next: "Siguiente", back: "Anterior", end: "Terminar", close: "Cerrar recorrido", failed: "No se ha podido entrar con la cuenta de este recorrido. Use «Empezar de nuevo» en la parte superior.", step: (at, of) => `Paso ${at} de ${of}` },
};

const HANDS = ["pointerdown", "touchstart", "wheel", "keydown"] as const;

/** Destaca o ponto do passo assim que a tela o desenha, e desfaz ao sair. */
function useSpot(selector: string | undefined, key: string) {
  useEffect(() => {
    if (!selector) return;
    let marked: Element | null = null;
    // A tela anterior pode ter o mesmo ponto, e a nova ainda cresce enquanto carrega: a página acompanha
    // o ponto até a pessoa mexer nela.
    let following = true;
    const release = () => { following = false; };
    const mark = () => {
      const found = document.querySelector(selector);
      if (!found) return;
      if (found !== marked) {
        marked?.removeAttribute("data-tour-spot");
        found.setAttribute("data-tour-spot", "");
        marked = found;
      }
      if (following) found.scrollIntoView({ block: "start" });
    };
    HANDS.forEach((name) => window.addEventListener(name, release, { passive: true }));
    mark();
    const observer = new MutationObserver(mark);
    observer.observe(document.getElementById("root")!, { childList: true, subtree: true });
    return () => {
      observer.disconnect();
      HANDS.forEach((name) => window.removeEventListener(name, release));
      marked?.removeAttribute("data-tour-spot");
    };
  }, [selector, key]);
}

export default function TourPanel({ onOtherAccount }: { onOtherAccount: () => void }) {
  const { login, isAuthenticated } = useAuth();
  const locale = currentLocale();
  const text = TEXT[locale];
  const [choosing, setChoosing] = useState(false);
  const [tour, setTour] = useState<Tour | null>(null);
  const [at, setAt] = useState(0);
  const [failed, setFailed] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const open = choosing || tour !== null;
  const step = tour?.steps[at];
  useSpot(step?.spot, `${tour?.id}:${at}`);

  // O passo novo é lido por leitor de tela e o teclado continua dentro do roteiro.
  useEffect(() => {
    if (!open) return;
    const stay = () => panel.current?.focus({ preventScroll: true });
    stay();
    // Ao abrir, cada tela leva o foco ao próprio título; o roteiro o pega de volta.
    const back = (event: FocusEvent) => { if ((event.target as Element).id === "page-title") stay(); };
    document.addEventListener("focusin", back);
    return () => document.removeEventListener("focusin", back);
  }, [open, tour, at]);

  function go(next: Tour, index: number) {
    window.location.hash = `#${next.steps[index].route}`;
    setTour(next);
    setAt(index);
  }
  async function start(next: Tour) {
    if (leavingIsGuarded("")) return;
    setFailed(false);
    try {
      // Quem ainda não entrou volta, depois da entrada, para o endereço que pediu.
      if (next.account && !isAuthenticated) window.location.hash = `#${next.steps[0].route}`;
      if (next.account) await login(...next.account);
      setChoosing(false);
      go(next, 0);
      // A tela aberta pode recusar a conta nova e mudar o endereço: o aplicativo recomeça no do roteiro.
      if (next.account && isAuthenticated) onOtherAccount();
    } catch { setFailed(true); }
  }
  function close() {
    setChoosing(false);
    setTour(null);
    opener.current?.focus();
  }

  return (
    <>
      <button aria-expanded={open} className="inline-flex min-h-6 items-center gap-1.5 underline underline-offset-4" onClick={() => (open ? close() : setChoosing(true))} ref={opener} type="button"><Compass aria-hidden="true" className="h-4 w-4" />{text.open}</button>
      {open ? (
        <section aria-labelledby="tour-title" className="tour-panel" data-step={tour ? "" : undefined} onKeyDown={(event) => { if (event.key === "Escape") close(); }} ref={panel} tabIndex={-1}>
          <div className="flex items-start justify-between gap-3">
            <h2 className="text-base font-bold" id="tour-title">{tour ? tour.title[locale] : text.title}</h2>
            <button aria-label={text.close} className="icon-button -mr-2 -mt-2 shrink-0" onClick={close} type="button"><X aria-hidden="true" className="h-5 w-5" /></button>
          </div>
          {tour && step ? (
            <>
              <p className="text-sm font-semibold text-slate-600">{text.step(at + 1, tour.steps.length)}</p>
              <p className="mt-2 text-base leading-7">{step.text[locale]}</p>
              <div className="mt-4 flex flex-wrap gap-2">
                {at > 0 ? <button className="btn-secondary" onClick={() => go(tour, at - 1)} type="button">{text.back}</button> : null}
                {at + 1 < tour.steps.length
                  ? <button className="btn-primary" onClick={() => go(tour, at + 1)} type="button">{text.next}</button>
                  : <button className="btn-primary" onClick={close} type="button">{text.end}</button>}
              </div>
            </>
          ) : (
            <>
              <p className="text-sm leading-6 text-slate-600">{text.hint}</p>
              {failed ? <p className="field-error mt-2" role="alert">{text.failed}</p> : null}
              <ul className="mt-3 grid divide-y divide-slate-200 border-t border-slate-200">
                {TOURS.map((item) => <li key={item.id}><button className="min-h-11 w-full py-2 text-left font-bold text-ocean hover:underline" onClick={() => void start(item)} type="button">{item.title[locale]}</button></li>)}
              </ul>
            </>
          )}
        </section>
      ) : null}
    </>
  );
}
