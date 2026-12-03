from datetime import UTC, date, datetime

MINIMUM_AGE = 12
TRANSITION_AGE = 17
TRANSITION_MAXIMUM_PEER_AGE = 31


def age_policy_date() -> date:
    return datetime.now(UTC).date()


def birthday_cutoff(today: date, years: int) -> date:
    """Latest birth date that has reached the specified age on this date."""
    year = today.year - years
    try:
        return today.replace(year=year)
    except ValueError:
        return today.replace(year=year, day=28)


def meets_minimum_age(birth_date: date, *, today: date | None = None) -> bool:
    return birth_date <= birthday_cutoff(today or age_policy_date(), MINIMUM_AGE)
