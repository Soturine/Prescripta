import { useSyncExternalStore } from "react";

type InstallPrompt = Event & { prompt: () => Promise<unknown> };

let waiting: InstallPrompt | null = null;
const listeners = new Set<() => void>();
const change = (next: InstallPrompt | null) => {
  waiting = next;
  listeners.forEach((tell) => tell());
};

// O navegador avisa uma vez, às vezes antes de a tela existir. Sem aviso, não há o que oferecer.
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  change(event as InstallPrompt);
});
window.addEventListener("appinstalled", () => change(null));

const subscribe = (tell: () => void) => {
  listeners.add(tell);
  return () => listeners.delete(tell);
};

/** A ação de instalar, ou `null` quando o navegador não oferece ou já instalou. */
export function useInstall(): (() => void) | null {
  const prompt = useSyncExternalStore(subscribe, () => waiting);
  if (!prompt) return null;
  return () => {
    change(null);
    void prompt.prompt();
  };
}
