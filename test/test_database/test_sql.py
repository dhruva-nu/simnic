from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import ValidationError

from database import SQL, Dialect, Field, FieldType, ForeignKey, Index, Table
from errors.db import DBError


db = SQL()

print(db.dialect)
print(db.tables)


users = Table(
    table_name="users",
    columns=[
        Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
        Field(name="email", type=FieldType.VARCHAR, length=320, nullable=False, unique=True),
        Field(name="name", type=FieldType.VARCHAR, length=100),
        Field(name="is_active", type=FieldType.BOOLEAN, nullable=False, default=True),
        Field(name="created_at", type=FieldType.DATETIME, nullable=False),
    ],
    primary_key="id",
    indexes=[Index(name="idx_users_name", columns=["name"])],
)

posts = Table(
    table_name="posts",
    columns=[
        Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
        Field(
            name="user_id",
            type=FieldType.INTEGER,
            nullable=False,
            references=ForeignKey(table="users", column="id", on_delete="CASCADE"),
        ),
        Field(name="title", type=FieldType.VARCHAR, length=200, nullable=False),
        Field(name="body", type=FieldType.TEXT),
        Field(name="published_on", type=FieldType.DATE),
    ],
    indexes=[Index(name="idx_posts_user_published", columns=["user_id", "published_on"])],
)

# Threaded comments: parent_id points back at comments itself.
comments = Table(
    table_name="comments",
    columns=[
        Field(name="id", type=FieldType.BIGINT, nullable=False, auto_increment=True),
        Field(
            name="post_id",
            type=FieldType.INTEGER,
            nullable=False,
            references=ForeignKey(table="posts", column="id", on_delete="CASCADE"),
        ),
        Field(
            name="user_id",
            type=FieldType.INTEGER,
            references=ForeignKey(table="users", column="id", on_delete="SET NULL"),
        ),
        Field(
            name="parent_id",
            type=FieldType.BIGINT,
            references=ForeignKey(table="comments", column="id", on_delete="CASCADE"),
        ),
        Field(name="body", type=FieldType.TEXT, nullable=False),
    ],
)

tags = Table(
    table_name="tags",
    columns=[
        Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
        Field(name="slug", type=FieldType.VARCHAR, length=50, nullable=False, unique=True),
    ],
)

# Join table with a composite primary key.
post_tags = Table(
    table_name="post_tags",
    columns=[
        Field(
            name="post_id",
            type=FieldType.INTEGER,
            nullable=False,
            references=ForeignKey(table="posts", column="id", on_delete="CASCADE"),
        ),
        Field(
            name="tag_id",
            type=FieldType.INTEGER,
            nullable=False,
            references=ForeignKey(table="tags", column="id", on_delete="CASCADE"),
        ),
    ],
    primary_key=["post_id", "tag_id"],
)

products = Table(
    table_name="products",
    columns=[
        Field(name="id", type=FieldType.UUID, nullable=False),
        Field(name="sku", type=FieldType.VARCHAR, length=32, nullable=False),
        Field(name="name", type=FieldType.VARCHAR, length=150, nullable=False),
        Field(name="price", type=FieldType.DECIMAL, precision=12, scale=2, nullable=False, default=0),
        Field(name="weight_kg", type=FieldType.FLOAT),
        Field(name="attributes", type=FieldType.JSON, default={}),
        Field(name="thumbnail", type=FieldType.BLOB),
    ],
    indexes=[Index(name="uq_products_sku", columns=["sku"], unique=True)],
)

orders = Table(
    table_name="orders",
    columns=[
        Field(name="id", type=FieldType.BIGINT, nullable=False, auto_increment=True),
        Field(
            name="user_id",
            type=FieldType.INTEGER,
            nullable=False,
            references=ForeignKey(table="users", column="id", on_delete="RESTRICT", on_update="CASCADE"),
        ),
        Field(
            name="product_id",
            type=FieldType.UUID,
            nullable=False,
            references=ForeignKey(table="products", column="id"),
        ),
        Field(name="quantity", type=FieldType.INTEGER, nullable=False, default=1),
        Field(name="status", type=FieldType.VARCHAR, length=20, nullable=False, default="pending"),
        Field(name="placed_at", type=FieldType.DATETIME, nullable=False),
    ],
)

db.add_table(users, posts)
# Order inside one call doesn't matter: post_tags comes before tags here.
db.add_table(comments, post_tags, tags)
db.add_table(products, orders)

db.tables.print()

print("\n--- just orders and products ---")
db.tables.print("orders", "products")

print("\n--- whole database ---")
print(db)


# --- data ---
# id columns are auto_increment, so they're left out and numbered 1, 2, 3, ...

db.insert(
    "users",
    {"email": "asha@example.com", "name": "Asha Rao", "created_at": datetime(2026, 1, 4, 9, 15)},
    {"email": "ben@example.com", "name": "Ben Okafor", "created_at": datetime(2026, 2, 11, 18, 2)},
    {"email": "chen@example.com", "name": "Chen Wei", "created_at": datetime(2026, 3, 20, 7, 45)},
    {"email": "dana@example.com", "name": None, "is_active": False, "created_at": datetime(2026, 5, 1, 12, 0)},
    {"email": "eli@example.com", "name": "Eli Moreau", "created_at": datetime(2026, 6, 30, 22, 10)},
)

db.insert(
    "posts",
    {"user_id": 1, "title": "Hello, world", "body": "First post on the new blog.", "published_on": date(2026, 1, 5)},
    {"user_id": 1, "title": "Mocking databases in Python", "body": "Why simnic checks foreign keys on every insert.", "published_on": date(2026, 2, 1)},
    {"user_id": 2, "title": "Weekend hike", "body": "Twelve kilometres, three waterfalls.", "published_on": date(2026, 3, 8)},
    {"user_id": 3, "title": "Draft: indexing notes", "body": None},
)

db.insert(
    "comments",
    {"post_id": 1, "user_id": 2, "body": "Welcome!"},
    {"post_id": 1, "user_id": 1, "parent_id": 1, "body": "Thanks Ben!"},  # reply to comment 1, same insert
    {"post_id": 2, "user_id": 3, "body": "Great write-up, the FK part was useful."},
    {"post_id": 3, "user_id": None, "body": "Where was this?"},  # user deleted -> NULL
)

db.insert("tags", {"slug": "intro"}, {"slug": "python"}, {"slug": "outdoors"}, {"slug": "databases"})
db.insert(
    "post_tags",
    {"post_id": 1, "tag_id": 1},
    {"post_id": 2, "tag_id": 2},
    {"post_id": 2, "tag_id": 4},
    {"post_id": 3, "tag_id": 3},
)

keyboard = UUID("6f1c2a9e-0b7d-4e3a-9c51-2d8f4b6a1e01")
mug = UUID("a3e4b5c6-7d8e-4f90-a1b2-c3d4e5f60718")
lamp = UUID("0c9d8e7f-6a5b-4c3d-8e2f-1a0b9c8d7e6f")
db.insert(
    "products",
    {"id": keyboard, "sku": "KB-001", "name": "Mechanical keyboard", "price": Decimal("89.99"), "weight_kg": 0.95,
     "attributes": {"switches": "brown", "layout": "US"}},
    {"id": mug, "sku": "MUG-12", "name": "Enamel mug", "price": Decimal("14.50"), "weight_kg": 0.3},
    {"id": lamp, "sku": "LMP-7", "name": "Desk lamp", "price": Decimal("42.00"), "thumbnail": b"\x89PNG\r\n\x1a\n" + bytes(120)},
)

db.insert(
    "orders",
    {"user_id": 1, "product_id": keyboard, "placed_at": datetime(2026, 7, 2, 10, 30), "status": "shipped"},
    {"user_id": 2, "product_id": mug, "quantity": 4, "placed_at": datetime(2026, 7, 3, 16, 5)},
    {"user_id": 2, "product_id": lamp, "placed_at": datetime(2026, 7, 3, 16, 6), "status": "cancelled"},
    {"user_id": 5, "product_id": mug, "quantity": 2, "placed_at": datetime(2026, 8, 14, 9, 0)},
)

print("\n--- data ---")
db.tables.print_rows()

print("\n--- just users ---")
db.tables.print_rows("users")


print("\n--- errors ---")

# Errors the mock DB raises (custom, all DBError).
bad_calls = {
    "duplicate table": lambda: db.add_table(users),
    "unknown FK table": lambda: db.add_table(
        Table(
            table_name="invoices",
            columns=[
                Field(name="id", type=FieldType.INTEGER),
                Field(name="customer_id", type=FieldType.INTEGER, references=ForeignKey(table="customers", column="id")),
            ],
        )
    ),
    "unknown FK column": lambda: db.add_table(
        Table(
            table_name="likes",
            columns=[
                Field(name="id", type=FieldType.INTEGER),
                Field(name="user_id", type=FieldType.INTEGER, references=ForeignKey(table="users", column="uuid")),
            ],
        )
    ),
    "print unknown table": lambda: db.tables.print("user"),
    "insert into unknown table": lambda: db.insert("customers", {"id": 1}),
    "unknown column": lambda: db.insert("users", {"email": "x@example.com", "age": 30, "created_at": datetime.now()}),
    "missing NOT NULL": lambda: db.insert("users", {"email": "x@example.com"}),
    "wrong type": lambda: db.insert("posts", {"user_id": "1", "title": "Typed?"}),
    "string too long": lambda: db.insert("tags", {"slug": "x" * 51}),
    "duplicate unique email": lambda: db.insert("users", {"email": "asha@example.com", "created_at": datetime.now()}),
    "duplicate composite PK": lambda: db.insert("post_tags", {"post_id": 1, "tag_id": 1}),
    "duplicate unique index": lambda: db.insert("products", {"id": UUID(int=1), "sku": "KB-001", "name": "Clone"}),
    "FK row missing": lambda: db.insert("posts", {"user_id": 99, "title": "Ghost post"}),
    # The second row fails, so the first isn't inserted either.
    "all-or-nothing": lambda: db.insert("tags", {"slug": "kept?"}, {"slug": "intro"}),
}
for label, call in bad_calls.items():
    try:
        call()
        print(f"{label}: no error?!")
    except DBError as e:
        print(f"{label}: {type(e).__name__}: {e}")

# Errors from simnic's own validation (built-in, surfaced by pydantic as ValidationError).
try:
    Table(
        table_name="broken",
        columns=[Field(name="id", type=FieldType.INTEGER), Field(name="id", type=FieldType.TEXT)],
    )
except ValidationError as e:
    print(f"duplicate column: ValidationError: {e.errors()[0]['msg']}")

try:
    Table(table_name="broken", columns=[Field(name="id", type=FieldType.INTEGER)], primary_key="uuid")
except ValidationError as e:
    print(f"bad primary key: ValidationError: {e.errors()[0]['msg']}")

print("\ntables after errors:", list(db.tables))
print("row counts after errors:", {name: len(t.rows) for name, t in db.tables.items()})
