from structures.hash_table import HashTable


def test_put_get_and_default():
    t = HashTable()
    t.put("a", 1)
    assert t.get("a") == 1
    assert t.get("zzz") is None
    assert t.get("zzz", 5) == 5


def test_duplicate_key_overwrites():
    t = HashTable()
    t.put("a", 1)
    t.put("a", 2)
    assert t.get("a") == 2
    assert len(t) == 1


def test_collisions_in_tiny_table():
    t = HashTable(size=1)  # everything collides into one chain
    for i in range(10):
        t.put(i, i * i)
    for i in range(10):
        assert t.get(i) == i * i


def test_rehash_keeps_everything():
    t = HashTable(size=5)
    for i in range(500):
        t.put("key" + str(i), i)
    assert len(t) == 500
    assert all(t.get("key" + str(i)) == i for i in range(500))


def test_remove():
    t = HashTable()
    t.put("a", 1)
    assert t.remove("a") is True
    assert t.remove("a") is False
    assert not t.contains("a")
    assert len(t) == 0


def test_keys_values_items_and_tuple_keys():
    t = HashTable()
    t.put(("sec", "BSDS-3A"), [1])
    t.put(("tch", "T1"), [2])
    assert sorted(t.values()) == [[1], [2]]
    assert len(t.keys()) == 2
    assert dict(t.items())[("tch", "T1")] == [2]
    assert t.contains(("sec", "BSDS-3A"))
