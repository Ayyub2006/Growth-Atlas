"""Guaranteed-week booking (Plan 4 section 8). The rules live in the database
(ads.take_booking_hold, ads.book_placement, migration 0037): an atomic 10-minute hold per
page x slot x lane x week, and an exclusion constraint on placements as the final arbiter.
This is the thin Python surface used by the admin pilot tools and tests."""

from datetime import date

import psycopg

from atlas_platform.ads.serving import today_ist


class BookingError(ValueError):
    """The request itself is invalid (bad weeks, not a Monday, ad not approved, ...)."""


class BookingConflict(BookingError):
    """The week is already held or booked by someone else."""


def take_hold(
    conn: psycopg.Connection, page: str, slot: str, lane: int, week: date, holder: str
) -> bool:
    """Hold one week for `holder` for 10 minutes (re-taking your own renews it)."""
    try:
        return conn.execute(
            "SELECT ads.take_booking_hold(%s, %s, %s::smallint, %s, %s)",
            (page, slot, lane, week, holder),
        ).fetchone()[0]
    except psycopg.errors.CheckViolation as exc:
        raise BookingError("the page, slot, lane or week is not valid") from exc


def release_hold(
    conn: psycopg.Connection, page: str, slot: str, lane: int, week: date, holder: str
) -> None:
    conn.execute(
        "SELECT ads.release_booking_hold(%s, %s, %s::smallint, %s, %s)",
        (page, slot, lane, week, holder),
    )


def book(
    conn: psycopg.Connection,
    ad_id: int,
    page: str,
    lane: int,
    start: date,
    weeks: int,
    holder: str,
) -> int:
    """Book `weeks` guaranteed weeks from the Monday `start`; returns the placement id. Raises
    BookingConflict when any week is taken and BookingError for invalid input (a start date before today, IST, included)."""
    if start < today_ist():
        raise BookingError("the start date is in the past")
    try:
        return conn.execute(
            "SELECT ads.book_placement(%s, %s, %s::smallint, %s, %s, %s)",
            (ad_id, page, lane, start, weeks, holder),
        ).fetchone()[0]
    except psycopg.errors.ExclusionViolation as exc:
        raise BookingConflict(_message(exc, "that week is already booked")) from exc
    except (psycopg.errors.RaiseException, psycopg.errors.CheckViolation) as exc:
        raise BookingError(_message(exc, "the booking is not valid")) from exc


def _message(exc: psycopg.Error, default: str) -> str:
    return (exc.diag.message_primary or default) if exc.diag else default
