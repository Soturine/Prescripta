import type { UserRole } from "../types/user";

/** Texto de cada atalho do painel em `actions.<chave>Title` e `actions.<chave>Description`. */
export const HOME_ACTIONS: Record<string, string> = {
  "/schedule": "schedule",
  "/prescription-check": "check",
  "/patients": "patients",
  "/records": "records",
  "/pharmacy": "pharmacy",
  "/clinical-imports": "reconcile",
  "/patient-portal": "portal",
  "/users": "team",
  "/organization": "organization",
  "/finance": "finance",
  "/stock": "stock",
  "/research": "research",
  "/evidence": "evidence",
  "/protocols": "protocols",
  "/reports": "reports",
  "/audit": "audit",
  "/settings/ai": "ai",
};

/** O que cada função faz primeiro. O resto segue a ordem acima; a permissão sempre decide o que aparece. */
const FIRST: Partial<Record<UserRole, string[]>> = {
  admin: ["/users", "/organization", "/finance", "/schedule", "/patient-portal", "/stock"],
  enfermagem: ["/patients", "/prescription-check", "/protocols"],
  farmaceutico: ["/pharmacy", "/prescription-check", "/clinical-imports"],
  psicologo: ["/schedule", "/records", "/patients"],
  auditor: ["/audit", "/reports", "/evidence"],
  pesquisador: ["/research", "/evidence"],
  clinical_safety_officer: ["/audit", "/protocols", "/evidence"],
};

export const HOME_ACTIONS_SHOWN = 6;

export const homeActions = (role: UserRole | undefined) => [...new Set([...(role && FIRST[role] ? FIRST[role] : []), ...Object.keys(HOME_ACTIONS)])];
