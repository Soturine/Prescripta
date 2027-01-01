import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import Agenda from "../components/schedule/Agenda";
import Configuration from "../components/schedule/Configuration";
import Metrics from "../components/schedule/Metrics";
import Requested from "../components/schedule/Requested";
import Waitlist from "../components/schedule/Waitlist";
import StatusPanel from "../components/ui/StatusPanel";
import Tabs from "../components/ui/Tabs";
import { useAuth } from "../context/AuthContext";
import { clinicErrorMessage, fetchClinicSetup } from "../services/clinic";
import { remember, remembered } from "../utils/remembered";
import { nothingToShow } from "../services/network";

export default function Schedule() {
  const { t } = useTranslation();
  const { can, canAny } = useAuth();
  const [params, setParams] = useSearchParams();
  const query = useQuery({ queryKey: ["clinic", "setup"], queryFn: fetchClinicSetup });

  const tabs = [
    canAny("schedule.read_unit", "schedule.read_own") ? "agenda" : null,
    can("schedule.manage") ? "requested" : null,
    can("schedule.manage") ? "waitlist" : null,
    canAny("schedule.read_unit", "schedule.configure") ? "metrics" : null,
    can("schedule.configure") ? "setup" : null,
  ].filter((item) => item !== null);
  if (query.isPending) return <LoadingState label={t("schedule.loading")} />;
  if (!query.data || nothingToShow(query)) return <StatusPanel title={t("schedule.loadFailed")} tone="danger">{clinicErrorMessage(query.error)}</StatusPanel>;

  const setup = query.data;
  const location = setup.locations.find((item) => item.id === Number(params.get("location") ?? remembered("schedule-location"))) ?? setup.locations[0] ?? null;
  // Sem unidade não há agenda nem indicador a mostrar: quem pode cadastrar começa por ela.
  const first = !location && tabs.includes("setup") ? "setup" : tabs[0];
  const tab = tabs.find((item) => item === params.get("tab")) ?? first;
  const select = (key: string, value: string) =>
    setParams((current) => {
      current.set(key, value);
      return current;
    }, { replace: true });

  return (
    <div className="grid gap-6">
      <PageHeader
        actions={
          setup.locations.length > 1 ? (
            <label className="grid gap-1">
              <span className="label">{t("schedule.location")}</span>
              <select className="field" onChange={(event) => { remember("schedule-location", Number(event.target.value)); select("location", event.target.value); }} value={location?.id}>
                {setup.locations.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </select>
            </label>
          ) : null
        }
        description={t("schedule.description")}
        title={t("schedule.title")}
      />
      {tabs.length > 1 ? (
        <Tabs
          label={t("schedule.tabsLabel")}
          onChange={(value) => select("tab", value)}
          options={tabs.map((id) => ({ id, label: t(`schedule.tabs.${id}`) }))}
          value={tab}
        />
      ) : null}
      <div aria-labelledby={tabs.length > 1 ? `tab-${tab}` : undefined} className="min-w-0" role={tabs.length > 1 ? "tabpanel" : undefined}>
        {tab === "setup" ? (
          <Configuration location={location} setup={setup} />
        ) : !location ? (
          <StatusPanel title={t("schedule.noLocationTitle")}>{t("schedule.noLocationBody")}</StatusPanel>
        ) : tab === "agenda" ? (
          <Agenda key={location.id} location={location} setup={setup} />
        ) : tab === "requested" ? (
          <Requested setup={setup} />
        ) : tab === "waitlist" ? (
          <Waitlist setup={setup} />
        ) : (
          <Metrics key={location.id} location={location} />
        )}
      </div>
    </div>
  );
}
