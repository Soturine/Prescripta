import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

const open = new Set<object>();

/** Há texto digitado que o servidor ainda não tem. A sessão vencida consulta isto antes de fechar a tela. */
export const hasUnsavedWork = () => open.size > 0;

function destination(event: MouseEvent) {
  if (event.defaultPrevented || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return null;
  const link = event.target instanceof Element ? event.target.closest<HTMLAnchorElement>("a[href]") : null;
  if (!link || link.origin !== window.location.origin || link.target === "_blank" || link.hasAttribute("download")) return null;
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
    const mark = {};
    open.add(mark);
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    const leave = (event: MouseEvent) => {
      const path = destination(event);
      if (!path) return;
      const store = latest.current;
      if (!store && window.confirm(t("records.leaveUnsaved"))) return;
      event.preventDefault();
      event.stopPropagation();
      // Se não salvar, a pessoa continua na página, com o texto e o motivo.
      if (store) void store().then(() => navigate(path), () => undefined);
    };
    window.addEventListener("beforeunload", warn);
    document.addEventListener("click", leave, true);
    return () => {
      open.delete(mark);
      window.removeEventListener("beforeunload", warn);
      document.removeEventListener("click", leave, true);
    };
  }, [dirty, navigate, t]);
}
