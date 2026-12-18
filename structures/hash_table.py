"""Our own hash table (separate chaining). No built-in dict or hash() used."""


class HashTable:
    """Hash table where each bucket is a list of [key, value] pairs (a chain)."""

    def __init__(self, size: int = 101) -> None:
        """Create an empty table with `size` buckets."""
        self._size = size
        self._buckets: list[list[list]] = [[] for _ in range(size)]
        self._count = 0

    def _hash(self, key) -> int:
        """Turn a key (int, str or tuple of those) into a plain non-negative number."""
        if isinstance(key, int):
            return key if key >= 0 else -key
        if isinstance(key, str):
            # Polynomial rolling hash: h = h * 31 + ord(c)
            h = 0
            for ch in key:
                h = h * 31 + ord(ch)
            return h
        if isinstance(key, tuple):
            # Combine the hashes of the parts, e.g. ("sec", "BSDS-3A")
            h = 7
            for part in key:
                h = h * 31 + self._hash(part)
            return h
        raise TypeError("HashTable keys must be int, str or tuple")

    def _index(self, key) -> int:
        """Bucket number for a key."""
        return self._hash(key) % self._size

    def put(self, key, value) -> None:
        """Insert key/value; if the key exists, replace its value."""
        bucket = self._buckets[self._index(key)]
        for pair in bucket:
            if pair[0] == key:
                pair[1] = value
                return
        bucket.append([key, value])
        self._count += 1
        # Too crowded: more buckets keep chains short.
        if self._count / self._size > 0.75:
            self._rehash()

    def get(self, key, default=None):
        """Return the value for key, or `default` if missing."""
        for pair in self._buckets[self._index(key)]:
            if pair[0] == key:
                return pair[1]
        return default

    def contains(self, key) -> bool:
        """True if key is in the table."""
        for pair in self._buckets[self._index(key)]:
            if pair[0] == key:
                return True
        return False

    def remove(self, key) -> bool:
        """Delete key. Returns True if it existed, False otherwise."""
        bucket = self._buckets[self._index(key)]
        for i in range(len(bucket)):
            if bucket[i][0] == key:
                bucket.pop(i)
                self._count -= 1
                return True
        return False

    def _rehash(self) -> None:
        """Double the bucket count and re-insert every pair."""
        old_pairs = self.items()
        self._size = self._size * 2 + 1
        self._buckets = [[] for _ in range(self._size)]
        for key, value in old_pairs:
            self._buckets[self._index(key)].append([key, value])

    def keys(self) -> list:
        """List of all keys."""
        return [pair[0] for bucket in self._buckets for pair in bucket]

    def values(self) -> list:
        """List of all values."""
        return [pair[1] for bucket in self._buckets for pair in bucket]

    def items(self) -> list:
        """List of all (key, value) tuples."""
        return [(pair[0], pair[1]) for bucket in self._buckets for pair in bucket]

    def __len__(self) -> int:
        """Number of stored keys."""
        return self._count
