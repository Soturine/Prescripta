import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { KeyRound, Search, UserRound } from "lucide-react";
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";

import { APP_ROUTES, routeAllowed } from "../config/routes";
import { useAuth } from "../context/AuthContext";
import { fetchPatients } from "../services/api";
import { useSettled } from "../hooks/useSettled";
import { leavingIsGuarded } from "../hooks/useUnsavedWork";
import { plain } from "../utils/plain";
import Modal from "./ui/Modal";

const MOST_PATIENTS = 8;

/** Ctrl+K: vai direto a uma tela ou a um paciente. Oferece só o que o menu já ofereceria. */
export default function QuickOpen() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey || event.key.toLowerCase() !== "k") return;
      event.preventDefault();
      // Uma janela aberta pode ter trabalho pela metade.
      if (!document.querySelector("dialog[open]")) setOpen(true);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <button aria-keyshortcuts="Control+K Meta+K" aria-label={t("quickOpen.title")} className="icon-button" onClick={() => setOpen(true)} title={`${t("quickOpen.title")} (Ctrl+K)`} type="button">
        <Search aria-hidden="true" className="h-5 w-5" />
      </button>
      {open ? <Chooser onClose={() => setOpen(false)} /> : null}
    </>
  );
}

function Chooser({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation();
  const { can, canAny, user } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const listId = useId();
  const [text, setText] = useState("");
  const [position, setPosition] = useState(0);
  const field = useRef<HTMLInputElement>(null);
  // A janela, ao abrir, dá o foco ao botão de fechar.
  useEffect(() => field.current?.focus(), []);
  const allowed = APP_ROUTES.filter((route) => routeAllowed(route, canAny, user?.organization));
  const wanted = plain(text);
  const q = useSettled(text.trim(), 200);
  const findsPatients = can("patient.read") && allowed.some((route) => route.to === "/patients");
  const patients = useQuery({
    queryKey: ["patients", "quick", q], queryFn: () => fetchPatients({ q, page_size: MOST_PATIENTS }), staleTime: 20_000,
    placeholderData: keepPreviousData, enabled: findsPatients && q !== "",
  });
  const matches = (name: string) => plain(name).includes(wanted);
  const options = [
    ...allowed.map(({ to, labelKey, icon }) => ({ to, name: t(labelKey), icon })),
    { to: "/account/security", name: t("account.title"), icon: KeyRound },
  ].filter(({ name }) => matches(name));
  if (wanted) {
    // O servidor procura também por alergia e remédio. Aqui só interessa o nome.
    const found = (patients.data?.items ?? []).filter(({ name }) => matches(name));
    options.push(...found.map(({ id, name }) => ({ to: `/patients/${id}`, name, icon: UserRound })));
  }

  const choose = (to: string) => {
    onClose();
    if (to !== pathname && !leavingIsGuarded(to)) void navigate(to);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && options.length) {
      event.preventDefault();
      const next = (position + step + options.length) % options.length;
      setPosition(next);
      document.getElementById(`${listId}-${next}`)?.scrollIntoView?.({ block: "nearest" });
    }
    if (event.key === "Enter" && options[position]) choose(options[position].to);
  };

  return (
    <Modal onClose={onClose} open title={t("quickOpen.title")}>
      <div className="grid gap-3">
        <input
          aria-activedescendant={options.length ? `${listId}-${position}` : undefined}
          aria-controls={listId}
          aria-expanded
          aria-label={t("quickOpen.title")}
          autoComplete="off"
          className="field"
          onChange={(event) => { setText(event.target.value); setPosition(0); }}
          onKeyDown={onKeyDown}
          placeholder={t(findsPatients ? "quickOpen.screenOrPatient" : "quickOpen.screen")}
          ref={field}
          role="combobox"
          value={text}
        />
        <ul aria-label={t("quickOpen.results")} className="grid gap-1" id={listId} role="listbox">
          {options.map(({ to, name, icon: Icon }, index) => (
            <li
              aria-selected={index === position}
              className="flex min-h-11 cursor-pointer items-center gap-3 rounded-xl px-3 text-sm font-semibold aria-selected:bg-cyan-50 aria-selected:text-ocean"
              id={`${listId}-${index}`}
              key={to}
              onClick={() => choose(to)}
              onPointerMove={() => setPosition(index)}
              role="option"
            >
              <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />{name}
            </li>
          ))}
        </ul>
        {options.length || patients.isFetching ? null : <p className="text-sm text-slate-600" role="alert">{t("quickOpen.none")}</p>}
        {patients.isError ? <p className="field-error" role="alert">{t("quickOpen.noPatients")}</p> : null}
      </div>
    </Modal>
  );
}
