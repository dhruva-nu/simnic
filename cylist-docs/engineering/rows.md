# Rows

This file covers putting data into tables with `db.insert`. Ask here for how to insert one or many rows, how defaults and auto-increment fill columns, what is checked and in what order, what happens when one row fails, and how to read the stored rows.

Related: engineering/tables.md, engineering/foreign-keys.md, engineering/query.md

## Index

1. Insert rows — the call, and that a failed call stores nothing
2. How a row is built — defaults, auto-increment and NULL checks
3. Checks on each row — type, length, unique and foreign key checks, in order
4. Read stored rows — where rows live and how to print or query them
5. Errors — every row error and its attributes

## Insert rows

```python
db.insert("users", {"name": "Asha"}, {"name": "Ben"})
```

`insert(table_name, row, *rows)` takes one or more dicts. Rows are checked one by one, and each later row also sees the earlier rows of the same call. If any row fails, none of the call is stored. An unknown table raises `TableNotFoundError`.

## How a row is built

Missing columns use `Field.default` (copied for each row). If a column is `auto_increment` and its value is `None`, it gets the highest stored value plus 1 (starting at 1). Then a `None` in a non-nullable or primary key column raises `NotNullViolationError`. A key that is not a column raises `UnknownColumnError`.

## Checks on each row

Run in this order:

1. Type: the value must match the column type (see tables). `ColumnTypeError` otherwise.
2. Length: a `VARCHAR` value longer than `length` raises `StringTooLongError`.
3. Unique: primary key, unique columns and unique indexes. `UniqueViolationError`. A group with `None` in it is skipped.
4. Foreign keys: each non-`None` value needs a parent row. `ForeignKeyViolationError`.

## Read stored rows

Rows are plain dicts in `table.rows`, in insert order. `db.tables.print_rows("users")` shows them as a grid. To filter, join or count, use `db.query("users")` (see query). A query copies the rows, so you cannot change stored data through it.

## Errors

All are `RowError` subclasses (a `DBError`) and keep `table`.

| Error | When | Extra attributes |
| --- | --- | --- |
| `UnknownColumnError` | A key is not a column. | `column` |
| `NotNullViolationError` | `None` in a NOT NULL or primary key column. | `column` |
| `ColumnTypeError` | Wrong Python type. | `column`, `expected`, `value` |
| `StringTooLongError` | `VARCHAR` too long. | `column`, `max_length`, `value` |
| `UniqueViolationError` | Repeated key. | `columns`, `values` |
| `ForeignKeyViolationError` | No parent row. | `column`, `ref_table`, `ref_column`, `value` |
