import { useTranslation } from "react-i18next";

import { invitationLink } from "../services/organization";

export default function InvitationLink({ token, email }: { token: string; email: string }) {
  const { t } = useTranslation();
  const link = invitationLink(token);
  return (
    <div className="subtle-panel grid gap-2 p-4" role="status">
      <label className="grid gap-1.5">
        <span className="label">{t("invitations.link", { email })}</span>
        <input className="field" onFocus={(event) => event.target.select()} readOnly value={link} />
      </label>
      <p className="field-hint">{t("invitations.linkHint")}</p>
      <button className="btn-secondary justify-self-start" onClick={() => void navigator.clipboard?.writeText(link)} type="button">{t("common.copy")}</button>
    </div>
  );
}
