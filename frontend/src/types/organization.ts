import type { MessageStatus } from "./portalAdmin";
import type { User, UserRole } from "./user";

export type Module =
  | "scheduling"
  | "records"
  | "medication_safety"
  | "pharmacy"
  | "evidence"
  | "research"
  | "ai"
  | "portal"
  | "finance"
  | "stock";

export const MODULES: readonly Module[] = [
  "scheduling",
  "records",
  "medication_safety",
  "pharmacy",
  "evidence",
  "research",
  "ai",
  "portal",
  "finance",
  "stock",
];

export const LIMITS = ["users", "patients", "document_storage_mb"] as const;
export type Limit = (typeof LIMITS)[number];

export const ORGANIZATION_KINDS = [
  "psychology",
  "physiotherapy",
  "speech_therapy",
  "nutrition",
  "dentistry",
  "medical",
  "multiprofessional",
  "pharmacy",
  "research",
  "education",
] as const;
export type OrganizationKind = (typeof ORGANIZATION_KINDS)[number];

export const COUNTRIES = ["BR", "ES", "US", "ZZ"] as const;
export type Country = (typeof COUNTRIES)[number];
export type CountryProfile = {
  country: Country;
  locale: string;
  timezone: string;
  currency: string;
  identifiers: string[];
  has_local_catalog: boolean;
};

export type OrganizationStatus = "active" | "suspended" | "archived" | "deletion_requested" | "purged";

export type Organization = {
  id: string;
  name: string;
  kind: OrganizationKind;
  status: OrganizationStatus;
  access: "full" | "read_only" | "closed";
  country: Country;
  /** Falso: o catálogo de medicamentos e as doses do sistema são de outro país. */
  has_local_catalog: boolean;
  timezone: string;
  locale: string;
  modules: Module[];
  operates_platform: boolean;
};

/** A pessoa que entrou, com a organização em que está agora. */
export type SessionUser = User & { organization: Organization; email_confirmed?: boolean };

export type Membership = {
  institution_id: string;
  institution_name: string;
  role: UserRole;
  current: boolean;
};

export type PlanUsage = {
  plan: string;
  modules: Module[];
  limits: Partial<Record<Limit, number>>;
  usage: Record<Limit, number>;
  trial_ends_on: string | null;
  status: OrganizationStatus;
  status_reason: string | null;
  purge_after: string | null;
};

export type Invitation = {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
  revoked_at: string | null;
  /** Situação do e-mail do convite; vazio quando a instalação não envia e-mail. */
  mail?: MessageStatus | null;
};
export type InvitationIssued = { invitation: Invitation; token: string; emailed?: boolean };
export type InvitationPreview = {
  institution_name: string;
  name: string;
  email: string;
  role: UserRole;
  expires_at: string;
};

export type Plan = { code: string; modules: Module[]; limits: Partial<Record<Limit, number>> };

export type PlanChoice = {
  plan: string;
  modules: Partial<Record<Module, boolean>>;
  limits: Partial<Record<Limit, number | null>>;
  trial_ends_on: string | null;
};

export type PlatformOrganization = PlanUsage &
  Pick<Organization, "id" | "name" | "kind" | "access"> & {
    created_at: string;
    module_overrides: PlanChoice["modules"];
    limit_overrides: PlanChoice["limits"];
  };

export type PlatformOrganizationCreate = PlanChoice & {
  id: string;
  name: string;
  kind: OrganizationKind;
  country: Country;
  admin_name: string;
  admin_email: string;
};
