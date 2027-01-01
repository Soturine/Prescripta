import { MonitorDown } from "lucide-react";
import { useTranslation } from "react-i18next";

import { useInstall } from "../hooks/useInstall";

export default function InstallButton({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const install = useInstall();
  if (!install) return null;
  return <button className={`btn-secondary ${className}`} onClick={install} type="button"><MonitorDown aria-hidden="true" className="h-4 w-4" />{t("install.action")}</button>;
}
