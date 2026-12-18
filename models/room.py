"""Room model."""

from dataclasses import dataclass


@dataclass
class Room:
    """A room. type is "lecture" or "lab"."""

    room: str
    type: str
    capacity: int
