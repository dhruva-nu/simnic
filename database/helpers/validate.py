"""Checks shared by the schema models and the SQL object."""

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

from errors.db import ReferencedColumnNotFoundError, ReferencedTableNotFoundError, TableExistsError

if TYPE_CHECKING:
    from database.schema import Table


# simnic's own validation -> built-in errors (pydantic wraps them in ValidationError).

def require_unique(names: list[str], message: str) -> None:
    if len(names) != len(set(names)):
        raise ValueError(message)


def require_columns(known: list[str], wanted: list[str], message: str) -> None:
    if missing := [c for c in wanted if c not in known]:
        raise ValueError(f"{message}: {missing}")


# The mock database refusing a schema -> DBError subclasses.

def check_new_names(existing: Mapping[str, "Table"], tables: Iterable["Table"]) -> None:
    """Raises:
        TableExistsError: a name is already registered, or repeated in ``tables``.
    """
    seen = set(existing)
    for t in tables:
        if t.table_name in seen:
            raise TableExistsError(t.table_name)
        seen.add(t.table_name)


def check_foreign_keys(tables: Iterable["Table"], known: Mapping[str, "Table"]) -> None:
    """Every foreign key in ``tables`` must point at a column of a table in ``known``.

    Raises:
        ReferencedTableNotFoundError: the referenced table isn't in ``known``.
        ReferencedColumnNotFoundError: the referenced table has no such column.
    """
    for t in tables:
        for col in t.columns:
            if (fk := col.references) is None:
                continue
            args = (t.table_name, col.name, fk.table, fk.column)
            if fk.table not in known:
                raise ReferencedTableNotFoundError(*args)
            if fk.column not in known[fk.table].column_names:
                raise ReferencedColumnNotFoundError(*args)
