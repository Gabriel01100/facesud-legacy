from datetime import date

from sqlalchemy import and_, or_

from app.identity.age import MINIMUM_AGE, TRANSITION_AGE, TRANSITION_MAXIMUM_PEER_AGE, age_policy_date, birthday_cutoff


def eligible_ages(left, right, *, today: date | None = None):
    """A symmetric SQL predicate over two private birth dates; missing dates deny access."""
    today = today or age_policy_date()
    minimum = birthday_cutoff(today, MINIMUM_AGE)
    transition = birthday_cutoff(today, TRANSITION_AGE)
    adult = birthday_cutoff(today, TRANSITION_AGE + 1)
    oldest_transition_peer = birthday_cutoff(today, TRANSITION_MAXIMUM_PEER_AGE + 1)

    return or_(
        and_(left > transition, left <= minimum, right > transition, right <= minimum),
        and_(left <= adult, right <= adult),
        and_(
            left <= transition,
            right <= transition,
            left > oldest_transition_peer,
            right > oldest_transition_peer,
        ),
    )
