/**
 * Preferências deste aparelho. Só escolhas de uma lista fechada entram: texto digitado, nome e filtro que
 * esconde paciente nunca são lembrados, porque o aparelho pode ser de várias pessoas.
 */
type Choice = { "schedule-location": number; "schedule-view": "day" | "week" | "list" };

const key = (name: string) => `prescripta:${name}`;

export const remember = <Name extends keyof Choice>(name: Name, value: Choice[Name]) => window.localStorage.setItem(key(name), String(value));
/** Pode ser de uma clínica anterior: quem lê confere se ainda existe. */
export const remembered = (name: keyof Choice) => window.localStorage.getItem(key(name));
