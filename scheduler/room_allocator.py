"""Best-fit room allocation, one slot at a time."""

from models.room import Room
from models.session import Session
from scheduler.coloring import group_slots, slot_options
from scheduler.report import UnplacedItem
from structures.graph import Graph
from structures.hash_table import HashTable
from structures.queue import Queue


def _sorted_rooms_by_type(rooms: HashTable) -> HashTable:
    """type -> rooms ordered smallest capacity first (so the first fit is the best fit)."""
    result = HashTable()
    for room in rooms.values():
        if not result.contains(room.type):
            result.put(room.type, [])
        result.get(room.type).append(room)
    for room_type in result.keys():
        result.get(room_type).sort(key=lambda r: (r.capacity, r.room))
    return result


def _find_room(candidates: list[Room], slot, students: int, used: HashTable):
    """Smallest room that is free in EVERY basic slot of `slot` and has enough capacity, or None."""
    for room in candidates:
        if room.capacity < students:
            continue
        free = True
        for key in slot.keys():
            if used.contains((key, room.room)):
                free = False
        if free:
            return room
    return None


def _mark_used(used: HashTable, slot, room_name: str) -> None:
    """The room is busy in every basic slot of `slot`."""
    for key in slot.keys():
        used.put((key, room_name), True)


def allocate_rooms(sessions: list[Session], rooms: HashTable, graph: Graph,
                   slot_list: list) -> list[UnplacedItem]:
    """Give every placed session a room. Returns the sessions that could not get one.

    Each slot is handled on its own: biggest classes first, each takes the
    smallest free room that fits. A session with no room is retried ONCE in
    another slot (one with no neighbour clash and a free room). If that also
    fails it is reported as unplaced (reason no_room) and its slot is cleared.
    """
    rooms_by_type = _sorted_rooms_by_type(rooms)
    by_id = HashTable()
    by_slot = HashTable()  # slot_key -> sessions in that slot
    for session in sessions:
        by_id.put(session.session_id, session)
        session.room = None
        if session.slot is not None:
            if not by_slot.contains(session.slot.slot_key):
                by_slot.put(session.slot.slot_key, [])
            by_slot.get(session.slot.slot_key).append(session)

    used = HashTable()  # (slot_key, room name) -> True
    retry = Queue()  # sessions that found no room in their first slot
    failed_slot = HashTable()  # session_id -> slot_key that had no room

    for slot_key in by_slot.keys():
        group = by_slot.get(slot_key)
        group.sort(key=lambda s: -s.students)  # largest classes first
        for session in group:
            room = _find_room(rooms_by_type.get(session.kind, []), session.slot, session.students, used)
            if room is None:
                failed_slot.put(session.session_id, slot_key)
                session.slot = None  # take it out of the slot while it waits
                retry.enqueue(session)
            else:
                session.room = room.room
                _mark_used(used, session.slot, room.room)

    slots_by_group = group_slots(slot_list)
    unplaced: list[UnplacedItem] = []
    while not retry.is_empty():
        session = retry.dequeue()
        placed = False
        for slot in slot_options(slots_by_group, session):
            if slot.slot_key == failed_slot.get(session.session_id):
                continue  # this slot is excluded
            if _neighbour_in_slot(session, slot, graph, by_id):
                continue
            room = _find_room(rooms_by_type.get(session.kind, []), slot, session.students, used)
            if room is not None:
                session.slot = slot
                session.room = room.room
                _mark_used(used, slot, room.room)
                placed = True
                break
        if not placed:
            unplaced.append(UnplacedItem(session, "no_room"))
    return unplaced


def _neighbour_in_slot(session: Session, slot, graph: Graph, by_id: HashTable) -> bool:
    """True if any conflicting session already uses a basic slot covered by `slot`."""
    for neighbour_id in graph.neighbors(session.session_id):
        other = by_id.get(neighbour_id)
        if other.slot is not None and other.slot.overlaps(slot):
            return True
    return False
