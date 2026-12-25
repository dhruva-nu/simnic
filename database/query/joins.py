"""Matching the rows of a query with the rows of a joined table."""

import copy
from collections.abc import Callable, Iterable, Iterator
from typing import Any

from database.expr import as_fn
from database.query.keys import resolve
from database.query.rows import QueryRow
from database.schema import Table
from errors.db import ColumnNotFoundError

JoinOn = tuple[str, str] | Callable[[QueryRow], bool]
Matcher = Callable[[QueryRow, list[dict[str, Any]]], list[QueryRow]]  # left row, right rows -> joined rows


def qualify(table_name: str, columns: Iterable[str]) -> tuple[str, ...]:
    """Prefixes columns with their table, as every column is named after a join."""
    return tuple(f"{table_name}.{c}" for c in columns)


def matcher(on: JoinOn, table: Table, left_columns: tuple[str, ...] | None) -> Matcher:
    """Checks ``on`` up front; the left column can only be checked while ``left_columns`` are known."""
    on = as_fn(on)
    name = table.table_name
    if isinstance(on, tuple) and len(on) == 2 and all(isinstance(c, str) for c in on):
        left_key, right_key = on
        if left_columns is not None:
            left_key = resolve(left_key, left_columns)
        if right_key not in table.column_names:
            raise ColumnNotFoundError(f"{name}.{right_key}", list(qualify(name, table.column_names)))
        return _match_columns(left_key, f"{name}.{right_key}")
    if callable(on):
        return lambda left, right_rows: [row for r in right_rows if on(row := QueryRow(left | r))]
    raise TypeError("on must be a (left column, right column) pair or a function")


def _match_columns(left_key: str, right_key: str) -> Matcher:
    def match(left: QueryRow, right_rows: list[dict[str, Any]]) -> list[QueryRow]:
        value = left[left_key]
        if value is None:  # NULL equals nothing in SQL, not even another NULL
            return []
        return [QueryRow(left | r) for r in right_rows if r[right_key] == value]

    return match


def join_rows(
    rows: Iterable[Any], table: Table, match: Matcher, left_prefix: str | None, outer: bool
) -> Iterator[QueryRow]:
    """``left_prefix`` qualifies the left columns, needed only at a query's first join.

    ``outer`` keeps unmatched left rows, with NULL in the right columns.
    """
    name = table.table_name
    right_rows = [{f"{name}.{k}": v for k, v in copy.deepcopy(r).items()} for r in table.rows]
    nulls = dict.fromkeys(qualify(name, table.column_names))
    for left in rows:
        if left_prefix:
            left = QueryRow({f"{left_prefix}.{k}": v for k, v in left.items()})
        joined = match(left, right_rows)
        if outer and not joined:
            joined = [QueryRow(left | nulls)]
        yield from joined
