"""Even pacing: deliver a booking's goal evenly across its flight.

expected(now) = goal x (elapsed / flight length), flight measured in IST calendar days. A line
item is held back while delivered > expected (reason code `paced`). status() is the reporting flag:
`behind` once delivery is more than 20% under the expected figure.
"""

from datetime import date, datetime, time

BEHIND_BELOW = 0.8
AHEAD_ABOVE = 1.2
MIN_EXPECTED = 1.0  # below one expected impression there is nothing to judge


def expected(goal: int, flight_lo: date, flight_hi: date, now_ist: datetime) -> float:
    start = datetime.combine(flight_lo, time.min)
    end = datetime.combine(flight_hi, time.min)  # upper bound is exclusive
    span = (end - start).total_seconds()
    if span <= 0:
        return float(goal)
    frac = min(max((now_ist - start).total_seconds() / span, 0.0), 1.0)
    return goal * frac


def allowed(
    delivered: int, goal: int, flight_lo: date, flight_hi: date, now_ist: datetime, mode="even"
) -> bool:
    if mode != "even":
        return True
    return delivered <= expected(goal, flight_lo, flight_hi, now_ist)


def status(delivered: int, goal: int, flight_lo: date, flight_hi: date, now_ist: datetime) -> str:
    exp = expected(goal, flight_lo, flight_hi, now_ist)
    if exp < MIN_EXPECTED:
        return "on_track"
    if delivered < BEHIND_BELOW * exp:
        return "behind"
    if delivered > AHEAD_ABOVE * exp:
        return "ahead"
    return "on_track"
