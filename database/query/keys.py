"""Turning column names and expressions into functions of a row, and aggregating what they return."""

from collections.abc import Callable, Iterable
from typing import Any

from database.expr import as_fn
from errors.db import AmbiguousColumnError, ColumnNotFoundError

Key = str | Callable[[Any], Any]
RowFn = Callable[[Any], Any]


def resolve(name: str, columns: Iterable[str]) -> str:
    """Finds the full column name, letting ``title`` stand for ``posts.title`` when only one table has it."""
    columns = list(columns)
    if name in columns:
        return name
    matches = [c for c in columns if c.endswith(f".{name}")]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise AmbiguousColumnError(name, matches)
    raise ColumnNotFoundError(name, columns)


def callable_fn(value: Any, what: str) -> RowFn:
    """Unwraps a ``this`` expression; ``what`` names the argument in the TypeError for anything not callable."""
    fn = as_fn(value)
    if not callable(fn):
        raise TypeError(f"{what} must be callable, got {type(fn).__name__}")
    return fn


def key_fn(key: Key, columns: Iterable[str] | None = None) -> RowFn:
    """Reads ``key`` from a row; a name missing from ``columns`` fails now rather than when the query runs."""
    if isinstance(key, str):
        if columns is not None:
            resolve(key, columns)
        return lambda r: r[key]
    return callable_fn(key, "key")


def non_null(rows: Iterable[Any], key: Key | None, columns: Iterable[str] | None = None) -> list[Any]:
    """The values an aggregate works on: NULLs are skipped, as in SQL, and no key means the rows themselves."""
    values = rows if key is None else map(key_fn(key, columns), rows)
    return [v for v in values if v is not None]


def total(values: list[Any]) -> Any:
    """Sums without starting from 0, so any type with ``+`` works; None when empty."""
    return sum(values[1:], start=values[0]) if values else None


def average(values: list[Any]) -> Any:
    """None when empty, as in SQL."""
    return total(values) / len(values) if values else None
