import i18n from "../i18n";
import { plain } from "./plain";

/** O catálogo guarda classe e via como a fonte escreveu. Só o nome na tela muda; o desconhecido aparece como veio. */
function named(group: "classNames" | "routeNames", value: string) {
  const key = `medicationsPage.${group}.${plain(value).replace(/[^a-z0-9]+/g, "_")}`;
  return i18n.exists(key) ? i18n.t(key) : value;
}

export const medicineClass = (value: string) => named("classNames", value);
export const medicineRoute = (value: string) => named("routeNames", value);
