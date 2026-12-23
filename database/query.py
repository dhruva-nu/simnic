"""LINQ-style queries over the mock database's rows: ``db.query("users").where(...).select(...)``."""

import copy
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import islice
from typing import Any, NamedTuple

from database.expr import as_fn
from database.helpers.render import grid, value_label
from database.schema import Table
from errors.db import AmbiguousColumnError, ColumnNotFoundError, TableNotFoundError

Source = Callable[[], Iterable[Any]]
Key = str | Callable[[Any], Any]


class QueryRow(dict[str, Any]):
    """A result row whose columns read as attributes: ``row.name``, which is also what lets
    ``this.name`` expressions work.

    After a join, ``r.users.name`` reads one table's column, and ``r.title`` (or ``r["title"]``)
    finds ``"posts.title"`` if no other joined table has a ``title`` column, as in SQL.
    Columns sharing a name with a dict method (``items``, ``values``, ``get``, ...) need ``r["items"]``.
    Rows are read-only through attributes; ``r.name = ...`` raises ``AttributeError``.

    Raises:
        ColumnNotFoundError: no column has that name.
        AmbiguousColumnError: several joined tables have a column with that name.
    """

    __slots__ = ()

    def __missing__(self, key: str) -> Any:
        if not isinstance(key, str):
            raise KeyError(key)
        return self[resolve(key, self)]

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):  # keep copy/pickle protocol lookups working
            raise AttributeError(name)
        if name in self:
            return self[name]
        prefix = f"{name}."
        if table := {k.removeprefix(prefix): v for k, v in self.items() if k.startswith(prefix)}:
            return QueryRow(table)
        return self[resolve(name, self)]


def per_row(method: Callable[..., Any]) -> Callable[..., Any]:
    method.per_row = True  # type: ignore[attr-defined]
    return method


class Group(NamedTuple):
    """Rows sharing a ``group_by`` key; ``key`` is a tuple when grouping by several columns.

    Aggregates skip NULLs and give NULL when nothing is left, as in SQL:
    ``select(user=this.key, orders=this.count(), spent=this.sum(this.price * this.quantity))``.
    """

    key: Any
    rows: list[QueryRow]

    @per_row
    def count(self, condition: Key | None = None) -> int:  # type: ignore[override]
        if condition is None:
            return len(self.rows)
        fn = _row_fn(condition)
        return sum(1 for r in self.rows if fn(r))

    @per_row
    def sum(self, key: Key) -> Any:
        return _sum(_non_null(self.rows, key))

    @per_row
    def min(self, key: Key) -> Any:
        return min(_non_null(self.rows, key), default=None)

    @per_row
    def max(self, key: Key) -> Any:
        return max(_non_null(self.rows, key), default=None)

    @per_row
    def average(self, key: Key) -> Any:
        values = _non_null(self.rows, key)
        return _sum(values) / len(values) if values else None


def _row_fn(key: Key) -> Callable[[Any], Any]:
    if isinstance(key, str):
        return lambda r: r[key]
    fn = as_fn(key)
    _require_callable(fn, "key")
    return fn


def _non_null(rows: Iterable[Any], key: Key | None) -> list[Any]:
    fn = (lambda r: r) if key is None else _row_fn(key)
    return [v for v in map(fn, rows) if v is not None]


def _sum(values: list[Any]) -> Any:
    return sum(values[1:], start=values[0]) if values else None


def resolve(name: str, columns: Iterable[str]) -> str:
    columns = list(columns)
    if name in columns:
        return name
    matches = [c for c in columns if c.endswith(f".{name}")]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise AmbiguousColumnError(name, matches)
    raise ColumnNotFoundError(name, columns)


def _table(tables: Mapping[str, Table], name: str) -> Table:
    if name not in tables:
        raise TableNotFoundError(name)
    return tables[name]


def _require_callable(fn: Any, what: str) -> None:
    if not callable(fn):
        raise TypeError(f"{what} must be callable, got {type(fn).__name__}")


def _nulls_last(value: Any) -> tuple[bool, Any]:
    return value is None, value


def _wrap(value: Any) -> Any:
    return QueryRow(value) if isinstance(value, dict) and not isinstance(value, QueryRow) else value


@dataclass(frozen=True, repr=False)
class Query:

    _tables: Mapping[str, Table]
    _source: Source
    _columns: tuple[str, ...] | None  # None once a lambda has reshaped the rows
    _prefix: str | None  # qualifies the columns at the first join; None once qualified or reshaped
    _names: frozenset[str]  # table names and aliases already in the query
    _sort: tuple[tuple[Callable[[Any], Any], bool], ...] = ()  # set only right after order_by/then_by
    _unsorted: Source | None = None

    @classmethod
    def from_table(cls, tables: Mapping[str, Table], table_name: str, alias: str | None = None) -> "Query":
        table = _table(tables, table_name)
        name = alias or table_name
        return cls(
            _tables=tables,
            _source=lambda: (QueryRow(copy.deepcopy(r)) for r in table.rows),
            _columns=tuple(table.column_names),
            _prefix=name,
            _names=frozenset({name}),
        )

    # --- building ---

    def where(self, *conditions: Callable[[Any], Any]) -> "Query":
        if not conditions:
            raise TypeError("where() needs at least one condition")
        fns = [as_fn(c) for c in conditions]
        for fn in fns:
            _require_callable(fn, "where() condition")
        return self._pipe(lambda rows: (r for r in rows if all(fn(r) for fn in fns)))

    def select(self, *columns: Key, **named: Key) -> "Query":
        if len(columns) == 1 and not isinstance(columns[0], str) and not named:
            fn = as_fn(columns[0])
            _require_callable(fn, "select() argument")
            return self._pipe(lambda rows: (_wrap(fn(r)) for r in rows), _columns=None, _prefix=None)
        if not columns and not named:
            raise TypeError("select() needs column names or a single expression")
        if not all(isinstance(c, str) for c in columns):
            raise TypeError("select() takes column names, or one expression; name computed columns: select(total=...)")
        pairs = [(c, c) for c in columns] + list(named.items())
        outputs = [out for out, _ in pairs]
        if len(set(outputs)) != len(outputs):
            raise ValueError(f"select() repeats an output column: {outputs}")
        getters = [(out, self._key_fn(src)) for out, src in pairs]
        return self._pipe(
            lambda rows: (QueryRow({out: get(r) for out, get in getters}) for r in rows),
            _columns=tuple(outputs),
            _prefix=None,
        )

    def join(self, table_name: str, on: tuple[str, str] | Callable[[QueryRow], bool], alias: str | None = None) -> "Query":
        return self._join(table_name, on, alias, outer=False)

    def left_join(self, table_name: str, on: tuple[str, str] | Callable[[QueryRow], bool], alias: str | None = None) -> "Query":
        return self._join(table_name, on, alias, outer=True)

    def order_by(self, key: Key, desc: bool = False) -> "Query":
        return self._sorted(self._source, ((self._key_fn(key), desc),))

    def then_by(self, key: Key, desc: bool = False) -> "Query":
        if self._unsorted is None:
            raise ValueError("then_by() must directly follow order_by() or then_by()")
        return self._sorted(self._unsorted, (*self._sort, (self._key_fn(key), desc)))

    def skip(self, n: int) -> "Query":
        n = self._count_arg(n, "skip")
        return self._pipe(lambda rows: islice(rows, n, None))

    def take(self, n: int) -> "Query":
        n = self._count_arg(n, "take")
        return self._pipe(lambda rows: islice(rows, n))

    def distinct(self) -> "Query":
        def step(rows: Iterable[Any]) -> Iterator[Any]:
            seen: list[Any] = []  # a list, since rows can hold unhashable JSON values
            for r in rows:
                if r not in seen:
                    seen.append(r)
                    yield r

        return self._pipe(step)

    def group_by(self, *keys: Key) -> "Query":
        if not keys:
            raise TypeError("group_by() needs at least one column name or a function")
        if len(keys) == 1:
            key_fn = self._key_fn(keys[0])
        else:
            fns = [self._key_fn(k) for k in keys]
            key_fn = lambda r: tuple(fn(r) for fn in fns)  # noqa: E731

        def step(rows: Iterable[Any]) -> Iterator[Group]:
            groups: list[Group] = []  # a list, since keys can be unhashable JSON values
            for r in rows:
                k = key_fn(r)
                group = next((g for g in groups if g.key == k), None)
                if group is None:
                    groups.append(group := Group(k, []))
                group.rows.append(r)
            yield from groups

        return self._pipe(step, _columns=None, _prefix=None)

    # --- running ---

    def __iter__(self) -> Iterator[Any]:
        return iter(self._source())

    def to_list(self) -> list[Any]:
        return list(self)

    def first(self, predicate: Callable[[Any], bool] | None = None) -> Any:
        for r in self._filtered(predicate):
            return r
        raise LookupError("query returned no rows")

    def first_or_none(self, predicate: Callable[[Any], bool] | None = None) -> Any:
        return next(iter(self._filtered(predicate)), None)

    def single(self, predicate: Callable[[Any], bool] | None = None) -> Any:
        found = list(islice(self._filtered(predicate), 2))
        if not found:
            raise LookupError("query returned no rows")
        if len(found) > 1:
            raise ValueError("query returned more than one row")
        return found[0]

    def count(self, predicate: Callable[[Any], bool] | None = None) -> int:
        return sum(1 for _ in self._filtered(predicate))

    def any(self, predicate: Callable[[Any], bool] | None = None) -> bool:
        return any(True for _ in self._filtered(predicate))

    def all(self, predicate: Callable[[Any], bool]) -> bool:
        predicate = as_fn(predicate)
        _require_callable(predicate, "all() predicate")
        return all(predicate(r) for r in self)

    def sum(self, key: Key | None = None) -> Any:
        return _sum(self._values(key))

    def min(self, key: Key | None = None) -> Any:
        return min(self._values(key), default=None)

    def max(self, key: Key | None = None) -> Any:
        return max(self._values(key), default=None)

    def average(self, key: Key | None = None) -> Any:
        values = self._values(key)
        return _sum(values) / len(values) if values else None

    def render(self, max_width: int = 40) -> str:
        items = [{"key": i.key, "rows": len(i.rows)} if isinstance(i, Group) else i for i in self]
        n = len(items)
        title = f"{n} row{'' if n == 1 else 's'}"
        if not items:
            return title
        if all(isinstance(i, Mapping) for i in items):
            headers = list(self._columns or dict.fromkeys(k for i in items for k in i))
            cells = [[value_label(i.get(h), max_width) for h in headers] for i in items]
        else:
            headers = ["value"]
            cells = [[value_label(i, max_width)] for i in items]
        return f"{title}\n{grid(headers, cells)}"

    def print(self) -> None:
        print(self.render())

    def __repr__(self) -> str:
        return f"Query({', '.join(self._columns) if self._columns is not None else '...'})"

    # --- internals ---

    def _pipe(self, step: Callable[[Iterable[Any]], Iterable[Any]], **changes: Any) -> "Query":
        source = self._source
        return replace(self, _source=lambda: step(source()), _sort=(), _unsorted=None, **changes)

    def _sorted(self, unsorted: Source, keys: tuple[tuple[Callable[[Any], Any], bool], ...]) -> "Query":
        def source() -> list[Any]:
            rows = list(unsorted())
            for fn, desc in reversed(keys):  # stable sorts, last key first
                rows.sort(key=lambda r: _nulls_last(fn(r)), reverse=desc)
            return rows

        return replace(self, _source=source, _sort=keys, _unsorted=unsorted)

    def _join(self, table_name: str, on: Any, alias: str | None, outer: bool) -> "Query":
        table = _table(self._tables, table_name)
        name = alias or table_name
        on = as_fn(on)
        if name in self._names:
            raise ValueError(f"{name!r} is already in this query; give the join an alias")

        prefix = self._prefix
        right_cols = [f"{name}.{c}" for c in table.column_names]
        left_cols = None
        if self._columns is not None:
            left_cols = tuple(f"{prefix}.{c}" for c in self._columns) if prefix else self._columns

        if isinstance(on, tuple) and len(on) == 2 and all(isinstance(c, str) for c in on):
            left_key, right_key = on
            if left_cols is not None:
                left_key = resolve(left_key, left_cols)
            if right_key not in table.column_names:
                raise ColumnNotFoundError(f"{name}.{right_key}", right_cols)
            right_key = f"{name}.{right_key}"
            matches = None
        elif callable(on):
            matches = on
        else:
            raise TypeError("on must be a (left column, right column) pair or a function")
        nulls = dict.fromkeys(right_cols)

        def step(rows: Iterable[Any]) -> Iterator[QueryRow]:
            right_rows = [{f"{name}.{k}": v for k, v in copy.deepcopy(r).items()} for r in table.rows]
            for left in rows:
                if prefix:
                    left = QueryRow({f"{prefix}.{k}": v for k, v in left.items()})
                if matches is None:
                    value = left[left_key]
                    joined = [QueryRow(left | r) for r in right_rows if value is not None and r[right_key] == value]
                else:
                    joined = [row for r in right_rows if matches(row := QueryRow(left | r))]
                if outer and not joined:
                    joined = [QueryRow(left | nulls)]
                yield from joined

        return self._pipe(
            step,
            _columns=None if left_cols is None else (*left_cols, *right_cols),
            _prefix=None,
            _names=self._names | {name},
        )

    def _check(self, names: Iterable[str]) -> None:
        if self._columns is not None:
            for n in names:
                resolve(n, self._columns)

    def _key_fn(self, key: Key) -> Callable[[Any], Any]:
        if isinstance(key, str):
            self._check([key])
            return lambda r: r[key]
        key = as_fn(key)
        _require_callable(key, "key")
        return key

    def _filtered(self, predicate: Callable[[Any], bool] | None) -> Iterable[Any]:
        return self if predicate is None else self.where(predicate)

    def _values(self, key: Key | None) -> list[Any]:
        if key is not None:
            self._key_fn(key)  # check column names before running
        return _non_null(self, key)

    @staticmethod
    def _count_arg(n: int, method: str) -> int:
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ValueError(f"{method}() needs a non-negative int, got {n!r}")
        return n
