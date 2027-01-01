import {
  BookOpenCheck,
  Boxes,
  Building2,
  CalendarDays,
  CircleHelp,
  ClipboardCheck,
  DatabaseZap,
  FileClock,
  FileText,
  FlaskConical,
  LayoutDashboard,
  ListChecks,
  MessagesSquare,
  NotebookPen,
  Pill,
  ServerCog,
  Settings,
  ShieldCheck,
  Siren,
  Smartphone,
  Users,
  Wallet,
} from "lucide-react";

import type { LucideIcon } from "lucide-react";

import { FINANCE_CAPABILITIES } from "../types/finance";
import type { Module, Organization } from "../types/organization";
import { STOCK_CAPABILITIES } from "../types/stock";
import type { Capability } from "../types/user";

/** Quem tem qualquer uma destas entra na agenda; as abas seguem cada capacidade. */
export const SCHEDULE_CAPABILITIES = [
  "schedule.read_own",
  "schedule.read_unit",
  "schedule.manage",
  "schedule.configure",
] as const satisfies readonly Capability[];

/** A recepção cuida dos acessos; quem atende libera conteúdo e confere o que chega. */
export const PORTAL_CAPABILITIES = ["portal.manage", "portal.share"] as const satisfies readonly Capability[];

/** Quem decide uma intervenção, como o médico, também precisa chegar até ela. */
export const PHARMACY_CAPABILITIES = [
  "pharmacy.intervention.read",
  "pharmacy.intervention.write",
  "pharmacy.intervention.decide",
] as const satisfies readonly Capability[];

export type AppRoute = {
  to: string;
  labelKey: string;
  shortLabelKey?: string;
  icon: LucideIcon;
  section: "workspace" | "clinical" | "administration" | "evidence" | "research" | "governance" | "help";
  capability: Capability | readonly Capability[] | null;
  /** Só aparece quando o plano da organização inclui o módulo. */
  module?: Module;
  /** Só para a organização que opera a instalação. */
  operatorOnly?: boolean;
};

export const APP_ROUTES: readonly AppRoute[] = [
  { to: "/", labelKey: "nav.overview", shortLabelKey: "nav.overviewShort", icon: LayoutDashboard, section: "workspace", capability: "dashboard.view" },
  { to: "/schedule", labelKey: "nav.schedule", icon: CalendarDays, section: "clinical", capability: SCHEDULE_CAPABILITIES, module: "scheduling" },
  { to: "/patients", labelKey: "nav.patients", icon: Users, section: "clinical", capability: "patient.read", module: "records" },
  { to: "/patient-portal", labelKey: "nav.patientPortal", icon: Smartphone, section: "clinical", capability: PORTAL_CAPABILITIES, module: "portal" },
  { to: "/records", labelKey: "nav.records", icon: NotebookPen, section: "clinical", capability: "record.read", module: "records" },
  { to: "/medications", labelKey: "nav.medications", icon: Pill, section: "clinical", capability: "medication.read", module: "medication_safety" },
  { to: "/prescription-check", labelKey: "nav.prescriptionCheck", icon: ClipboardCheck, section: "clinical", capability: "prescription.check", module: "medication_safety" },
  { to: "/pharmacy", labelKey: "nav.pharmacy", icon: MessagesSquare, section: "clinical", capability: PHARMACY_CAPABILITIES, module: "pharmacy" },
  { to: "/clinical-imports", labelKey: "nav.reconciliation", icon: DatabaseZap, section: "clinical", capability: "reconciliation.review", module: "records" },
  { to: "/finance", labelKey: "nav.finance", icon: Wallet, section: "administration", capability: FINANCE_CAPABILITIES, module: "finance" },
  { to: "/stock", labelKey: "nav.stock", icon: Boxes, section: "administration", capability: STOCK_CAPABILITIES, module: "stock" },
  { to: "/protocols", labelKey: "nav.protocols", icon: Siren, section: "evidence", capability: "report.read", module: "medication_safety" },
  { to: "/reports", labelKey: "nav.reports", icon: FileText, section: "evidence", capability: "report.read", module: "records" },
  { to: "/evidence", labelKey: "nav.evidence", icon: BookOpenCheck, section: "evidence", capability: "evidence.read", module: "evidence" },
  { to: "/research", labelKey: "nav.research", icon: FlaskConical, section: "research", capability: "research.study.read", module: "research" },
  { to: "/audit", labelKey: "nav.audit", icon: FileClock, section: "governance", capability: "audit.read" },
  { to: "/settings/ai", labelKey: "nav.ai", icon: Settings, section: "governance", capability: "ai.status.view", module: "ai" },
  { to: "/users", labelKey: "nav.users", icon: ShieldCheck, section: "governance", capability: "user.manage" },
  { to: "/record-templates", labelKey: "nav.recordTemplates", icon: ListChecks, section: "governance", capability: "record_template.manage", module: "records" },
  { to: "/organization", labelKey: "nav.organization", icon: Building2, section: "governance", capability: "organization.manage" },
  { to: "/platform", labelKey: "nav.platform", icon: ServerCog, section: "governance", capability: "platform.manage", operatorOnly: true },
  { to: "/help", labelKey: "nav.help", icon: CircleHelp, section: "help", capability: null },
];

export const NAV_SECTION_KEYS = {
  workspace: "nav.sections.workspace",
  clinical: "nav.sections.clinical",
  administration: "nav.sections.administration",
  evidence: "nav.sections.evidence",
  research: "nav.sections.research",
  governance: "nav.sections.governance",
  help: "nav.sections.help",
} as const;

export function routeAllowed(
  route: Pick<AppRoute, "capability" | "module" | "operatorOnly">,
  canAny: (...capabilities: Capability[]) => boolean,
  organization: Organization | undefined,
) {
  return (
    organizationHas(route, organization) &&
    (route.capability === null || canAny(...[route.capability].flat()))
  );
}

/** Esconder é conveniência: quem recusa de verdade é o servidor. */
export function organizationHas(
  route: Pick<AppRoute, "module" | "operatorOnly">,
  organization: Organization | undefined,
) {
  return (
    (!route.module || Boolean(organization?.modules.includes(route.module))) &&
    (!route.operatorOnly || Boolean(organization?.operates_platform))
  );
}

export function findRoute(pathname: string) {
  return [...APP_ROUTES]
    .sort((left, right) => right.to.length - left.to.length)
    .find((route) => route.to === "/" ? pathname === "/" : pathname.startsWith(route.to));
}
