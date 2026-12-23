# Tables

This file covers how to define tables in the mock database and add them to `SQL`. Ask here for how to describe columns, types, primary keys, unique columns and indexes, how `add_table` checks a table, and how to print a table's layout.

Related: engineering/foreign-keys.md, engineering/rows.md

## Index

1. Create a database and add tables — `SQL`, `add_table`, and the checks it runs
2. Describe a table — the `Table`, `Field` and `Index` settings
3. Column types — the `FieldType` values and which Python values each accepts
4. Keys and unique rules — how the primary key, unique columns and unique indexes are decided
5. Print tables — how to show a table's layout or its rows
6. Errors — what is raised when a table is refused

## Create a database and add tables

```python
from database import SQL, Table, Field, FieldType

db = SQL()  # Postgres by default; Dialect.SQLITE and Dialect.MYSQL also exist
db.add_table(Table(
    table_name="users",
    columns=[
        Field(name="id", type=FieldType.INTEGER, nullable=False, auto_increment=True),
        Field(name="name", type=FieldType.VARCHAR, length=50),
    ],
))
```

`add_table(a, b, ...)` takes one or more tables and adds them together. It checks every name and foreign key first. If anything fails, nothing is added. Tables in the same call can point at each other, so order inside one call does not matter.

The dialect is stored but does not change behavior yet.

## Describe a table

| Setting | Meaning |
| --- | --- |
| `Table.table_name` | Name. Must be new. |
| `Table.columns` | At least one `Field`. Names must be different from each other. |
| `Table.primary_key` | Column name or list of names. Empty means the first column. |
| `Table.indexes` | List of `Index(name, columns, unique=False)`. |
| `Table.rows` | Stored rows. Filled by `insert`, not by you. |
| `Field.type` | A `FieldType`. |
| `Field.nullable` | Default `True`. |
| `Field.unique` | Default `False`. |
| `Field.default` | Used when an insert leaves the column out. Copied for each row. |
| `Field.auto_increment` | Fills the column with highest value plus 1 when it is left out or `None`. |
| `Field.length` | Max characters for `VARCHAR`. Default 255. |
| `Field.precision`, `Field.scale` | Shown for `DECIMAL` (default 10, 2). Not used to round or limit values. |
| `Field.references` | A `ForeignKey` (see foreign-keys). |

Bad table shapes (duplicate column names, a primary key or index column that does not exist, `length` of 0) raise `ValueError` from pydantic validation.

## Column types

| `FieldType` | Python values accepted |
| --- | --- |
| `INTEGER`, `BIGINT` | `int` |
| `FLOAT` | `int`, `float` |
| `DECIMAL` | `int`, `float`, `Decimal` |
| `BOOLEAN` | `bool` |
| `VARCHAR`, `TEXT` | `str` |
| `DATE` | `date` (not `datetime`) |
| `DATETIME` | `datetime` |
| `BLOB` | `bytes`, `bytearray` |
| `JSON` | `dict`, `list`, `str`, `int`, `float`, `bool` |
| `UUID` | `uuid.UUID` |

A `bool` is not accepted for an integer column.

## Keys and unique rules

Three things must not repeat: the primary key, any `unique=True` column, and any `unique=True` index. Each is checked as its own group. A group that has `None` in it is skipped, as in SQL. Primary key columns can never be `None`.

## Print tables

`print(table)` shows the layout (column, type, null, key, default, references, extra) and the indexes. `db.tables.print()` prints every table, or only the names you pass. `db.tables.print_rows()` prints stored rows, with long values cut to 40 characters. `render()` and `render_rows()` return the same text as a string. `print(db)` shows the dialect and all tables.

## Errors

`add_table` raises `TableExistsError` when a name is already used, either in the database or twice in one call. It raises `ReferencedTableNotFoundError` or `ReferencedColumnNotFoundError` for a bad foreign key. `db.tables.print("x")` raises `TableNotFoundError` for an unknown name. Both are `DBError` subclasses and keep the values as attributes (for example `table_name`).
