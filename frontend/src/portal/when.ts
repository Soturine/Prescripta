import i18n, { currentLocale } from "../i18n";
import { formatClock, formatDay, localTime } from "../utils/zonedTime";

const capital = (text: string) => text.charAt(0).toLocaleUpperCase(currentLocale()) + text.slice(1);

/** A hora é sempre a do lugar do atendimento, não a do telefone. */
export const longDay = (instant: string, zone: string) =>
  capital(formatDay(localTime(instant, zone).day, currentLocale(), { weekday: "long", day: "numeric", month: "long" }));
export const clock = (instant: string, zone: string) => formatClock(instant, zone, currentLocale());
export const dayAndTime = (instant: string, zone: string) => i18n.t("publicBooking.when", { day: longDay(instant, zone), time: clock(instant, zone) });

/** O prazo é gravado como o começo do dia seguinte: o último dia que vale é o anterior. */
export const lastDay = (end: string, zone: string) => onDay(localTime(Date.parse(end) - 1000, zone).day);

/** Datas do próprio portal, sem lugar associado. */
export const onDate = (instant: string) => new Intl.DateTimeFormat(currentLocale(), { dateStyle: "long" }).format(new Date(instant));
export const onDay = (day: string) => formatDay(day, currentLocale(), { dateStyle: "long" });
