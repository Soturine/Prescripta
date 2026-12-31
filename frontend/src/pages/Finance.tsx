import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import Billables from "../components/finance/Billables";
import Bills from "../components/finance/Bills";
import Charges from "../components/finance/Charges";
import Credit from "../components/finance/Credit";
import { Problem } from "../components/finance/fields";
import Packages from "../components/finance/Packages";
import Prices from "../components/finance/Prices";
import Reports from "../components/finance/Reports";
import Statement from "../components/finance/Statement";
import { useBook } from "../components/finance/useBook";
import LoadingState from "../components/LoadingState";
import PageHeader from "../components/PageHeader";
import Tabs from "../components/ui/Tabs";

const PANELS = { billable: Billables, charges: Charges, credit: Credit, packages: Packages, bills: Bills, statement: Statement, prices: Prices, reports: Reports };
type Panel = keyof typeof PANELS;
/** O balcão cobra e recebe. O resto é de quem administra o dinheiro. */
const DESK: Panel[] = ["billable", "charges", "credit", "packages"];

export default function Finance() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const book = useBook();
  const tabs = book.manages ? (Object.keys(PANELS) as Panel[]) : DESK;
  const tab = tabs.find((id) => id === params.get("tab")) ?? tabs[0];
  const Content = PANELS[tab];
  return (
    <div className="grid gap-6">
      <PageHeader description={t("finance.description")} title={t("finance.title")} />
      <Tabs label={t("finance.tabsLabel")} onChange={(value) => setParams({ tab: value }, { replace: true })} options={tabs.map((id) => ({ id, label: t(`finance.tabs.${id}`) }))} value={tab} />
      {/* Sem a moeda certa nenhum valor pode aparecer. */}
      <div aria-labelledby={`tab-${tab}`} className="min-w-0" role="tabpanel">{book.settings ? <Content /> : book.failure ? <Problem error={book.failure} /> : <LoadingState />}</div>
    </div>
  );
}
