import { describe, expect, it } from "vitest";

import { addDays, localTime, startOfWeek, weekdayOf, zonedInstant } from "./zonedTime";

const NY = "America/New_York";

describe("hora da unidade", () => {
  it("converte ida e volta em fusos e deslocamentos diferentes", () => {
    for (const zone of ["America/Sao_Paulo", NY, "Asia/Kathmandu", "Pacific/Kiritimati", "UTC"]) {
      for (const day of ["2027-01-04", "2027-07-05"]) {
        expect(localTime(zonedInstant(day, "09:30", zone), zone)).toEqual({ day, minutes: 570 });
      }
    }
    expect(zonedInstant("2027-01-04", "09:00", "America/Sao_Paulo")).toBe("2027-01-04T12:00:00.000Z");
  });

  it("escolhe a primeira ocorrência da hora repetida e pula a inexistente", () => {
    expect(zonedInstant("2027-11-07", "01:30", NY)).toBe("2027-11-07T05:30:00.000Z");
    expect(localTime(zonedInstant("2027-03-14", "02:30", NY), NY)).toEqual({ day: "2027-03-14", minutes: 210 });
  });

  it("atravessa mês e ano e começa a semana na segunda-feira", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(weekdayOf("2027-01-04")).toBe(0);
    expect(startOfWeek("2027-01-03")).toBe("2026-12-28");
  });
});
