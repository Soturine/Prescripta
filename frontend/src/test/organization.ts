import { MODULES, type Organization } from "../types/organization";

/** Organização fictícia com tudo ligado. */
export const testOrganization: Organization = {
  id: "demo",
  name: "Clínica Demo",
  kind: "multiprofessional",
  status: "active",
  access: "full",
  country: "BR",
  has_local_catalog: true,
  timezone: "America/Sao_Paulo",
  locale: "pt-BR",
  modules: [...MODULES],
  operates_platform: false,
};
