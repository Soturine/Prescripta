import { ArrowLeft } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { errorText } from "./client";

/** Uma tela do portal: quem usa leitor de tela é levado ao título a cada mudança. */
export default function Screen({ title, back, children }: { title: string; back?: string; children: ReactNode }) {
  const { t } = useTranslation();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    document.title = `${title} | ${t("portal.name")}`;
    heading.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [title, t]);
  return (
    <>
      {back ? <Link className="portal-back" to={back}><ArrowLeft aria-hidden="true" />{t("portal.back")}</Link> : null}
      <h1 id="page-title" ref={heading} tabIndex={-1}>{title}</h1>
      {children}
    </>
  );
}

export function Problem({ error }: { error: unknown }) {
  return error ? <p className="field-error" role="alert">{errorText(error)}</p> : null;
}

/** O resultado de uma leitura: esperando, falhou (com nova tentativa) ou pronto. */
export function Loaded<T>({
  query,
  children,
}: {
  query: { data: T | undefined; error: unknown; refetch: () => unknown };
  children: (data: T) => ReactNode;
}) {
  const { t } = useTranslation();
  if (query.data !== undefined) return <>{children(query.data)}</>;
  if (!query.error) return <p className="portal-wait" role="status">{t("common.loading")}</p>;
  return (
    <div className="grid justify-items-start gap-3">
      <Problem error={query.error} />
      <button className="btn-secondary" onClick={() => void query.refetch()} type="button">{t("portal.tryAgain")}</button>
    </div>
  );
}
