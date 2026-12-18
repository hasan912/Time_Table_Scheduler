"""Teacher model."""

from dataclasses import dataclass


@dataclass
class Teacher:
    """A teacher who can be shared by many sections."""

    teacher_id: str
    name: str
