import { createContext, useContext } from "react";
import { useTranslation } from "react-i18next";

import type { Me, Person, Scope } from "./types";

export type PortalSession = {
  me: Me;
  /** De quem são os dados na tela. Conta sem vínculo em vigor não tem ninguém. */
  person: Person | null;
  choose: (patientId: number) => void;
};

export const SessionContext = createContext<PortalSession | null>(null);

export function useSession(): PortalSession {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession fora do portal");
  return session;
}

/** Só dentro de uma tela que o menu já oferece para esta pessoa. */
export function usePerson(): Person {
  const { person } = useSession();
  if (!person) throw new Error("Tela aberta sem pessoa escolhida");
  return person;
}

/** O título diz de quem é a tela quando os dados são de outra pessoa. */
export function useTitle(title: string): string {
  const person = usePerson();
  const { t } = useTranslation();
  return person.relation === "self" ? title : t("portal.titleOf", { title, name: person.name });
}

export const allows = (person: Person | null, scope: Scope) => Boolean(person?.scopes.includes(scope));
