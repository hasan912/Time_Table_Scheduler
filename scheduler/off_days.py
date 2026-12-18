"""Random weekly off days for each class group (program + semester + shift)."""

import random

from models.session import Session
from models.slot import Slot


def working_days(slot_list: list[Slot]) -> list[str]:
    """Days that appear in the slots, in the order they first appear."""
    days = []
    for slot in slot_list:
        if slot.day not in days:
            days.append(slot.day)
    return days


def assign_off_days(sessions: list[Session], slot_list: list[Slot], seed: int = 42,
                    max_off: int = 2) -> dict:
    """Give every (program, semester, shift) group 0..max_off random off days (evening groups: 0..1).

    Every session of the group gets the same off days, so e.g. BSAI semester 3 morning
    might be free on Wed while BSCS semester 2 morning is free on Mon and Thu.
    The same seed always gives the same choice. Returns {(program, semester, shift): [days]}.
    """
    rng = random.Random(seed)
    days = working_days(slot_list)
    # Never take away so many days that fewer than 3 remain (or 1 in a very short week).
    limit = min(max_off, max(0, len(days) - 3))

    groups = []  # sorted so the same seed always gives the same answer
    for session in sessions:
        key = (session.program, session.semester, session.shift)
        if key not in groups:
            groups.append(key)
    groups.sort()

    chosen = {}
    for key in groups:
        # Evening has fewer hours per day, so it loses at most one day.
        count = rng.randint(0, min(limit, 1) if key[2] == "evening" else limit)
        chosen[key] = rng.sample(days, count)
    for session in sessions:
        session.off_days = tuple(chosen[(session.program, session.semester, session.shift)])
    return chosen
