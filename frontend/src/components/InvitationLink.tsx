import { useTranslation } from "react-i18next";

import { invitationLink } from "../services/organization";
import CopyLink from "./CopyLink";

export default function InvitationLink({ token, email, emailed }: { token: string; email: string; emailed?: boolean }) {
  const { t } = useTranslation();
  return <CopyLink hint={t(emailed ? "invitations.linkHintEmailed" : "invitations.linkHint", { email })} label={t("invitations.link", { email })} link={invitationLink(token)} />;
}
