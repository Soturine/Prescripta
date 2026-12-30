import { useEffect, useState } from "react";

/** Relógio da tela: atualiza a cada meio minuto, o bastante para a linha do horário atual. */
export function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}
