from structures.graph import Graph


def test_edges_are_undirected():
    g = Graph()
    g.add_edge(1, 2)
    assert 2 in g.neighbors(1) and 1 in g.neighbors(2)
    assert g.edge_count() == 1


def test_duplicate_edges_and_self_loops_ignored():
    g = Graph()
    g.add_edge(1, 2)
    g.add_edge(2, 1)
    g.add_edge(1, 2)
    g.add_edge(3, 3)
    assert g.edge_count() == 1
    assert g.degree(1) == 1
    assert g.neighbors(3) == []


def test_nodes_and_degree():
    g = Graph()
    g.add_node(5)
    g.add_edge(1, 2)
    g.add_edge(1, 3)
    assert sorted(g.nodes()) == [1, 2, 3, 5]
    assert g.degree(1) == 2
    assert g.degree(5) == 0
    assert g.degree(99) == 0
