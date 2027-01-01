import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { fetchSignInOptions } from "../../services/account";
import { fetchPortalMessages, portalErrorMessage, retryPortalMessage } from "../../services/portalAdmin";
import { MESSAGE_STATUSES, type MessageStatus } from "../../types/portalAdmin";
import { formatDateTime } from "../../utils/formatters";
import FormField from "../FormField";
import StatusPanel from "../ui/StatusPanel";

export default function Messages() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [status, setStatus] = useState<MessageStatus>("dead");
  const query = useQuery({ queryKey: ["portal", "messages", status], queryFn: () => fetchPortalMessages(status) });
  const mail = useQuery({ queryKey: ["sign-in-options"], queryFn: fetchSignInOptions, staleTime: Infinity, select: (options) => options.mail });
  const retry = useMutation({ mutationFn: retryPortalMessage, onSettled: () => client.invalidateQueries({ queryKey: ["portal", "messages"] }) });
  return (
    <div className="grid gap-5">
      {mail.data ? <StatusPanel title={t(`portalAdmin.messages.mail.${mail.data}`)}>{t(`portalAdmin.messages.mail.${mail.data}Body`)} {t("portalAdmin.messages.privacy")}</StatusPanel> : null}
      <FormField label={t("portalAdmin.messages.show")}>
        <select className="field sm:w-72" onChange={(event) => { retry.reset(); setStatus(event.target.value as MessageStatus); }} value={status}>
          {MESSAGE_STATUSES.map((item) => <option key={item} value={item}>{t(`portalAdmin.messages.status.${item}`)}</option>)}
        </select>
      </FormField>
      {query.error ?? retry.error ? <p className="field-error" role="alert">{portalErrorMessage(query.error ?? retry.error)}</p> : null}
      {query.data?.length === 0 ? <p>{t(status === "dead" ? "portalAdmin.messages.noneDead" : "portalAdmin.messages.none")}</p> : null}
      <ul className="divide-y divide-slate-200 border-y border-slate-200 empty:hidden">
        {query.data?.map((item) => (
          <li className="flex flex-wrap items-center justify-between gap-3 py-4" key={item.id}>
            <div className="grid gap-1 text-sm">
              <p className="text-base font-bold">{t(`portalAdmin.messages.kinds.${item.kind}`)}</p>
              <p>{t("portalAdmin.messages.toBy", { name: item.to, channel: t(`portalAdmin.messages.channels.${item.channel}`) })}</p>
              {item.problem ? <p className="font-bold">{t(`portalAdmin.messages.problems.${item.problem}`, { context: item.channel === "email" ? "email" : "phone" })}</p> : null}
              <p className="text-slate-600">
                {t("portalAdmin.messages.attempts", { count: item.attempts })}{" "}
                {t(item.status === "pending" ? "portalAdmin.messages.next" : "portalAdmin.messages.created", { date: formatDateTime(item.status === "pending" ? item.due_at : item.created_at) })}
              </p>
            </div>
            {item.status === "dead" && item.problem !== "invalid_address" ? (
              <button className="btn-secondary" disabled={retry.isPending} onClick={() => retry.mutate(item.id)} type="button">{t("portalAdmin.messages.retry")}</button>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
