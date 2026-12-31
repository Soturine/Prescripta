import { useIsFetching, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import LanguageSelector from "../components/LanguageSelector";
import { decideTerm, fetchTerms, forget, logout, ME } from "./client";
import Screen, { Loaded, Problem } from "./Screen";
import type { Me, Term } from "./types";
import { onDate } from "./when";

const TERMS = ["account", "terms"];

function useDecision() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ term, accepted }: { term: Term; accepted: boolean }) => decideTerm(term.id, accepted),
    onSuccess: async (terms) => {
      client.setQueryData(TERMS, terms);
      await client.invalidateQueries({ queryKey: ME });
    },
    onError: () => client.invalidateQueries({ queryKey: TERMS }),
  });
}

function Text({ term }: { term: Term }) {
  const { t } = useTranslation();
  return (
    <>
      <p className="portal-meta">{t("portal.terms.purpose", { purpose: term.purpose })}</p>
      <p className="portal-text">{term.body}</p>
      <p className="portal-meta">{t("portal.terms.version", { version: term.version, date: onDate(term.published_at) })}</p>
    </>
  );
}

/** O aviso vem antes dos dados. Dizer que leu não é concordar com nada além de ter lido. */
export function PendingNotices({ me }: { me: Me }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const query = useQuery({ queryKey: TERMS, queryFn: fetchTerms });
  const decide = useDecision();
  const leave = useMutation({ mutationFn: logout, onSuccess: () => forget(client) });
  return (
    <main className="portal portal-entry">
      <div className="flex items-center justify-between gap-4"><p className="font-bold">{me.institution_name}</p><LanguageSelector compact /></div>
      <Loaded query={query}>
        {(terms) => {
          const [term] = terms.filter((item) => item.kind === "notice" && !item.accepted);
          if (!term) return <Rereading />;
          return (
            <Screen key={term.id} title={term.title}>
              <Text term={term} />
              <Problem error={decide.error} />
              <button className="btn-primary" disabled={decide.isPending} onClick={() => decide.mutate({ term, accepted: true })} type="button">
                {t("portal.terms.read")}
              </button>
              <button className="btn-secondary" disabled={leave.isPending} onClick={() => leave.mutate()} type="button">{t("portal.account.leave")}</button>
            </Screen>
          );
        }}
      </Loaded>
    </main>
  );
}

/** Tudo lido, mas a conta ainda diz que não: ela está sendo relida, ou a releitura falhou. */
function Rereading() {
  const { t } = useTranslation();
  const client = useQueryClient();
  const busy = useIsFetching({ queryKey: ME }) > 0;
  if (busy) return <p className="portal-wait" role="status">{t("common.loading")}</p>;
  return (
    <div className="grid justify-items-start gap-3">
      <p className="field-error" role="alert">{t("portal.errors.unknown")}</p>
      <button className="btn-secondary" onClick={() => void client.invalidateQueries({ queryKey: ME })} type="button">{t("portal.tryAgain")}</button>
    </div>
  );
}

export function TermsSection() {
  const { t } = useTranslation();
  const query = useQuery({ queryKey: TERMS, queryFn: fetchTerms });
  const decide = useDecision();
  return (
    <section>
      <h2>{t("portal.terms.title")}</h2>
      <Loaded query={query}>
        {(terms) => terms.length === 0 ? <p>{t("portal.terms.none")}</p> : (
          <ul className="portal-list">
            {terms.map((term) => (
              <li key={term.id}>
                <details>
                  <summary>
                    <strong>{term.title}</strong>
                    <span className="portal-meta">
                      {t(term.accepted === null ? "portal.terms.undecided" : `portal.terms.${term.kind}.${term.accepted ? "yes" : "no"}`, {
                        date: term.decided_at ? onDate(term.decided_at) : "",
                      })}
                    </span>
                  </summary>
                  <Text term={term} />
                </details>
                {term.kind === "consent" ? (
                  <div className="portal-actions">
                    {term.accepted !== true ? <button className="btn-primary" disabled={decide.isPending} onClick={() => decide.mutate({ term, accepted: true })} type="button">{t("portal.terms.accept")}</button> : null}
                    {term.accepted !== false ? <button className="btn-secondary" disabled={decide.isPending} onClick={() => decide.mutate({ term, accepted: false })} type="button">{t(term.accepted ? "portal.terms.withdraw" : "portal.terms.decline")}</button> : null}
                  </div>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      <Problem error={decide.error} />
    </section>
  );
}
