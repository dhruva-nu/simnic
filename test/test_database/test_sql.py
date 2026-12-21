from pydantic import ValidationError

from database.sql import SQL, Dialect, Field, FieldType, ForeignKey, Index, Table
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
