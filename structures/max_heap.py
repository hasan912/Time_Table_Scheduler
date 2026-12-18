"""Our own max-heap stored in a list (no heapq)."""


class MaxHeap:
    """Binary max-heap. Items are (priority, tiebreak, value) tuples.

    Tuples compare left to right, so a bigger priority wins, then a bigger
    tiebreak. For the node at index i: parent = (i-1)//2, children = 2i+1, 2i+2.
    """

    def __init__(self) -> None:
        """Create an empty heap."""
        self._data: list[tuple] = []

    def push(self, item: tuple) -> None:
        """Add an item, then move it up until its parent is >= it."""
        self._data.append(item)
        i = len(self._data) - 1
        while i > 0:
            parent = (i - 1) // 2
            if self._data[i] > self._data[parent]:
                self._data[i], self._data[parent] = self._data[parent], self._data[i]
                i = parent
            else:
                break

    def pop(self):
        """Remove and return the largest item. Raises IndexError if empty."""
        if not self._data:
            raise IndexError("pop from empty heap")
        top = self._data[0]
        last = self._data.pop()
        if self._data:
            # Put the last item at the root, then sink it down.
            self._data[0] = last
            self._sift_down(0)
        return top

    def _sift_down(self, i: int) -> None:
        """Move item i down, swapping with its larger child, until the heap rule holds."""
        n = len(self._data)
        while True:
            left = 2 * i + 1
            right = 2 * i + 2
            largest = i
            if left < n and self._data[left] > self._data[largest]:
                largest = left
            if right < n and self._data[right] > self._data[largest]:
                largest = right
            if largest == i:
                return
            self._data[i], self._data[largest] = self._data[largest], self._data[i]
            i = largest

    def peek(self):
        """Return the largest item without removing it. Raises IndexError if empty."""
        if not self._data:
            raise IndexError("peek at empty heap")
        return self._data[0]

    def is_empty(self) -> bool:
        """True if the heap has no items."""
        return len(self._data) == 0

    def __len__(self) -> int:
        """Number of items."""
        return len(self._data)
