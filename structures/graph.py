"""Our own undirected graph (adjacency list stored in our HashTable)."""

from structures.hash_table import HashTable


class Graph:
    """Undirected graph with int nodes. Maps node -> list of neighbours."""

    def __init__(self) -> None:
        """Create an empty graph."""
        self._adj = HashTable()
        self._edges = 0

    def add_node(self, n: int) -> None:
        """Add a node (does nothing if it already exists)."""
        if not self._adj.contains(n):
            self._adj.put(n, [])

    def add_edge(self, a: int, b: int) -> None:
        """Connect a and b. Self-loops and duplicate edges are ignored."""
        if a == b:
            return
        self.add_node(a)
        self.add_node(b)
        if b in self._adj.get(a):
            return
        self._adj.get(a).append(b)
        self._adj.get(b).append(a)
        self._edges += 1

    def neighbors(self, n: int) -> list:
        """List of nodes connected to n (empty list if n is unknown)."""
        return self._adj.get(n, [])

    def degree(self, n: int) -> int:
        """Number of neighbours of n."""
        return len(self.neighbors(n))

    def nodes(self) -> list:
        """List of all nodes."""
        return self._adj.keys()

    def edge_count(self) -> int:
        """Number of distinct edges."""
        return self._edges
