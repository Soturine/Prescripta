import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

/** Devolve verdadeiro quando assumiu a saída: salva antes, ou a pessoa preferiu ficar. */
type Guard = (path: string) => boolean;

const open = new Set<Guard>();

/** Há texto digitado que o servidor ainda não tem. A sessão vencida consulta isto antes de fechar a tela. */
export const hasUnsavedWork = () => open.size > 0;

/** Para quem muda de tela sem um link. Falso: pode ir. */
export const leavingIsGuarded = (path: string) => [...open].some((guard) => guard(path));

function destination(event: MouseEvent) {
  if (event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return null;
  const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
  if (!link || link.origin !== window.location.origin || link.target === "_blank" || link.hasAttribute("download")) return null;
  // Na demonstração a tela vive depois do `#`, e um link só muda essa parte.
  if (link.hash.startsWith("#/")) return link.hash === window.location.hash ? null : link.hash.slice(1);
  const path = `${link.pathname}${link.search}`;
  return path === `${window.location.pathname}${window.location.search}` ? null : `${path}${link.hash}`;
}

/** Fechar a aba avisa. Sair por um link salva antes quando há como salvar; se não, pergunta. */
export function useUnsavedWork(dirty: boolean, save?: () => Promise<unknown>) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const latest = useRef(save);
  useEffect(() => {
    latest.current = save;
  });

  useEffect(() => {
    if (!dirty) return;
    const guard: Guard = (path) => {
      const store = latest.current;
      if (!store) return !window.confirm(t("records.leaveUnsaved"));
      // Se não salvar, a pessoa continua na página, com o texto e o motivo.
      void store().then(() => navigate(path), () => undefined);
      return true;
    };
    open.add(guard);
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    const leave = (event: MouseEvent) => {
      const path = destination(event);
      if (!path || !guard(path)) return;
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("beforeunload", warn);
    document.addEventListener("click", leave, true);
    return () => {
      open.delete(guard);
      window.removeEventListener("beforeunload", warn);
      document.removeEventListener("click", leave, true);
    };
  }, [dirty, navigate, t]);
}
