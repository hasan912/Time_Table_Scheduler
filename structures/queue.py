"""Our own FIFO queue, built on a singly linked list."""


class _Node:
    """One link in the chain."""

    def __init__(self, value) -> None:
        self.value = value
        self.next: "_Node | None" = None


class Queue:
    """First in, first out. enqueue/dequeue are both O(1)."""

    def __init__(self) -> None:
        """Create an empty queue."""
        self._head: _Node | None = None  # front (next to leave)
        self._tail: _Node | None = None  # back (last to arrive)
        self._count = 0

    def enqueue(self, x) -> None:
        """Add x at the back."""
        node = _Node(x)
        if self._tail is None:
            self._head = node
        else:
            self._tail.next = node
        self._tail = node
        self._count += 1

    def dequeue(self):
        """Remove and return the front item. Raises IndexError if empty."""
        if self._head is None:
            raise IndexError("dequeue from empty queue")
        node = self._head
        self._head = node.next
        if self._head is None:
            self._tail = None
        self._count -= 1
        return node.value

    def peek(self):
        """Return the front item without removing it. Raises IndexError if empty."""
        if self._head is None:
            raise IndexError("peek at empty queue")
        return self._head.value

    def is_empty(self) -> bool:
        """True if nothing is queued."""
        return self._count == 0

    def __len__(self) -> int:
        """Number of queued items."""
        return self._count
