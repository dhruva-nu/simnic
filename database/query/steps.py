"""The row-by-row work behind each query method. Steps are lazy unless they need every row first."""

from collections.abc import Iterable, Iterator, Mapping
from typing import Any

from database.query.keys import RowFn
from database.query.rows import Group, QueryRow

SortKeys = tuple[tuple[RowFn, bool], ...]  # (key, descending), most significant first


def filter_rows(rows: Iterable[Any], conditions: list[RowFn]) -> Iterator[Any]:
    """Keeps rows meeting every condition; a NULL result counts as false."""
    return (r for r in rows if all(fn(r) for fn in conditions))


def map_rows(rows: Iterable[Any], fn: RowFn) -> Iterator[Any]:
    """Replaces each row with ``fn``'s result; dicts become ``QueryRow`` so later steps can read them as rows."""
    for value in map(fn, rows):
        yield QueryRow(value) if isinstance(value, dict) and not isinstance(value, QueryRow) else value


def pick_columns(rows: Iterable[Any], getters: Mapping[str, RowFn]) -> Iterator[QueryRow]:
    """Builds rows holding only the ``getters``' columns, in that order."""
    return (QueryRow({name: get(r) for name, get in getters.items()}) for r in rows)


def sort_rows(rows: Iterable[Any], keys: SortKeys) -> list[Any]:
    """NULLs sort as the largest value: last ascending, first descending."""
    rows = list(rows)
    for fn, desc in reversed(keys):  # stable sorts, last key first
        rows.sort(key=lambda r: ((value := fn(r)) is None, value), reverse=desc)
    return rows


def distinct_rows(rows: Iterable[Any]) -> Iterator[Any]:
    """Keeps the first of each set of equal rows."""
    seen: list[Any] = []  # a list, since rows can hold unhashable JSON values
    for r in rows:
        if r not in seen:
            seen.append(r)
            yield r


def group_rows(rows: Iterable[Any], key: RowFn) -> Iterator[Group]:
    """Yields groups in the order their keys first appear."""
    groups: list[Group] = []  # a list, since keys can be unhashable JSON values
    for r in rows:
        k = key(r)
        group = next((g for g in groups if g.key == k), None)
        if group is None:
            groups.append(group := Group(k, []))
        group.rows.append(r)
    yield from groups
