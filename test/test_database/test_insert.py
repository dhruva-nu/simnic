import pytest

from database import SQL, Field, FieldType, Index, Table
from errors.db import ColumnTypeError, UniqueViolationError


def make_table(**extra) -> Table:
    return Table(
        table_name="users",
        columns=[
            Field(name="id", type=FieldType.INTEGER, auto_increment=True),
            Field(name="email", type=FieldType.VARCHAR, unique=True),
        ],
        **extra,
    )


@pytest.fixture
def db() -> SQL:
    db = SQL()
    db.add_table(make_table())
    return db


def ids(db: SQL) -> list[int]:
    return [r["id"] for r in db.tables["users"].rows]


def test_batch_advances_last_id_by_its_size(db):
    db.insert("users", *({"email": f"{i}@x.com"} for i in range(10)))
    assert ids(db) == list(range(1, 11))
    assert db.tables["users"].last_ids == {"id": 10}
    db.insert("users", {"email": "next@x.com"})
    assert ids(db)[-1] == 11


def test_explicit_id_moves_the_counter_only_upwards(db):
    db.insert("users", {"email": "a"}, {"id": 10, "email": "b"}, {"email": "c"}, {"id": 5, "email": "d"}, {"email": "e"})
    assert ids(db) == [1, 10, 11, 5, 12]


@pytest.mark.parametrize(
    ("bad", "error"),
    [({"email": "a"}, UniqueViolationError), ({"id": "x", "email": "b"}, ColumnTypeError)],
)
def test_rejected_batch_uses_no_ids(db, bad, error):
    with pytest.raises(error):
        db.insert("users", {"email": "a"}, bad)
    assert db.tables["users"].last_ids == {"id": 0}
    db.insert("users", {"email": "a"})
    assert ids(db) == [1]


def test_counter_starts_after_prefilled_rows():
    db = SQL()
    db.add_table(make_table(rows=[{"id": 7, "email": "a"}]))
    db.insert("users", {"email": "b"})
    assert ids(db) == [7, 8]


def test_tables_do_not_share_counters(db):
    db.insert("users", {"email": "a"})
    assert make_table().last_ids == {"id": 0}


def test_duplicate_is_rejected_within_a_batch_and_across_inserts(db):
    with pytest.raises(UniqueViolationError):
        db.insert("users", {"email": "a"}, {"email": "a"})
    db.insert("users", {"email": "a"})
    with pytest.raises(UniqueViolationError):
        db.insert("users", {"email": "a"})
    assert ids(db) == [1]


def test_rejected_batch_leaves_its_keys_free(db):
    with pytest.raises(ColumnTypeError):
        db.insert("users", {"id": 5, "email": "a"}, {"email": 123})
    db.insert("users", {"id": 5, "email": "a"})
    assert ids(db) == [5]


def test_null_never_counts_as_a_duplicate(db):
    db.insert("users", {"email": None}, {"email": None})
    db.insert("users", {"email": None})
    assert ids(db) == [1, 2, 3]


def test_prefilled_rows_count_as_used():
    db = SQL()
    db.add_table(make_table(rows=[{"id": 7, "email": "a"}]))
    with pytest.raises(UniqueViolationError):
        db.insert("users", {"email": "a"})


def test_composite_key_rejects_only_the_repeated_pair():
    db = SQL()
    columns = [Field(name=n, type=FieldType.INTEGER) for n in ("post_id", "tag_id")]
    db.add_table(Table(table_name="post_tags", columns=columns, primary_key=["post_id", "tag_id"]))
    db.insert("post_tags", {"post_id": 2, "tag_id": 2}, {"post_id": 2, "tag_id": 4})
    with pytest.raises(UniqueViolationError) as e:
        db.insert("post_tags", {"post_id": 2, "tag_id": 4})
    assert e.value.values == (2, 4)


@pytest.mark.parametrize(
    ("type_", "value", "same", "different"),
    [
        (FieldType.JSON, {"a": [1, {"b": 2}], "c": 3}, {"c": 3, "a": [1, {"b": 2}]}, {"a": [1, {"b": 9}], "c": 3}),
        (FieldType.JSON, [1, 2], [1, 2], [2, 1]),
        (FieldType.BLOB, bytearray(b"x"), b"x", b"y"),
    ],
)
def test_unhashable_values_are_compared_by_content(type_, value, same, different):
    db = SQL()
    columns = [Field(name="id", type=FieldType.INTEGER, auto_increment=True), Field(name="v", type=type_)]
    db.add_table(Table(table_name="t", columns=columns, indexes=[Index(name="uq_v", columns=["v"], unique=True)]))
    db.insert("t", {"v": value}, {"v": different})
    with pytest.raises(UniqueViolationError):
        db.insert("t", {"v": same})
