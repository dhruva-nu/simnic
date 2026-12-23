# Foreign keys

This file covers the links between tables. Ask here for how to point a column at another table, when a bad link is refused (adding a table, inserting a row), what the database does not do for you, and how links relate to joins.

Related: engineering/tables.md, engineering/rows.md, engineering/query.md

## Index

1. Declare a foreign key — how to point a column at another table's column
2. Checks when adding tables — which links are refused and when
3. Checks when inserting rows — how a value is matched, NULL, and self-links
4. What is not enforced — delete and update actions, and the link to joins
5. Errors — the foreign key errors and their attributes

## Declare a foreign key

```python
Field(name="user_id", type=FieldType.INTEGER, references=ForeignKey(table="users", column="id"))
```

The link lives on the column that holds the value (the child). `table` and `column` name the column it points at (the parent).

## Checks when adding tables

`add_table` checks each link after it knows all tables in the call. The parent table must exist, either already added or in the same call, and it must have that column. Otherwise `ReferencedTableNotFoundError` or `ReferencedColumnNotFoundError` is raised and no table from the call is added. A table can point at itself.

## Checks when inserting rows

On `insert`, each non-`None` link value must match a row in the parent column, or `ForeignKeyViolationError` is raised. A `None` value is allowed (as in SQL). Insert parents before children. A self-link also sees rows from the same insert call and the row being inserted, so a row may point at itself or at an earlier row in the same call. The parent column is not required to be unique.

## What is not enforced

`on_delete` and `on_update` are stored and shown when printing, but they do nothing: there is no delete or update yet. Links are also not needed for joins. `join` works on any two columns, so use a link to keep data valid and `join` to read it.

## Errors

All are `DBError` subclasses.

| Error | When | Attributes |
| --- | --- | --- |
| `ReferencedTableNotFoundError` | Adding a table whose link points to an unknown table. | `table`, `column`, `ref_table`, `ref_column` |
| `ReferencedColumnNotFoundError` | The parent table has no such column. | same |
| `ForeignKeyViolationError` | Inserting a value with no matching parent row. | `table`, `column`, `ref_table`, `ref_column`, `value` |

The first two share the base class `ForeignKeyError`.
