import pytest
from structures.queue import Queue


def test_fifo_order():
    q = Queue()
    for x in [1, 2, 3]:
        q.enqueue(x)
    assert q.peek() == 1
    assert [q.dequeue(), q.dequeue(), q.dequeue()] == [1, 2, 3]
    assert q.is_empty()


def test_empty_errors():
    q = Queue()
    with pytest.raises(IndexError):
        q.dequeue()
    with pytest.raises(IndexError):
        q.peek()


def test_reuse_after_empty_and_len():
    q = Queue()
    q.enqueue("a")
    q.dequeue()
    q.enqueue("b")
    assert len(q) == 1
    assert q.dequeue() == "b"
