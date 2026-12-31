import { currentLocale } from "../i18n";

const digits = (currency: string) => new Intl.NumberFormat("en", { style: "currency", currency }).resolvedOptions().maximumFractionDigits ?? 2;

export function formatMoney(amount: number, currency: string) {
  return new Intl.NumberFormat(currentLocale(), { style: "currency", currency }).format(amount / 10 ** digits(currency));
}

/** Para preencher um campo: sem símbolo e sem separador de milhar. */
export function moneyText(amount: number, currency: string) {
  const places = digits(currency);
  return new Intl.NumberFormat(currentLocale(), { minimumFractionDigits: places, maximumFractionDigits: places, useGrouping: false }).format(amount / 10 ** places);
}

/**
 * Lê o que a pessoa digitou, na menor unidade da moeda. O separador é o do idioma da tela: em português
 * `1.50` não é um e cinquenta nem cento e cinquenta, é dúvida, e dúvida devolve `null`.
 */
export function parseMoney(text: string, currency: string): number | null {
  const places = digits(currency);
  const parts = new Intl.NumberFormat(currentLocale(), { useGrouping: true }).formatToParts(12345.6);
  const separator = (type: string) => `\\${parts.find((part) => part.type === type)!.value}`;
  const decimal = places ? `(?:${separator("decimal")}(\\d{1,${places}}))?` : "()";
  const found = new RegExp(`^(\\d+|\\d{1,3}(?:${separator("group")}\\d{3})+)${decimal}$`).exec(text.trim());
  if (!found) return null;
  const amount = Number(found[1].replace(/\D/g, "") + (found[2] ?? "").padEnd(places, "0"));
  return Number.isSafeInteger(amount) ? amount : null;
}
