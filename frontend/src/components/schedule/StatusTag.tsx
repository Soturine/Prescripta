import { useTranslation } from "react-i18next";

import type { AppointmentStatus } from "../../types/clinic";

export default function StatusTag({ status }: { status: AppointmentStatus }) {
  const { t } = useTranslation();
  return (
    <span className="appointment-tag" data-status={status}>
      {t(`schedule.statuses.${status}`)}
    </span>
  );
}
