import { describe, expect, it } from "vitest";
import { PROFESSIONAL_TEMPLATES } from "./professionalProfiles";
import { APP_ROUTES, routeAllowed } from "./routes";

describe("metadados centrais da interface", () => {
  it("protege administração de usuários pela capacidade explícita", () => {
    const users = APP_ROUTES.find((route) => route.to === "/users");
    expect(users?.capability).toBe("user.manage");
  });

  it("leva cada papel a pelo menos uma área e nunca põe a recepção em tela clínica", () => {
    const areas = (role: keyof typeof PROFESSIONAL_TEMPLATES) => {
      const owned = PROFESSIONAL_TEMPLATES[role].capabilities;
      return APP_ROUTES.filter(
        (route) => route.capability && routeAllowed(route, (...wanted) => wanted.some((item) => owned.includes(item))),
      ).map((route) => route.to);
    };
    for (const role of Object.keys(PROFESSIONAL_TEMPLATES) as (keyof typeof PROFESSIONAL_TEMPLATES)[]) {
      expect(areas(role), role).not.toHaveLength(0);
    }
    expect(areas("recepcao")).toEqual(["/schedule"]);
  });
});
