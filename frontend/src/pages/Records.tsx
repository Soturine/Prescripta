import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import RecordList from "../components/records/RecordList";
import StatusPanel from "../components/ui/StatusPanel";
import { fetchOwnRecords } from "../services/records";

/** O que a própria pessoa escreveu. Rascunho esquecido aparece primeiro. */
export default function Records() {
  const { t } = useTranslation();
  return (
    <div className="grid gap-6 lg:gap-8">
      <PageHeader description={t("records.description")} title={t("records.title")} />
      <Group status="draft" />
      <Group status="signed" />
    </div>
  );
}

function Group({ status }: { status: "draft" | "signed" }) {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: ["records", "own", status], queryFn: () => fetchOwnRecords(status) });
  const title = t(`records.own.${status}`);
  return (
    <section aria-labelledby={`own-${status}`} className="grid gap-3">
      <h2 className="text-lg font-bold" id={`own-${status}`}>{title}</h2>
      {query.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {query.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void query.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("records.loadError")} tone="danger" /> : null}
      {query.data?.length === 0 ? <EmptyState description={t(`records.own.${status}EmptyHint`)} title={t(`records.own.${status}Empty`)} /> : null}
      {query.data?.length ? <RecordList label={title} records={query.data} /> : null}
    </section>
  );
}
