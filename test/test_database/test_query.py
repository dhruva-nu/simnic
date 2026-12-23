from datetime import date
from decimal import Decimal

import pytest

from database import SQL, Field, FieldType, ForeignKey, Group, Table, this
from errors.db import AmbiguousColumnError, ColumnNotFoundError, TableNotFoundError


@pytest.fixture
def db() -> SQL:
    db = SQL()
    db.add_table(
        Table(
            table_name="users",
            columns=[
                Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
                Field(name="name", type=FieldType.VARCHAR, length=100),
                Field(name="is_active", type=FieldType.BOOLEAN, nullable=False, default=True),
            ],
        ),
        Table(
            table_name="posts",
            columns=[
                Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
                Field(name="user_id", type=FieldType.INTEGER, references=ForeignKey(table="users", column="id")),
                Field(name="title", type=FieldType.VARCHAR, length=200, nullable=False),
                Field(name="published_on", type=FieldType.DATE),
                Field(name="price", type=FieldType.DECIMAL),
            ],
        ),
        Table(
            table_name="comments",
            columns=[
                Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
                Field(name="parent_id", type=FieldType.INTEGER, references=ForeignKey(table="comments", column="id")),
                Field(name="body", type=FieldType.TEXT, nullable=False),
            ],
        ),
    )
    db.insert(
        "users",
        {"name": "Asha"},
        {"name": "Ben"},
        {"name": None, "is_active": False},
    )
    db.insert(
        "posts",
        {"user_id": 1, "title": "Hello", "published_on": date(2026, 1, 5), "price": Decimal("1.50")},
        {"user_id": 1, "title": "Mocking", "published_on": date(2026, 2, 1), "price": Decimal("2.50")},
        {"user_id": 2, "title": "Hike", "published_on": None, "price": None},
        {"user_id": None, "title": "Orphan", "published_on": date(2026, 3, 1), "price": Decimal("4.00")},
    )
    db.insert("comments", {"body": "root"}, {"parent_id": 1, "body": "reply"})
    return db


def test_where_select(db: SQL) -> None:
    names = db.query("users").where(lambda u: u["is_active"]).select("name").to_list()
    assert names == [{"name": "Asha"}, {"name": "Ben"}]


def test_select_rename_and_function(db: SQL) -> None:
    assert db.query("users").select(who="name").first() == {"who": "Asha"}
    assert db.query("users").select(lambda u: u["id"] * 10).to_list() == [10, 20, 30]


def test_query_is_lazy_and_reusable(db: SQL) -> None:
    active = db.query("users").where(lambda u: u["is_active"])
    assert active.count() == 2
    db.insert("users", {"name": "Chen"})
    assert active.count() == 3
    assert active.count() == 3  # running it again gives the same result


def test_results_are_copies(db: SQL) -> None:
    db.query("users").first()["name"] = "changed"
    assert db.tables["users"].rows[0]["name"] == "Asha"


def test_order_by_nulls_like_postgres(db: SQL) -> None:
    asc = db.query("posts").order_by("published_on").select("title").to_list()
    assert [r["title"] for r in asc] == ["Hello", "Mocking", "Orphan", "Hike"]
    desc = db.query("posts").order_by("published_on", desc=True).select("title").to_list()
    assert [r["title"] for r in desc] == ["Hike", "Orphan", "Mocking", "Hello"]


def test_then_by(db: SQL) -> None:
    rows = db.query("posts").order_by("user_id").then_by("title", desc=True).select("title").to_list()
    assert [r["title"] for r in rows] == ["Mocking", "Hello", "Hike", "Orphan"]
    with pytest.raises(ValueError):
        db.query("posts").where(lambda p: True).then_by("title")


def test_skip_take_distinct(db: SQL) -> None:
    assert db.query("posts").skip(1).take(2).select("id").to_list() == [{"id": 2}, {"id": 3}]
    assert db.query("posts").select("user_id").distinct().count() == 3
    with pytest.raises(ValueError):
        db.query("posts").take(-1)


def test_join_qualifies_columns(db: SQL) -> None:
    rows = (
        db.query("posts")
        .join("users", on=("user_id", "id"))
        .where(lambda r: r["users.name"] == "Asha")
        .select("title", author="users.name")
        .to_list()
    )
    assert rows == [{"title": "Hello", "author": "Asha"}, {"title": "Mocking", "author": "Asha"}]


def test_join_skips_null_keys_and_left_join_keeps_them(db: SQL) -> None:
    assert db.query("posts").join("users", on=("user_id", "id")).count() == 3
    orphan = db.query("posts").left_join("users", on=("user_id", "id")).single(lambda r: r["title"] == "Orphan")
    assert orphan["users.name"] is None


def test_join_with_predicate(db: SQL) -> None:
    rows = db.query("users").join("posts", on=lambda r: r["users.id"] == r["posts.user_id"]).count()
    assert rows == 3


def test_self_join_needs_alias(db: SQL) -> None:
    with pytest.raises(ValueError):
        db.query("comments").join("comments", on=("parent_id", "id"))
    reply = db.query("comments").join("comments", on=("parent_id", "id"), alias="parent").single()
    assert (reply["comments.body"], reply["parent.body"]) == ("reply", "root")


def test_group_by(db: SQL) -> None:
    groups = db.query("posts").group_by("user_id").to_list()
    assert [(g.key, len(g.rows)) for g in groups] == [(1, 2), (2, 1), (None, 1)]
    assert isinstance(groups[0], Group)
    counts = db.query("posts").group_by("user_id").select(lambda g: {"user_id": g.key, "n": len(g.rows)})
    assert counts.first() == {"user_id": 1, "n": 2}


def test_aggregates_skip_nulls(db: SQL) -> None:
    posts = db.query("posts")
    assert posts.sum("price") == Decimal("8.00")
    assert posts.min("price") == Decimal("1.50")
    assert posts.max("published_on") == date(2026, 3, 1)
    assert posts.average("price") == Decimal("8.00") / 3
    assert posts.where(lambda p: False).sum("price") is None


def test_terminals(db: SQL) -> None:
    users = db.query("users")
    assert users.any() and users.any(lambda u: u["name"] is None)
    assert not users.all(lambda u: u["is_active"])
    assert users.first_or_none(lambda u: u["name"] == "Zed") is None
    with pytest.raises(LookupError):
        users.first(lambda u: u["name"] == "Zed")
    with pytest.raises(ValueError):
        users.single()


def test_unknown_table_and_columns(db: SQL) -> None:
    with pytest.raises(TableNotFoundError):
        db.query("customers")
    with pytest.raises(TableNotFoundError):
        db.query("posts").join("customers", on=("user_id", "id"))
    with pytest.raises(ColumnNotFoundError) as exc:
        db.query("users").select("email")  # checked when the query is built
    assert exc.value.column == "email"
    with pytest.raises(ColumnNotFoundError):
        db.query("posts").join("users", on=("user_id", "uuid"))
    with pytest.raises(ColumnNotFoundError):
        db.query("users").where(lambda u: u["email"]).to_list()  # inside a lambda: checked when run


def test_ambiguous_column_after_join(db: SQL) -> None:
    joined = db.query("posts").join("users", on=("user_id", "id"))
    with pytest.raises(AmbiguousColumnError) as exc:
        joined.select("id")
    assert exc.value.candidates == ["posts.id", "users.id"]
    with pytest.raises(AmbiguousColumnError):
        joined.where(lambda r: r["id"] == 1).to_list()


def test_render(db: SQL) -> None:
    text = db.query("users").select("id", "name").render()
    assert text.startswith("3 rows\n")
    assert "NULL" in text
    assert "2 rows" in db.query("posts").group_by("published_on").where(lambda g: g.key is None or g.key.month < 2).render()


def test_attribute_access_reads_like_linq(db: SQL) -> None:
    names = db.query("users").where(lambda u: u.is_active and u.name.startswith("A")).select(lambda u: u.name)
    assert names.to_list() == ["Asha"]
    assert db.query("posts").order_by(lambda p: p.title).first().title == "Hello"


def test_attribute_access_after_join(db: SQL) -> None:
    joined = db.query("posts").join("users", on=lambda r: r.posts.user_id == r.users.id)
    row = joined.where(lambda r: r.users.name == "Ben").single()
    assert (row.title, row.users.name, row.posts.id) == ("Hike", "Ben", 3)
    with pytest.raises(AmbiguousColumnError):
        row.id
    with pytest.raises(ColumnNotFoundError):
        row.email


def test_attribute_access_is_read_only_and_copyable(db: SQL) -> None:
    import copy

    row = db.query("users").first()
    with pytest.raises(AttributeError):
        row.name = "changed"
    assert copy.deepcopy(row) == row


# --- this: queries without lambda ---


def test_this_where_select(db: SQL) -> None:
    assert db.query("users").where(this.is_active, this.name.startswith("A")).select(this.name).to_list() == ["Asha"]
    either = db.query("posts").where((this.user_id == 2) | (this.price > 3)).select(this.title)
    assert either.to_list() == ["Hike", "Orphan"]
    assert db.query("users").where(~this.is_active).count() == 1


def test_this_nulls_follow_sql(db: SQL) -> None:
    # Hike has a NULL price: it is neither > 2 nor NOT > 2.
    assert db.query("posts").where(this.price > 2).count() == 2
    assert db.query("posts").where(~(this.price > 2)).count() == 1
    assert db.query("users").where(this.name == None).count() == 1  # noqa: E711
    assert db.query("users").where(this.name.is_null()).count() == 1
    assert db.query("users").where(this.name.startswith("A")).count() == 1  # NULL name doesn't crash


def test_this_helpers(db: SQL) -> None:
    posts = db.query("posts")
    assert posts.where(this.user_id.isin([2, 3])).select(this.title).to_list() == ["Hike"]
    assert posts.where(this.title.like("H%")).count() == 2
    assert posts.where(this.title.contains("ock")).select(this.title).to_list() == ["Mocking"]
    assert posts.where(this.published_on.between(date(2026, 1, 1), date(2026, 2, 1))).count() == 2


def test_this_computed_columns_and_ordering(db: SQL) -> None:
    rows = (
        db.query("posts")
        .where(this.price.is_not_null())
        .order_by(this.price, desc=True)
        .select("title", doubled=this.price * 2, label="T: " + this.title)
        .to_list()
    )
    assert rows[0] == {"title": "Orphan", "doubled": Decimal("8.00"), "label": "T: Orphan"}


def test_this_in_joins(db: SQL) -> None:
    rows = (
        db.query("posts")
        .join("users", on=this.posts.user_id == this.users.id)
        .where(this.users.name == "Asha")
        .select(this.title)
    )
    assert rows.to_list() == ["Hello", "Mocking"]


def test_this_group_aggregates(db: SQL) -> None:
    per_user = (
        db.query("posts")
        .group_by("user_id")
        .select(user=this.key, posts=this.count(), priced=this.count(this.price.is_not_null()), spent=this.sum(this.price))
        .to_list()
    )
    assert per_user == [
        {"user": 1, "posts": 2, "priced": 2, "spent": Decimal("4.00")},
        {"user": 2, "posts": 1, "priced": 0, "spent": None},
        {"user": None, "posts": 1, "priced": 1, "spent": Decimal("4.00")},
    ]


def test_this_terminals(db: SQL) -> None:
    users = db.query("users")
    assert users.count(this.is_active) == 2
    assert users.first(this.name == "Ben").id == 2
    assert users.any(this.name.is_null()) and not users.all(this.is_active)
    assert db.query("posts").sum(this.price * 2) == Decimal("16.00")


def test_this_rejects_python_logic_it_cannot_record(db: SQL) -> None:
    with pytest.raises(TypeError, match="& | ~"):
        db.query("users").where(this.is_active and this.name == "Asha")
    with pytest.raises(TypeError):
        db.query("posts").where(1 < this.price < 3)
    with pytest.raises(TypeError, match="contains"):
        "A" in this.name  # noqa: B015


def test_this_unknown_column(db: SQL) -> None:
    with pytest.raises(ColumnNotFoundError):
        db.query("users").where(this.email == "x").to_list()
