# ruff: noqa: F811 (fixtures importadas)
"""Séries: hora local constante, nada pulado em silêncio e exceção individual preservada."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from test_clinic_operations import (  # noqa: F401  (fixtures)
    NY,
    POSTGRES,
    SP,
    Clinic,
    _move_to_today,
    _race,
    busy_clinic,
    clinic,
)

from app.database.clinic_models import (
    ClinicAppointmentModel,
    ClinicReminderModel,
    ClinicSeriesModel,
)
from app.domain.clinic import series_dates
from app.domain.instant import as_utc


def test_a_series_keeps_the_local_hour_across_daylight_saving() -> None:
    dates = series_dates(date(2027, 3, 8), time(9), every_weeks=1, count=2, tz=NY)
    assert [(day, instant.hour) for day, instant in dates if instant] == [
        (date(2027, 3, 8), 14),
        (date(2027, 3, 15), 13),
    ]


def test_an_hour_that_does_not_exist_is_reported_instead_of_moved() -> None:
    dates = dict(series_dates(date(2027, 3, 7), time(2, 30), every_weeks=1, count=3, tz=NY))
    assert dates[date(2027, 3, 14)] is None
    assert dates[date(2027, 3, 21)].hour == 6
    # Hora repetida em novembro: vale a primeira, uma vez só.
    (_, first), (_, second) = series_dates(
        date(2027, 10, 31), time(1, 30), every_weeks=1, count=2, tz=NY
    )
    assert second - first == timedelta(days=7)


# API ------------------------------------------------------------------------------------------


def _plan(clinic: Clinic, hour: int = 9, **extra: Any) -> dict[str, Any]:
    return clinic.booking(hour) | {"every_weeks": 1, "count": 4} | extra


def _post(clinic: Clinic, path: str, payload: dict, *, who: str = "reception", key: str = ""):
    headers = clinic.headers[who] | ({"Idempotency-Key": key} if key else {})
    return clinic.client.post(f"/api/clinic/{path}", headers=headers, json=payload)


def _series(clinic: Clinic, *args: Any, **extra: Any) -> list[dict[str, Any]]:
    response = _post(clinic, "series", _plan(clinic, *args, **extra))
    assert response.status_code == 201, response.text
    return response.json()["appointments"]


def _local(appointment: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(appointment["starts_at"]).astimezone(SP).replace(tzinfo=None)


def _stored(db: Session) -> list[ClinicAppointmentModel]:
    db.expire_all()
    return list(
        db.scalars(select(ClinicAppointmentModel).order_by(ClinicAppointmentModel.series_position))
    )


def _wall(record: ClinicAppointmentModel) -> datetime:
    return as_utc(record.starts_at).astimezone(SP).replace(tzinfo=None)


def _day(clinic: Clinic, week: int) -> date:
    return clinic.day + timedelta(weeks=week)


def test_a_series_books_every_date_or_none(clinic: Clinic, db_session: Session) -> None:
    taken = clinic.book(9, patient_id=clinic.ids["second_patient"], starts_at=str(
        datetime.combine(_day(clinic, 2), time(9), tzinfo=SP).isoformat()
    ))
    assert taken.status_code == 201
    refused = _post(clinic, "series", _plan(clinic, reminder_opt_in=True))
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "series_conflict"
    assert refused.json()["detail"]["dates"] == [
        {"date": str(_day(clinic, 2)), "problem": "practitioner_busy"}
    ]
    assert db_session.scalar(select(func.count(ClinicAppointmentModel.id))) == 1
    assert db_session.scalar(select(func.count(ClinicSeriesModel.id))) == 0

    booked = _series(clinic, reminder_opt_in=True, skip_dates=[str(_day(clinic, 2))])
    assert [_local(item) for item in booked] == [
        datetime.combine(_day(clinic, week), time(9)) for week in (0, 1, 3)
    ]
    assert [item["series"]["position"] for item in booked] == [1, 2, 4]
    assert {(item["series"]["count"], item["series"]["every_weeks"]) for item in booked} == {(4, 1)}
    assert db_session.scalar(select(func.count(ClinicReminderModel.id))) == 4


def test_preview_names_each_problem_and_writes_nothing(
    clinic: Clinic, db_session: Session
) -> None:
    holiday = datetime.combine(_day(clinic, 1), time(0), tzinfo=SP)
    block = _post(
        clinic,
        "blocks",
        {
            "location_id": clinic.ids["location"],
            "kind": "holiday",
            "starts_at": holiday.isoformat(),
            "ends_at": (holiday + timedelta(days=1)).isoformat(),
        },
        who="admin",
    )
    assert block.status_code == 201
    preview = _post(clinic, "series/preview", _plan(clinic))
    assert preview.status_code == 200, preview.text
    assert [(item["date"], item["problem"]) for item in preview.json()] == [
        (str(_day(clinic, week)), "blocked" if week == 1 else None) for week in range(4)
    ]
    outside = _post(clinic, "series/preview", _plan(clinic, 15)).json()
    assert [item["problem"] for item in outside] == [
        "blocked" if week == 1 else "outside_availability" for week in range(4)
    ]
    assert db_session.scalar(select(func.count(ClinicAppointmentModel.id))) == 0


@pytest.mark.parametrize(
    "extra",
    [
        {"count": 1},
        {"count": 61},
        {"every_weeks": 0},
        # Três anos à frente: a agenda não promete tão longe.
        {"count": 40, "every_weeks": 4},
    ],
)
def test_series_size_is_bounded(clinic: Clinic, extra: dict[str, int]) -> None:
    assert _post(clinic, "series", _plan(clinic, **extra)).status_code == 422


def test_skipping_a_date_outside_the_series_is_refused(clinic: Clinic) -> None:
    wrong = _post(clinic, "series", _plan(clinic, skip_dates=[str(clinic.day + timedelta(days=1))]))
    assert (wrong.status_code, wrong.json()["detail"]["code"]) == (422, "unknown_date")
    everything = [str(_day(clinic, week)) for week in range(4)]
    none = _post(clinic, "series", _plan(clinic, skip_dates=everything))
    assert (none.status_code, none.json()["detail"]["code"]) == (422, "empty_series")


def test_replay_returns_the_same_series(clinic: Clinic, db_session: Session) -> None:
    first, again = (_post(clinic, "series", _plan(clinic), key="serie-0001") for _ in range(2))
    assert first.json() == again.json()
    assert db_session.scalar(select(func.count(ClinicAppointmentModel.id))) == 4
    other = _post(clinic, "series", _plan(clinic, 10), key="serie-0001")
    assert other.json()["detail"]["code"] == "idempotency_key_reused"
    # A mesma chave em uma marcação avulsa também é outro pedido.
    assert clinic.book(11, key="serie-0001").json()["detail"]["code"] == "idempotency_key_reused"


def _move(clinic: Clinic, appointment: dict, target: datetime, **extra: Any):
    return _post(
        clinic,
        f"appointments/{appointment['id']}/series/move",
        {
            "starts_at": target.replace(tzinfo=SP).isoformat(),
            "expected_version": appointment["version"],
            "reason_code": "patient_request",
        }
        | extra,
    )


def _move_alone(clinic: Clinic, appointment: dict, target: datetime):
    return _post(
        clinic,
        f"appointments/{appointment['id']}/reschedule",
        {
            "starts_at": target.replace(tzinfo=SP).isoformat(),
            "expected_version": appointment["version"],
            "reason_code": "patient_request",
        },
    )


def test_moving_the_rest_keeps_the_date_someone_changed_by_hand(
    clinic: Clinic, db_session: Session
) -> None:
    booked = _series(clinic)
    alone = _move_alone(clinic, booked[2], _local(booked[2]).replace(hour=11))
    assert alone.json()["series"]["detached"] is True
    moved = _move(clinic, booked[1], _local(booked[1]).replace(hour=10))
    assert moved.status_code == 200, moved.text
    assert moved.json() == {"changed": 2, "kept": [alone.json()["id"]]}
    hours = [_wall(record).hour for record in _stored(db_session)]
    assert hours == [9, 10, 11, 10]


def test_the_rest_follows_the_weekday_chosen_from_a_date_changed_by_hand(
    clinic: Clinic, db_session: Session
) -> None:
    for weekday in {(clinic.day.weekday() + days) % 7 for days in (2, 3)}:
        opened = _post(
            clinic,
            "availabilities",
            {
                "practitioner_id": clinic.ids["doctor"],
                "location_id": clinic.ids["location"],
                "weekday": weekday,
                "start_time": "08:00",
                "end_time": "12:00",
                "valid_from": str(datetime.now(SP).date()),
            },
            who="admin",
        )
        assert opened.status_code == 201, opened.text
    booked = _series(clinic)
    alone = _move_alone(clinic, booked[1], _local(booked[1]) + timedelta(days=2)).json()
    moved = _move(clinic, alone, _local(alone) + timedelta(days=1))
    assert moved.json() == {"changed": 3, "kept": []}, moved.text
    assert [_wall(record).date() for record in _stored(db_session)] == [
        _day(clinic, 0),
        *(_day(clinic, week) + timedelta(days=3) for week in (1, 2, 3)),
    ]


def test_a_place_taken_at_the_last_instant_refuses_the_move_by_name(
    concurrent_database, clinic: Clinic, db_session: Session
) -> None:
    """O banco recusa duas datas depois que a checagem do serviço já tinha passado."""

    booked = _series(clinic)
    ids = f"NEW.id IN ({booked[1]['id']}, {booked[2]['id']})"
    if POSTGRES:
        refusal = """CREATE FUNCTION refuse() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN
            RAISE EXCEPTION 'taken' USING ERRCODE = 'exclusion_violation'; END $$"""
        db_session.execute(text(refusal))
        action = f"FOR EACH ROW WHEN ({ids}) EXECUTE FUNCTION refuse()"
    else:
        action = f"WHEN {ids} BEGIN SELECT RAISE(ABORT, 'taken'); END"
    db_session.execute(text(f"CREATE TRIGGER taken BEFORE UPDATE ON clinic_appointments {action}"))
    db_session.commit()
    try:
        refused = _move(clinic, booked[0], _local(booked[0]).replace(hour=10))
    finally:
        place = " ON clinic_appointments" if POSTGRES else ""
        db_session.execute(text(f"DROP TRIGGER taken{place}"))
        if POSTGRES:
            db_session.execute(text("DROP FUNCTION refuse()"))
        db_session.commit()
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"]["dates"] == [
        {"date": str(_day(clinic, week)), "problem": "slot_taken"} for week in (1, 2)
    ]
    assert {_wall(record).hour for record in _stored(db_session)} == {9}


@pytest.mark.parametrize("weeks", [1, 2])
def test_a_series_can_slide_over_its_own_dates(
    clinic: Clinic, db_session: Session, weeks: int
) -> None:
    booked = _series(clinic)
    later = _move(clinic, booked[0], _local(booked[0]) + timedelta(weeks=weeks))
    assert later.json() == {"changed": 4, "kept": []}
    current = _stored(db_session)
    assert [_wall(record).date() for record in current] == [
        _day(clinic, week + weeks) for week in range(4)
    ]
    first = {"id": current[0].id, "version": current[0].version}
    earlier = _move(clinic, first, _wall(current[0]) - timedelta(weeks=weeks))
    assert earlier.json()["changed"] == 4
    assert [_wall(record).date() for record in _stored(db_session)] == [
        _day(clinic, week) for week in range(4)
    ]


def test_a_refused_move_changes_nothing_and_names_the_dates(
    concurrent_database, clinic: Clinic, db_session: Session
) -> None:
    booked = _series(clinic)
    clinic.book(9, patient_id=clinic.ids["second_patient"], starts_at=datetime.combine(
        _day(clinic, 3), time(11), tzinfo=SP
    ).isoformat())
    refused = _move(clinic, booked[0], _local(booked[0]).replace(hour=11))
    assert refused.status_code == 409
    assert refused.json()["detail"]["dates"] == [
        {"date": str(_day(clinic, 3)), "problem": "practitioner_busy"}
    ]
    kept = [record for record in _stored(db_session) if record.series_id]
    assert {(_wall(record).hour, record.version) for record in kept} == {(9, 1)}
    stale = _move(clinic, booked[0] | {"version": 9}, _local(booked[0]).replace(hour=10))
    assert stale.json()["detail"]["code"] == "stale_version"


def test_cancelling_the_rest_spares_what_already_happened(
    clinic: Clinic, db_session: Session
) -> None:
    booked = _series(clinic)
    _move_alone(clinic, booked[3], _local(booked[3]).replace(hour=11))
    _move_to_today(db_session, booked[1]["id"])
    arrived = clinic.act(booked[1], "check_in")
    assert arrived.status_code == 200, arrived.text
    path = f"appointments/{booked[0]['id']}/series/cancel"
    assert _post(clinic, path, {"expected_version": 1}).status_code == 422
    done = _post(clinic, path, {"expected_version": 1, "reason_code": "patient_request"})
    assert done.json() == {"changed": 3, "kept": [booked[1]["id"]]}
    assert [record.status for record in _stored(db_session)] == [
        "cancelled",
        "checked_in",
        "cancelled",
        "cancelled",
    ]
    # O horário liberado volta para a agenda.
    assert clinic.book(9, patient_id=clinic.ids["second_patient"]).status_code == 201


def test_a_single_booking_has_no_series_to_change(clinic: Clinic) -> None:
    single = clinic.book(9).json()
    assert single["series"] is None
    refused = _move(clinic, single, _local(single).replace(hour=10))
    assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "not_a_series")


def test_other_institutions_cannot_reach_a_series(clinic: Clinic) -> None:
    booked = _series(clinic)
    for path, payload in (
        ("series", _plan(clinic, 10)),
        ("series/preview", _plan(clinic, 10)),
        (
            f"appointments/{booked[0]['id']}/series/cancel",
            {"expected_version": 1, "reason_code": "other"},
        ),
    ):
        assert _post(clinic, path, payload, who="outsider").status_code == 404
        assert _post(clinic, path, payload, who="doctor").status_code == 403


@pytest.mark.skipif(not POSTGRES, reason="disputa real precisa do PostgreSQL")
def test_two_series_for_the_same_hours_never_mix(
    busy_clinic: Clinic, db_session: Session
) -> None:
    clinic = busy_clinic
    plans = [
        _plan(clinic, patient_id=clinic.ids[patient], resource_id=clinic.ids["room"],
              practitioner_id=clinic.ids[doctor])
        for patient, doctor in (("patient", "doctor"), ("second_patient", "other_doctor"))
    ]
    results = _race([lambda plan=plan: _post(clinic, "series", plan) for plan in plans])
    assert sorted(item.status_code for item in results) == [201, 409]
    assert db_session.scalar(select(func.count(ClinicAppointmentModel.id))) == 4
    assert db_session.scalar(select(func.count(ClinicSeriesModel.id))) == 1
