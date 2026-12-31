import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import PageHeader from "../components/PageHeader";
import Access from "../components/portal/Access";
import Messages from "../components/portal/Messages";
import ReceivedRequests from "../components/portal/ReceivedRequests";
import ReceivedUploads from "../components/portal/ReceivedUploads";
import Rules from "../components/portal/Rules";
import Tabs from "../components/ui/Tabs";
import { useAuth } from "../context/AuthContext";
import { portalLink } from "../services/portalAdmin";
import { opensNewTab } from "../utils/publicLink";

const PANELS = { access: Access, uploads: ReceivedUploads, requests: ReceivedRequests, messages: Messages, rules: Rules };
type Panel = keyof typeof PANELS;

/** O lado da clínica. Cada aba segue a capacidade de quem entrou; o servidor confere de novo. */
export default function PatientPortal() {
  const { t } = useTranslation();
  const { can, user } = useAuth();
  const [params, setParams] = useSearchParams();
  const manages = can("portal.manage");
  const shown: Record<Panel, boolean> = {
    // A busca de paciente é a da recepção.
    access: manages && can("schedule.manage"),
    uploads: can("portal.share"),
    requests: true,
    messages: manages,
    rules: manages && can("organization.manage"),
  };
  const tabs = (Object.keys(PANELS) as Panel[]).filter((id) => shown[id]);
  const tab = tabs.find((id) => id === params.get("tab")) ?? tabs[0];
  const Content = PANELS[tab];
  const address = portalLink(user!.organization.id);
  return (
    <div className="grid gap-6">
      <PageHeader description={t("portalAdmin.description")} title={t("portalAdmin.title")} />
      <p className="text-sm">{t("portalAdmin.address")} <a className="break-all font-bold text-ocean underline" href={address} rel="noreferrer" target={opensNewTab() ? "_blank" : undefined}>{address}</a></p>
      <Tabs label={t("portalAdmin.tabsLabel")} onChange={(value) => setParams({ tab: value }, { replace: true })} options={tabs.map((id) => ({ id, label: t(`portalAdmin.tabs.${id}`) }))} value={tab} />
      <div aria-labelledby={`tab-${tab}`} className="min-w-0" role="tabpanel"><Content /></div>
    </div>
  );
}
