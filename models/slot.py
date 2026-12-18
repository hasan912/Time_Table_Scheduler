"""Slot model: one assignable time unit (a single slot or a double slot)."""

from dataclasses import dataclass, field


@dataclass
class Slot:
    """A time slot. A double slot (is_double=True) is two consecutive slots used as one."""

    slot_key: str  # unique, e.g. "Mon-S1" or "Mon-B1" for a double slot
    day: str
    shift: str  # "morning" | "evening"
    start: str
    end: str
    is_double: bool
    # Keys of the 1-hour slots this slot covers. Empty = just itself. A 3-hour class that
    # starts at 09:00 has covers ["Mon-S2", "Mon-S3", "Mon-S4"].
    covers: list = field(default_factory=list)

    def keys(self) -> list:
        """Keys of every basic slot this slot occupies (used for all clash checks)."""
        return self.covers if self.covers else [self.slot_key]

    def overlaps(self, other: "Slot") -> bool:
        """True if the two slots share at least one basic slot."""
        mine = self.keys()
        for key in other.keys():
            if key in mine:
                return True
        return False


def has_double_slots(slot_list: list) -> bool:
    """True if the timetable has any double (lab block) slot."""
    for slot in slot_list:
        if slot.is_double:
            return True
    return False


def slot_kinds(slot: Slot, has_doubles: bool) -> list[str]:
    """Which session kinds may use this slot.

    Block timetable (doubles exist): labs use double slots, lectures use single slots.
    Plain timetable (only single slots, e.g. all 1-hour slots): both kinds use single slots.
    """
    if slot.is_double:
        return ["lab"]
    if has_doubles:
        return ["lecture"]
    return ["lecture", "lab"]
