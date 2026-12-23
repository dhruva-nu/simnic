"""Checks shared by the schema models and the SQL object."""

from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

from errors.db import (
    ReferencedColumnNotFoundError,
    ReferencedTableNotFoundError,
    TableExistsError,
)

if TYPE_CHECKING:
    from database.schema import Table


# simnic's own validation -> built-in errors (pydantic wraps them in ValidationError).

def require_unique(names: list[str], message: str) -> None:
    """Raises ValueError(``message``) if ``names`` contains duplicates."""
    if len(names) != len(set(names)):
        raise ValueError(message)


def require_columns(known: list[str], wanted: list[str], message: str) -> None:
    """Raises ValueError listing the entries of ``wanted`` that are absent from ``known``."""
    if missing := [c for c in wanted if c not in known]:
        raise ValueError(f"{message}: {missing}")


# The mock database refusing a schema -> DBError subclasses.

def check_new_names(existing: Mapping[str, "Table"], tables: Iterable["Table"]) -> None:
    """Raises TableExistsError if a new table name collides with an existing one or with another in the same batch."""
    seen = set(existing)
    for t in tables:
        if t.table_name in seen:
            raise TableExistsError(t.table_name)
        seen.add(t.table_name)


# TODO: validate foreign keys fully.
#
# | Foreign key problem                               | Current result                          |
# |---------------------------------------------------|-----------------------------------------|
# | Referenced table doesn't exist                    | Rejected: ReferencedTableNotFoundError  |
# | Referenced column doesn't exist                   | Rejected: ReferencedColumnNotFoundError |
# | Referenced column isn't a primary key or unique   | Accepted (should be rejected)           |
# | Column types differ (e.g. TEXT -> INTEGER)        | Accepted (should be rejected)           |
# | Invalid action (e.g. on_delete="banana")          | Accepted (should be rejected)           |
def check_foreign_keys(tables: Iterable["Table"], known: Mapping[str, "Table"]) -> None:
    """Raises if any column's foreign key points to a table or column missing from ``known``."""
    for t in tables:
        for col in t.columns:
            if (fk := col.references) is None:
                continue
            args = (t.table_name, col.name, fk.table, fk.column)
            if fk.table not in known:
                raise ReferencedTableNotFoundError(*args)
            if fk.column not in known[fk.table].column_names:
                raise ReferencedColumnNotFoundError(*args)
