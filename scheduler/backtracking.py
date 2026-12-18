"""Bounded repair for sessions that greedy colouring could not place.

Idea: a stuck session S has no free slot because every slot holds at least one
neighbour of S (the "blockers"). If we can move all blockers of ONE slot to
other free slots, that slot becomes free for S. If one blocker cannot move, we
UNDO the moves already made (this undo is the backtracking) and try the next slot.
"""

from dataclasses import dataclass

from models.session import Session
from models.slot import Slot
from scheduler.coloring import group_slots, slot_options
from scheduler.report import UnplacedItem, classify_no_slot
from structures.graph import Graph
from structures.hash_table import HashTable
from structures.queue import Queue

MAX_ATTEMPTS = 1000  # default limit on blocker-move attempts, so we can never loop forever
MAX_BLOCKERS = 3  # only try a slot if at most this many neighbours sit in it
# Depth limit: a blocker may only move into a slot that is already FREE for it.
# We never move a blocker's blockers, so repairs are exactly one level deep.


@dataclass
class RepairResult:
    """What the repair did."""

    unplaced: list[UnplacedItem]  # sessions that are still without a slot
    repaired: int  # how many stuck sessions we managed to place
    attempts: int  # how many blocker moves we tried


def _neighbours_in_slot(node: int, slot: Slot, graph: Graph, assignment: HashTable) -> list[int]:
    """Neighbours of node that currently use any basic slot covered by `slot`."""
    found = []
    for other in graph.neighbors(node):
        placed = assignment.get(other)
        if placed is not None and placed.overlaps(slot):
            found.append(other)
    return found


def repair_stuck(sessions: list[Session], graph: Graph, assignment: HashTable, stuck: Queue,
                 slot_list: list[Slot], max_attempts: int = MAX_ATTEMPTS) -> RepairResult:
    """Try to place every stuck session. Changes `assignment` in place."""
    slots_by_group = group_slots(slot_list)
    by_id = HashTable()
    for session in sessions:
        by_id.put(session.session_id, session)

    unplaced: list[UnplacedItem] = []
    attempts = 0
    repaired = 0

    while not stuck.is_empty():
        node = stuck.dequeue()
        session = by_id.get(node)
        placed_it = False

        for slot in slot_options(slots_by_group, session):
            if attempts >= max_attempts:
                break
            blockers = _neighbours_in_slot(node, slot, graph, assignment)
            if len(blockers) > MAX_BLOCKERS:
                continue

            # Try to move every blocker out of `slot`; remember each move so we can undo it.
            moves: list[tuple] = []  # (blocker id, old slot)
            all_moved = True
            for blocker in blockers:
                new_slot, tried = _find_free_slot(blocker, slot, by_id, slots_by_group, graph, assignment)
                attempts += tried
                if new_slot is None:
                    all_moved = False
                    break
                moves.append((blocker, assignment.get(blocker)))
                assignment.put(blocker, new_slot)

            if all_moved:
                assignment.put(node, slot)
                placed_it = True
                repaired += 1
                break
            # Backtrack: put every blocker we moved back where it was.
            for blocker, old_slot in moves:
                assignment.put(blocker, old_slot)

        if not placed_it:
            unplaced.append(UnplacedItem(session, classify_no_slot(session, sessions, slot_list)))

    return RepairResult(unplaced, repaired, attempts)


def _find_free_slot(blocker: int, avoid: Slot, by_id: HashTable, slots_by_group: HashTable,
                    graph: Graph, assignment: HashTable):
    """Find another slot where `blocker` has no neighbour. Returns (slot or None, attempts used)."""
    session = by_id.get(blocker)
    tried = 0
    for slot in slot_options(slots_by_group, session):
        if slot.overlaps(avoid):
            continue
        tried += 1
        if len(_neighbours_in_slot(blocker, slot, graph, assignment)) == 0:
            return slot, tried
    return None, tried
