"""DSatur-style greedy graph coloring. Colors are slots; the MaxHeap picks the next session."""

from models.session import Session
from models.slot import Slot
from models.slot import has_double_slots, slot_kinds
from structures.graph import Graph
from structures.hash_table import HashTable
from structures.max_heap import MaxHeap
from structures.queue import Queue
from scheduler.preferences import class_penalty


def group_slots(slot_list: list[Slot]) -> HashTable:
    """Make (shift, kind) -> ordered list of usable slots.

    Lectures use single slots, labs use double slots (or single slots when the
    timetable has no double slots). Within each list the
    slots are ordered by start time first, then by day. So "lowest-numbered
    slot" means Mon 09:00, Tue 09:00, ... Fri 09:00, then the next time of day.
    This spreads a section's sessions over different days instead of piling
    them all on Monday.
    """
    # Remember the order in which days first appear (Mon, Tue, ...).
    day_order = HashTable()
    for slot in slot_list:
        if not day_order.contains(slot.day):
            day_order.put(slot.day, len(day_order))

    groups = HashTable()
    has_doubles = has_double_slots(slot_list)
    for slot in slot_list:
        for kind in slot_kinds(slot, has_doubles):
            key = (slot.shift, kind)
            if not groups.contains(key):
                groups.put(key, [])
            groups.get(key).append(slot)
    if not has_doubles:
        _add_long_slots(slot_list, groups)
    for key in groups.keys():
        groups.get(key).sort(key=lambda s: (s.start, day_order.get(s.day)))
    return groups


def _add_long_slots(slot_list: list[Slot], groups: HashTable) -> None:
    """Add "start slots" for classes longer than one slot.

    A class of span 3 can start at any basic slot that is followed by two more
    slots on the same day with no gap (no lunch break in between). Its start slot
    covers those 3 basic slots. Stored under the key (shift, kind, 3).
    """
    rows = HashTable()  # (day, shift) -> basic slots in time order
    for slot in slot_list:
        if not rows.contains((slot.day, slot.shift)):
            rows.put((slot.day, slot.shift), [])
        rows.get((slot.day, slot.shift)).append(slot)
    for (day, shift), row in rows.items():
        row.sort(key=lambda s: s.start)
        for span in range(2, len(row) + 1):
            for i in range(len(row) - span + 1):
                window = row[i:i + span]
                joined = True
                for j in range(span - 1):
                    if window[j].end != window[j + 1].start:
                        joined = False
                if not joined:
                    continue
                covers = [s.slot_key for s in window]
                start_slot = Slot(f"{window[0].slot_key}x{span}", day, shift, window[0].start,
                                  window[-1].end, False, covers)
                for kind in ("lecture", "lab"):
                    key = (shift, kind, span)
                    if not groups.contains(key):
                        groups.put(key, [])
                    groups.get(key).append(start_slot)


def slot_options(slots_by_group: HashTable, session: Session) -> list[Slot]:
    """The start slots this session may use (right shift, kind, length, and not on an off day)."""
    if session.span == 1:
        options = slots_by_group.get((session.shift, session.kind), [])
    else:
        options = slots_by_group.get((session.shift, session.kind, session.span), [])
    if len(session.off_days) == 0:
        return options
    return [slot for slot in options if slot.day not in session.off_days]


def color_sessions(sessions: list[Session], graph: Graph, slot_list: list[Slot], penalty=None):
    """Assign a slot to every session so that no two neighbours share a slot.

    Returns (assignment, stuck):
      assignment: HashTable  session_id -> Slot
      stuck:      Queue of session ids that had no free slot

    priority = (saturation, degree). Saturation = number of DISTINCT slots
    already used by the session's neighbours. The most constrained session is
    coloured first, because it has the fewest choices left.

    Among the free slots, the one with the smallest soft-preference penalty wins
    (see scheduler/preferences.py). Ties go to the lowest-numbered slot. The penalty
    never makes a slot illegal, so it cannot create a clash.
    """
    if penalty is None:
        penalty = class_penalty
    slots_by_group = group_slots(slot_list)
    by_id = HashTable()
    for session in sessions:
        by_id.put(session.session_id, session)

    assignment = HashTable()
    stuck = Queue()
    used = HashTable()  # session_id -> set of slot_keys used by its neighbours
    heap = MaxHeap()
    for session in sessions:
        used.put(session.session_id, set())
        heap.push((0, graph.degree(session.session_id), session.session_id))

    done = HashTable()  # session_ids already coloured or stuck
    while not heap.is_empty():
        saturation, _, node = heap.pop()
        # Lazy deletion: ignore entries that are finished or out of date.
        if done.contains(node) or saturation != len(used.get(node)):
            continue
        done.put(node, True)

        session = by_id.get(node)
        allowed = slot_options(slots_by_group, session)
        # Neighbours that already have a slot (needed to judge the soft preferences).
        placed_neighbours = []
        for neighbour in graph.neighbors(node):
            if assignment.contains(neighbour):
                placed_neighbours.append((by_id.get(neighbour), assignment.get(neighbour)))

        chosen = None
        best_penalty = None
        for slot in allowed:  # every basic slot it covers must be free
            blocked = False
            for key in slot.keys():
                if key in used.get(node):
                    blocked = True
            if blocked:
                continue
            slot_penalty = penalty(session, slot, placed_neighbours)
            # "<" keeps the lowest-numbered slot when penalties are equal.
            if chosen is None or slot_penalty < best_penalty:
                chosen = slot
                best_penalty = slot_penalty
                if slot_penalty == (0,) * len(slot_penalty):
                    break  # cannot do better than zero penalty

        if chosen is None:
            stuck.enqueue(node)
            continue

        assignment.put(node, chosen)
        # Neighbours now have one more forbidden slot; push updated priorities.
        for neighbour in graph.neighbors(node):
            if done.contains(neighbour):
                continue
            forbidden = used.get(neighbour)
            before = len(forbidden)
            for key in chosen.keys():
                forbidden.add(key)
            if len(forbidden) > before:
                heap.push((len(forbidden), graph.degree(neighbour), neighbour))
    return assignment, stuck


def apply_assignment(sessions: list[Session], assignment: HashTable) -> None:
    """Copy the chosen slot onto each session (None if it was not placed)."""
    for session in sessions:
        session.slot = assignment.get(session.session_id)
