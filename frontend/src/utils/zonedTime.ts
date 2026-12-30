/*
 * A agenda mostra a hora da unidade, não a do computador de quem olha. Os dias são textos
 * "AAAA-MM-DD" no fuso da unidade; só na fronteira com a API viram instantes.
 */

export type LocalTime = { day: string; minutes: number };

const formatters = new Map<string, Intl.DateTimeFormat>();

function wallClock(instant: number, zone: string): number {
  let formatter = formatters.get(zone);
  if (!formatter) {
    formatter = new Intl.DateTimeFormat("en-CA", {
      timeZone: zone,
      hourCycle: "h23",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
    formatters.set(zone, formatter);
  }
  const parts = Object.fromEntries(
    formatter.formatToParts(instant).map((part) => [part.type, Number(part.value)]),
  );
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute);
}

export function localTime(instant: string | number | Date, zone: string): LocalTime {
  const wall = new Date(wallClock(new Date(instant).getTime(), zone));
  return {
    day: wall.toISOString().slice(0, 10),
    minutes: wall.getUTCHours() * 60 + wall.getUTCMinutes(),
  };
}

/**
 * Instante de uma hora local. Quando o relógio volta e a hora existe duas vezes, vale a primeira;
 * quando o relógio avança e ela não existe, vale o instante equivalente logo depois do salto.
 */
export function zonedInstant(day: string, time: string, zone: string): string {
  const wanted = Date.parse(`${day}T${time.slice(0, 5)}:00Z`);
  const hour = 3_600_000;
  const candidates = [-24, 24].map((shift) => {
    const probe = wanted + shift * hour;
    return wanted - (wallClock(probe, zone) - probe);
  });
  const exact = candidates.filter((candidate) => wallClock(candidate, zone) === wanted);
  return new Date(exact.length ? Math.min(...exact) : Math.max(...candidates)).toISOString();
}

export function addDays(day: string, amount: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + amount);
  return date.toISOString().slice(0, 10);
}

/** 0 é segunda-feira, como no servidor. */
export function weekdayOf(day: string): number {
  return (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7;
}

export function startOfWeek(day: string): string {
  return addDays(day, -weekdayOf(day));
}

export function formatDay(day: string, locale: string, options: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" }).format(new Date(`${day}T00:00:00Z`));
}

export function formatClock(instant: string, zone: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, { timeStyle: "short", timeZone: zone }).format(new Date(instant));
}

export function toMinutes(time: string): number {
  const [hours, minutes] = time.split(":").map(Number);
  return hours * 60 + minutes;
}
