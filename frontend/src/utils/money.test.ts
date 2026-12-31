import { afterEach, describe, expect, it } from "vitest";

import i18n from "../i18n";
import { formatMoney, moneyText, parseMoney } from "./money";

afterEach(() => i18n.changeLanguage("pt-BR"));

describe("valores", () => {
  it.each([
    ["150", 15000], ["150,5", 15050], ["150,05", 15005], ["1.234,56", 123456], [" 0,01 ", 1], ["1234567,89", 123456789],
  ])("lê %s em português", (text, amount) => expect(parseMoney(text, "BRL")).toBe(amount));

  it.each(["", "1.50", "1,234", "1.23,4", "-5", "12.34.567", "R$ 5", "abc", "1,", "99999999999999999"])("não adivinha %s", (text) =>
    expect(parseMoney(text, "BRL")).toBeNull());

  it("segue o separador do idioma", async () => {
    await i18n.changeLanguage("en-US");
    expect(parseMoney("1,234.56", "BRL")).toBe(123456);
    expect(parseMoney("150,05", "BRL")).toBeNull();
  });

  it("não aceita centavos em moeda que não tem", () => {
    expect(parseMoney("15.000", "CLP")).toBe(15000);
    expect(parseMoney("15,5", "CLP")).toBeNull();
  });

  it("escreve e lê o mesmo valor", () => {
    for (const amount of [0, 1, 99, 100, 123456, 100000000]) expect(parseMoney(moneyText(amount, "BRL"), "BRL")).toBe(amount);
    expect(formatMoney(123456, "BRL")).toMatch(/R\$\s1\.234,56/);
    expect(formatMoney(-500, "EUR")).toContain("5,00");
  });
});
