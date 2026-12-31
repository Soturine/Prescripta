import { useTranslation } from "react-i18next";

import { invitationLink } from "../services/organization";
import CopyLink from "./CopyLink";

export default function InvitationLink({ token, email }: { token: string; email: string }) {
  const { t } = useTranslation();
  return <CopyLink hint={t("invitations.linkHint")} label={t("invitations.link", { email })} link={invitationLink(token)} />;
}
