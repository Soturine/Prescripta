import { useTranslation } from "react-i18next";

import { useAuth } from "../context/AuthContext";
import StatusPanel from "./ui/StatusPanel";

/** O catálogo que acompanha o sistema é brasileiro. Em outro país, isso precisa estar à vista de quem consulta. */
export default function ForeignCatalogNotice({ className }: { className?: string }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  if (user?.organization.has_local_catalog !== false) return null;
  return (
    <div className={className}>
      <StatusPanel title={t("foreignCatalog.title")} tone="warning">{t("foreignCatalog.body")}</StatusPanel>
    </div>
  );
}
