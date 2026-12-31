import { LockKeyhole } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { RecordSummary } from "../../types/record";
import { formatDateTime, translateCode } from "../../utils/formatters";
import Badge from "../ui/Badge";

export default function RecordList({ label, records }: { label: string; records: (RecordSummary & { patient_name?: string })[] }) {
  const { t } = useTranslation();
  return (
    <ul aria-label={label} className="surface-card divide-y divide-slate-200">
      {records.map((record) => (
        <li key={record.id}>
          <Link className="flex min-h-16 flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 hover:bg-slate-50 sm:px-5" to={`/records/${record.id}`}>
            <span className="min-w-0 flex-1 basis-60">
              <strong className="block text-ink">{record.patient_name ?? record.title}</strong>
              <span className="block text-sm text-slate-600">
                {record.patient_name
                  ? record.title
                  : t("records.writtenBy", { name: record.author_name, profession: translateCode("professions", record.author_profession) })}
              </span>
            </span>
            {record.record_class === "restricted" ? <Badge icon={<LockKeyhole aria-hidden="true" className="h-3.5 w-3.5" />} tone="ai">{t("records.classes.restricted")}</Badge> : null}
            {record.addenda ? <Badge>{t("records.addendaCount", { count: record.addenda })}</Badge> : null}
            <Badge tone={record.status === "signed" ? "success" : "warning"}>{t(`records.status.${record.status}`)}</Badge>
            <time className="text-sm text-slate-600 tabular-nums" dateTime={record.signed_at ?? record.created_at}>{formatDateTime(record.signed_at ?? record.created_at)}</time>
          </Link>
        </li>
      ))}
    </ul>
  );
}
