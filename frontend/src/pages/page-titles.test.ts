import { expect, it } from "vitest";

const pages = import.meta.glob<string>("./*.tsx", { query: "?raw", import: "default", eager: true });
// Abrem sem a moldura da equipe, que é quem leva o foco ao título.
const OUTSIDE = new Set(["./InvitationPage.tsx", "./Login.tsx", "./PublicBooking.tsx"]);

it("toda tela da equipe tem o título que recebe o foco ao abrir", () => {
  const titled = Object.entries(pages).filter(([name, source]) => source.includes("<h1") && !name.includes(".test.") && !OUTSIDE.has(name));
  expect(titled.length).toBeGreaterThan(3);
  const without = titled.filter(([, source]) => !/<h1[^>]*id="page-title"[^>]*tabIndex=\{-1\}/.test(source)).map(([name]) => name);
  expect(without).toEqual([]);
});
