"""Teacher workload: how much each teacher teaches, so overload is visible before and after scheduling."""

from dataclasses import dataclass

from structures.hash_table import HashTable


@dataclass
class TeacherLoad:
    """Teaching load of one teacher."""

    teacher_id: str
    name: str
    sessions: int  # weekly sessions
    hours: float  # weekly hours
    courses: int  # different courses taught
    sections: int  # different sections taught
    busiest_day: str  # day with the most hours ("" before scheduling)
    busiest_day_hours: float


def teacher_workload(sessions: list, teachers: HashTable) -> list[TeacherLoad]:
    """One TeacherLoad per teacher who has sessions, heaviest first.

    Weekly hours use session.hours. Day figures only count sessions that already have a slot.
    """
    stats = HashTable()  # teacher_id -> [sessions, hours, courses set, sections set, day -> hours]
    for session in sessions:
        if not stats.contains(session.teacher_id):
            stats.put(session.teacher_id, [0, 0.0, set(), set(), HashTable()])
        item = stats.get(session.teacher_id)
        item[0] += 1
        item[1] += session.hours
        item[2].add(session.course_id)
        item[3].add(session.section)
        if session.slot is not None:
            days = item[4]
            days.put(session.slot.day, days.get(session.slot.day, 0.0) + session.hours)

    result = []
    for teacher_id, item in stats.items():
        busiest, most = "", 0.0
        for day, hours in item[4].items():
            if hours > most:
                busiest, most = day, hours
        teacher = teachers.get(teacher_id)
        result.append(TeacherLoad(teacher_id, teacher.name if teacher else teacher_id, item[0], item[1],
                                  len(item[2]), len(item[3]), busiest, most))
    result.sort(key=lambda t: (-t.hours, t.teacher_id))
    return result
