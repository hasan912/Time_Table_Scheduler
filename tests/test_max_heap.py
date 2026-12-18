import pytest
from structures.max_heap import MaxHeap


def test_pops_in_descending_order():
    h = MaxHeap()
    for p in [3, 9, 1, 7, 5, 9, 2]:
        h.push((p, 0, "x"))
    out = []
    while not h.is_empty():
        out.append(h.pop()[0])
    assert out == [9, 9, 7, 5, 3, 2, 1]


def test_tiebreak_used_when_priority_equal():
    h = MaxHeap()
    h.push((2, 1, "low"))
    h.push((2, 5, "high"))
    assert h.pop()[2] == "high"


def test_peek_and_len():
    h = MaxHeap()
    h.push((1, 0, "a"))
    assert h.peek() == (1, 0, "a")
    assert len(h) == 1


def test_empty_errors():
    h = MaxHeap()
    with pytest.raises(IndexError):
        h.pop()
    with pytest.raises(IndexError):
        h.peek()


def test_lazy_deletion_pattern():
    # Node 1 is pushed twice; the stale (lower) entry must be skippable.
    h = MaxHeap()
    h.push((0, 4, 1))
    h.push((2, 4, 1))  # fresh entry with higher saturation
    current = {1: 2}
    first = h.pop()
    assert first[0] == current[first[2]]  # fresh one comes first
    stale = h.pop()
    assert stale[0] != current[stale[2]]  # caller can detect and skip it
