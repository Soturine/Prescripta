import { useInfiniteQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import EmptyState from "../components/EmptyState";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import RecordList from "../components/records/RecordList";
import StatusPanel from "../components/ui/StatusPanel";
import { fetchOwnRecords, OWN_RECORDS_PAGE } from "../services/records";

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
  const query = useInfiniteQuery({
    queryKey: ["records", "own", status],
    queryFn: ({ pageParam }) => fetchOwnRecords(status, pageParam),
    initialPageParam: 0,
    getNextPageParam: (last, pages) => (last.length === OWN_RECORDS_PAGE ? pages.length * OWN_RECORDS_PAGE : undefined),
  });
  // Um registro mexido entre duas páginas desloca a lista; sem isto ele se repetiria.
  const records = [...new Map(query.data?.pages.flat().map((item) => [item.id, item])).values()];
  const title = t(`records.own.${status}`);
  return (
    <section aria-labelledby={`own-${status}`} className="grid gap-3">
      <h2 className="text-lg font-bold" id={`own-${status}`}>{title}</h2>
      {query.isPending ? <LoadingState label={t("common.loading")} /> : null}
      {query.isError ? <StatusPanel actions={<button className="btn-secondary" onClick={() => void query.refetch()} type="button">{t("common.tryAgain")}</button>} title={t("records.loadError")} tone="danger" /> : null}
      {query.data && !records.length ? <EmptyState description={t(`records.own.${status}EmptyHint`)} title={t(`records.own.${status}Empty`)} /> : null}
      {records.length ? <RecordList label={title} records={records} /> : null}
      {query.hasNextPage ? <button className="btn-secondary justify-self-start" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()} type="button">{t("records.showOlder")}</button> : null}
    </section>
  );
}
