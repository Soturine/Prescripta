import { useTranslation } from "react-i18next";

import { currentLocale } from "../../i18n";
import type { Appointment, ClinicLocation, ClinicSetup, Named } from "../../types/clinic";
import { formatClock, localTime, toMinutes, weekdayOf } from "../../utils/zonedTime";
import { useNow } from "./useNow";

const PIXELS_PER_MINUTE = 1.6;
const MIN_BLOCK_MINUTES = 15;
type Span = { from: number; to: number };

/** Uma coluna por profissional. Papel branco é horário de atendimento; hachura é bloqueio. */
export default function DayGrid({
  setup,
  location,
  practitioners,
  day,
  appointments,
  onSelect,
}: {
  setup: ClinicSetup;
  location: ClinicLocation;
  practitioners: Named[];
  day: string;
  appointments: Appointment[];
  onSelect: (appointment: Appointment) => void;
}) {
  const { t } = useTranslation();
  const locale = currentLocale();
  const zone = location.timezone;
  const now = localTime(useNow(), zone);

  // O que cruza a meia-noite aparece cortado no limite do dia.
  function clip(startsAt: string, endsAt: string): Span {
    const start = localTime(startsAt, zone);
    const end = localTime(endsAt, zone);
    return { from: start.day < day ? 0 : start.minutes, to: end.day > day ? 1440 : end.minutes };
  }

  function windowsOf(practitioner: Named): Span[] {
    return setup.availabilities
      .filter(
        (item) =>
          item.practitioner_id === practitioner.id &&
          item.location_id === location.id &&
          item.weekday === weekdayOf(day) &&
          item.valid_from <= day &&
          (!item.valid_until || item.valid_until >= day),
      )
      .map((item) => ({ from: toMinutes(item.start_time), to: toMinutes(item.end_time) }));
  }

  const booked = appointments.map((item) => ({ item, ...clip(item.starts_at, item.ends_at) }));
  const spans = [...practitioners.flatMap(windowsOf), ...booked];
  const from = Math.floor(Math.min(8 * 60, ...spans.map((span) => span.from)) / 60) * 60;
  const to = Math.ceil(Math.max(18 * 60, ...spans.map((span) => span.to)) / 60) * 60;
  const box = (span: Span) => ({
    top: (Math.max(span.from, from) - from) * PIXELS_PER_MINUTE,
    height: (Math.min(span.to, to) - Math.max(span.from, from)) * PIXELS_PER_MINUTE,
  });
  const height = (to - from) * PIXELS_PER_MINUTE;
  const hours = Array.from({ length: (to - from) / 60 + 1 }, (_, index) => from + index * 60);
  const showNow = now.day === day && now.minutes >= from && now.minutes <= to;

  return (
    <div aria-label={t("schedule.dayGrid")} className="day-grid" role="region" tabIndex={0}>
      <div aria-hidden="true" className="day-grid__axis">
        <div className="day-grid__head" />
        <div className="relative" style={{ height }}>
          {hours.map((minute) => (
            <span className="day-grid__hour tabular-number" key={minute} style={{ top: (minute - from) * PIXELS_PER_MINUTE }}>
              {String(minute / 60).padStart(2, "0")}:00
            </span>
          ))}
        </div>
      </div>
      {practitioners.map((practitioner) => {
        const blocks = setup.blocks
          .filter(
            (block) =>
              (block.practitioner_id === null || block.practitioner_id === practitioner.id) &&
              (block.location_id === null || block.location_id === location.id) &&
              localTime(block.starts_at, zone).day <= day &&
              localTime(block.ends_at, zone).day >= day,
          )
          .map((block) => ({ block, ...clip(block.starts_at, block.ends_at) }))
          .filter((block) => block.to > from && block.from < to);
        const own = booked.filter(({ item }) => item.practitioner.id === practitioner.id);
        return (
          <section aria-label={practitioner.name} className="day-grid__column" key={practitioner.id}>
            <h3 className="day-grid__head">{practitioner.name}</h3>
            <div className="day-grid__hours" style={{ height, backgroundSize: `100% ${60 * PIXELS_PER_MINUTE}px` }}>
              {windowsOf(practitioner).map((span) => (
                <div aria-hidden="true" className="day-grid__open" key={span.from} style={box(span)} />
              ))}
              {blocks.map(({ block, ...span }) => (
                <p className="day-grid__block" key={block.id} style={box(span)}>
                  <span>{t(`schedule.blockKinds.${block.kind}`)}</span>
                </p>
              ))}
              {showNow ? (
                <div aria-hidden="true" className="day-grid__now" style={{ top: (now.minutes - from) * PIXELS_PER_MINUTE }} />
              ) : null}
              <ol>
                {own.map(({ item, ...span }) => {
                  const position = box({ from: span.from, to: Math.max(span.to, span.from + MIN_BLOCK_MINUTES) });
                  // Duas linhas não cabem em um retorno curto: o detalhe segue na mesma linha.
                  const oneLine = span.to - span.from < 30;
                  return (
                    <li key={item.id}>
                      <button
                        className={`appointment-block ${oneLine ? "flex items-baseline gap-2" : ""}`}
                        data-status={item.status}
                        onClick={() => onSelect(item)}
                        style={position}
                        type="button"
                      >
                        <span className="block truncate">
                          <span className="tabular-number">{formatClock(item.starts_at, zone, locale)}</span>{" "}
                          <strong>{item.patient.name}</strong>
                        </span>
                        <span className="block min-w-0 truncate text-xs">
                          {t(`schedule.statuses.${item.status}`)}, {item.service.name}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ol>
            </div>
          </section>
        );
      })}
    </div>
  );
}
