import { ShieldX } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

export default function AccessDenied() {
  const { t } = useTranslation();
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-amber-950 shadow-sm">
      <ShieldX aria-hidden="true" className="h-8 w-8" />
      <h1 className="mt-3 text-2xl font-bold outline-none" id="page-title" tabIndex={-1}>{t("accessDenied.title")}</h1>
      <p className="mt-2 max-w-2xl text-sm leading-6">
        {t("accessDenied.body")}
      </p>
      <Link className="btn-secondary mt-5 w-fit" to="/">
        {t("accessDenied.back")}
      </Link>
    </div>
  );
}
