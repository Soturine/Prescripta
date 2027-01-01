import type { Capability, Profession, UserRole } from "../types/user";
import roleTemplates from "./roleTemplates.json";

/** Ponto de partida editável de cada conta, gerado do servidor (`tests/test_role_templates_parity.py`). */
export const PROFESSIONAL_TEMPLATES = roleTemplates as Record<
  UserRole,
  { profession: Profession; capabilities: Capability[]; optional: Capability[] }
>;
