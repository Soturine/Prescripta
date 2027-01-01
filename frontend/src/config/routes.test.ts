import { describe, expect, it } from "vitest";
import { PROFESSIONAL_TEMPLATES } from "./professionalProfiles";
import { MODULES, type Organization } from "../types/organization";
import { APP_ROUTES, findRoute, routeAllowed } from "./routes";

const organization = { modules: [...MODULES], operates_platform: false } as unknown as Organization;

describe("metadados centrais da interface", () => {
  it("protege administração de usuários pela capacidade explícita", () => {
    const users = APP_ROUTES.find((route) => route.to === "/users");
    expect(users?.capability).toBe("user.manage");
  });

  it("leva cada papel a pelo menos uma área e nunca põe a recepção em tela clínica", () => {
    const areas = (role: keyof typeof PROFESSIONAL_TEMPLATES) => {
      const owned = PROFESSIONAL_TEMPLATES[role].capabilities;
      return APP_ROUTES.filter(
        (route) => route.capability && routeAllowed(route, (...wanted) => wanted.some((item) => owned.includes(item)), organization),
      ).map((route) => route.to);
    };
    for (const role of Object.keys(PROFESSIONAL_TEMPLATES) as (keyof typeof PROFESSIONAL_TEMPLATES)[]) {
      expect(areas(role), role).not.toHaveLength(0);
    }
    expect(areas("recepcao")).toEqual(["/schedule", "/patient-portal", "/finance"]);
  });

  it("o menu mostra a Farmácia a quem decide uma intervenção, como a rota permite", () => {
    const decides = (...wanted: string[]) => wanted.includes("pharmacy.intervention.decide");
    expect(routeAllowed(findRoute("/pharmacy")!, decides, organization)).toBe(true);
  });

  it("esconde o que o plano não inclui e reserva o console a quem opera a instalação", () => {
    const allowed = (to: string, current: Partial<Organization>) =>
      routeAllowed(findRoute(to)!, () => true, { ...organization, ...current });
    expect(allowed("/medications", {})).toBe(true);
    expect(allowed("/medications", { modules: ["records", "scheduling"] })).toBe(false);
    expect(allowed("/patients", { modules: ["records", "scheduling"] })).toBe(true);
    expect(allowed("/platform", {})).toBe(false);
    expect(allowed("/platform", { operates_platform: true })).toBe(true);
    expect(routeAllowed(findRoute("/patients")!, () => true, undefined)).toBe(false);
  });
});
