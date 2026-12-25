# Query

This file covers how to read rows from the mock database with `db.query(...)`. Ask here for how to filter, pick columns, join tables, sort, group, count, or use `this` in a condition. Also covers NULL handling and the errors a query raises.

Related: engineering/tables.md, engineering/rows.md, engineering/foreign-keys.md

## Index

1. Start and run a query — what `db.query` returns, when it runs, and that stored rows are never changed
2. Build a query — every method that filters, picks, joins, sorts, pages or groups rows
3. Read the result — how to get rows, one row, a count, or a sum
4. Write conditions with this — how `this` works and what to use instead of `and`, `or`, `not`, `in`
5. NULL rules — what a condition does when a value is None
6. Join tables — join on a column pair or a function, and how joined column names work
7. Group and count — group_by and the count, sum, min, max, average helpers
8. Errors — which errors a query raises and when
9. Limits — what a query cannot do

## Start and run a query

`db.query("users")` returns a `Query`. Every method on it returns a new `Query`. Nothing runs until you read the result (`to_list()`, `first()`, a `for` loop). Each run copies the rows, so a query never changes stored data.

```python
from database import this

db.query("users").where(this.age > 18).select("id", "name").to_list()
```

## Build a query

A key is a column name (`"age"`) or an expression (`this.age % 10`).

| Method | What it does |
| --- | --- |
| `where(*conds)` | Keep rows where all conditions are true. |
| `select("a", "b")` | Keep only these columns. |
| `select(total=this.price * this.qty)` | Add a named, computed column. |
| `select(expr)` | Replace each row with the value of one expression. |
| `join`, `left_join` | Join another table (section 6). |
| `order_by(key, desc=False)` | Sort. `None` goes last. |
| `then_by(key, desc=False)` | Tie-break. Must come right after `order_by` or `then_by`. |
| `skip(n)`, `take(n)` | Drop or limit rows. `n` is an int, 0 or more. |
| `distinct()` | Remove duplicate rows. |
| `group_by(*keys)` | Make groups (section 7). |

## Read the result

| Method | Result |
| --- | --- |
| `to_list()`, `for r in q` | All rows. |
| `first(pred=None)` | First row. `LookupError` if none. |
| `first_or_none(pred=None)` | First row, or `None`. |
| `single(pred=None)` | The only row. `LookupError` if none, `ValueError` if more than one. |
| `count(pred=None)`, `any(pred=None)`, `all(pred)` | A count, or yes/no. |
| `sum`, `min`, `max`, `average` | Over a column or expression. `None` values are skipped. Empty gives `None`. |
| `render()`, `print()` | A text table. |

## Write conditions with this

`this` stands for the current row. `this.age > 18` records the test and runs it on each row. A plain function also works: `where(lambda r: r.age > 18)`.

Python cannot change how `and`, `or`, `not` and `in` work, so use these. Using the Python words on `this` raises `TypeError`.

| Python | Use |
| --- | --- |
| `a and b` | `(a) & (b)`, with brackets |
| `a or b` | `(a) \| (b)` |
| `not a` | `~a` |
| `x in [1, 2]` | `this.x.isin([1, 2])` |
| `"a" in x` | `this.x.contains("a")` |
| `1 < x < 5` | `this.x.between(1, 5)` |

More helpers: `is_null()`, `is_not_null()`, `like("A%")` (`%` is any text, `_` is one character).

## NULL rules

These match SQL. `<`, `>`, `+`, `-`, method calls and `~` on `None` give `None`, and `where` drops those rows. `==` and `!=` are plain Python, so `this.name == None` finds NULL rows.

## Join tables

`on` is a pair of columns, `("id", "user_id")` (left column, right column), or a function that gets the joined row. `left_join` keeps left rows with no match and sets the right columns to `None`.

```python
db.query("users").join("posts", on=("id", "user_id")).select("users.name", "posts.title")
```

After a join, columns are named `table.column`. The short name (`title`) works if only one table has it. A table can appear only once in a query, so joining it twice (or to itself) raises `ValueError`. `r.users.name` and `r["users.name"]` both work.

## Group and count

`group_by` makes `Group` objects with `key` and `rows`. Inside `select`, use `this.count()`, `this.sum(...)`, `this.min(...)`, `this.max(...)`, `this.average(...)`. Aggregates skip `None`, and give `None` if nothing is left. Grouping by several columns makes `key` a tuple.

```python
db.query("orders").group_by("user_id").select(
    user=this.key, orders=this.count(), spent=this.sum(this.price * this.qty)
).to_list()
```

## Errors

Raised by the mock database (`errors/db/query.py`): `TableNotFoundError` for an unknown table, `ColumnNotFoundError` for an unknown column, `AmbiguousColumnError` when a short name matches columns in several joined tables. Column names are checked when the query is built, if the columns are still known. Bad arguments (no conditions, negative `skip`, repeated output name, misplaced `then_by`) raise `TypeError` or `ValueError`.

## Limits

After `select(expr)` or `group_by`, the columns are no longer known, so names are checked only when the query runs. A column named like a dict method (`items`, `values`, `get`) must be read as `r["items"]`. Everything runs in memory, one row at a time, with no indexes.
