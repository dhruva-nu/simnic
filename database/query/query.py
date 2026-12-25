"""Building a query: each method returns a new ``Query``, and nothing runs until its results are read."""

import copy
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from itertools import islice
from typing import Any

from database.query.joins import JoinOn, join_rows, matcher, qualify
from database.query.keys import Key, RowFn, callable_fn, key_fn
from database.query.results import Results, Source
from database.query.rows import QueryRow
from database.query.steps import (
    SortKeys,
    distinct_rows,
    filter_rows,
    group_rows,
    map_rows,
    pick_columns,
    sort_rows,
)
from database.schema import Table
from errors.db import TableNotFoundError


@dataclass(frozen=True, repr=False)
class Query(Results):
    """An immutable, lazy query; it reads copies of the rows, so stored data never changes."""

    _tables: Mapping[str, Table]
    _prefix: str | None  # qualifies the columns at the first join; None once qualified or reshaped
    _names: frozenset[str]  # tables already in the query
    _sort: SortKeys = ()  # set only right after order_by/then_by
    _unsorted: Source | None = None

    @classmethod
    def from_table(cls, tables: Mapping[str, Table], table_name: str) -> "Query":
        table = _table(tables, table_name)
        return cls(
            _tables=tables,
            _source=lambda: (QueryRow(copy.deepcopy(r)) for r in table.rows),
            _columns=tuple(table.column_names),
            _prefix=table_name,
            _names=frozenset({table_name}),
        )

    def where(self, *conditions: RowFn) -> "Query":
        if not conditions:
            raise TypeError("where() needs at least one condition")
        fns = [callable_fn(c, "where() condition") for c in conditions]
        return self._pipe(lambda rows: filter_rows(rows, fns))

    def select(self, *columns: Key, **named: Key) -> "Query":
        if len(columns) == 1 and not isinstance(columns[0], str) and not named:
            fn = callable_fn(columns[0], "select() argument")
            return self._pipe(lambda rows: map_rows(rows, fn), _columns=None, _prefix=None)
        if not columns and not named:
            raise TypeError("select() needs column names or a single expression")
        if not all(isinstance(c, str) for c in columns):
            raise TypeError("select() takes column names, or one expression; name computed columns: select(total=...)")
        outputs = [*columns, *named]
        if len(set(outputs)) != len(outputs):
            raise ValueError(f"select() repeats an output column: {outputs}")
        getters = {out: self._key_fn(src) for out, src in zip(outputs, [*columns, *named.values()])}
        return self._pipe(lambda rows: pick_columns(rows, getters), _columns=tuple(outputs), _prefix=None)

    def join(self, table_name: str, on: JoinOn) -> "Query":
        return self._join(table_name, on, outer=False)

    def left_join(self, table_name: str, on: JoinOn) -> "Query":
        return self._join(table_name, on, outer=True)

    def order_by(self, key: Key, desc: bool = False) -> "Query":
        return self._sorted(self._source, ((self._key_fn(key), desc),))

    def then_by(self, key: Key, desc: bool = False) -> "Query":
        if self._unsorted is None:
            raise ValueError("then_by() must directly follow order_by() or then_by()")
        return self._sorted(self._unsorted, (*self._sort, (self._key_fn(key), desc)))

    def skip(self, n: int) -> "Query":
        _check_count(n, "skip")
        return self._pipe(lambda rows: islice(rows, n, None))

    def take(self, n: int) -> "Query":
        _check_count(n, "take")
        return self._pipe(lambda rows: islice(rows, n))

    def distinct(self) -> "Query":
        return self._pipe(distinct_rows)

    def group_by(self, *keys: Key) -> "Query":
        if not keys:
            raise TypeError("group_by() needs at least one column name or a function")
        fns = [self._key_fn(k) for k in keys]
        key = fns[0] if len(fns) == 1 else lambda r: tuple(fn(r) for fn in fns)
        return self._pipe(lambda rows: group_rows(rows, key), _columns=None, _prefix=None)

    def __repr__(self) -> str:
        return f"Query({', '.join(self._columns) if self._columns is not None else '...'})"

    # --- internals ---

    def _pipe(self, step: Callable[[Iterable[Any]], Iterable[Any]], **changes: Any) -> "Query":
        source = self._source
        return replace(self, _source=lambda: step(source()), _sort=(), _unsorted=None, **changes)

    def _sorted(self, unsorted: Source, keys: SortKeys) -> "Query":
        return replace(self, _source=lambda: sort_rows(unsorted(), keys), _sort=keys, _unsorted=unsorted)

    def _join(self, table_name: str, on: JoinOn, outer: bool) -> "Query":
        table = _table(self._tables, table_name)
        if table_name in self._names:
            raise ValueError(f"{table_name!r} is already in this query; a table can be joined only once")

        prefix, columns = self._prefix, self._columns
        if columns is not None and prefix:
            columns = qualify(prefix, columns)
        match = matcher(on, table, columns)
        return self._pipe(
            lambda rows: join_rows(rows, table, match, prefix, outer),
            _columns=None if columns is None else (*columns, *qualify(table_name, table.column_names)),
            _prefix=None,
            _names=self._names | {table_name},
        )

    def _key_fn(self, key: Key) -> RowFn:
        return key_fn(key, self._columns)


def _table(tables: Mapping[str, Table], name: str) -> Table:
    if name not in tables:
        raise TableNotFoundError(name)
    return tables[name]


def _check_count(n: int, method: str) -> None:
    if not isinstance(n, int) or isinstance(n, bool) or n < 0:
        raise ValueError(f"{method}() needs a non-negative int, got {n!r}")
