import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { useAuth } from "../../context/AuthContext";
import { currentLocale } from "../../i18n";
import { fetchFinanceSettings } from "../../services/finance";
import { formatMoney, moneyText, parseMoney } from "../../utils/money";
import { formatDay, localTime } from "../../utils/zonedTime";

/** O livro da organização: a moeda dele e o dia de hoje onde ela fica, não no computador de quem olha. */
export function useBook() {
  const { can, user } = useAuth();
  const settings = useQuery({ queryKey: ["finance", "settings"], queryFn: fetchFinanceSettings });
  const [today] = useState(() => localTime(new Date(), user!.organization.timezone).day);
  const currency = settings.data?.currency ?? "BRL";
  return {
    settings: settings.data,
    failure: settings.error,
    currency,
    today,
    manages: can("finance.manage"),
    money: (amount: number) => formatMoney(amount, currency),
    text: (amount: number) => moneyText(amount, currency),
    parse: (text: string) => parseMoney(text, currency),
  };
}

export const day = (value: string) => formatDay(value, currentLocale(), { dateStyle: "short" });
