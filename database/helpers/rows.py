"""Building and checking rows before the mock database stores them."""

import copy
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

from database.enums import FieldType
from errors.db import (
    ColumnTypeError,
    ForeignKeyViolationError,
    NotNullViolationError,
    StringTooLongError,
    UniqueViolationError,
    UnknownColumnError,
)

if TYPE_CHECKING:
    from database.schema import Field, Table

Row = dict[str, Any]
UniqueKeys = dict[tuple[str, ...], set[tuple[Any, ...]]]  # unique group -> keys already taken

# Python types accepted for each column type.
ACCEPTED: dict[FieldType, tuple[type, ...]] = {
    FieldType.INTEGER: (int,),
    FieldType.BIGINT: (int,),
    FieldType.FLOAT: (int, float),
    FieldType.DECIMAL: (int, float, Decimal),
    FieldType.BOOLEAN: (bool,),
    FieldType.VARCHAR: (str,),
    FieldType.TEXT: (str,),
    FieldType.DATE: (date,),
    FieldType.DATETIME: (datetime,),
    FieldType.BLOB: (bytes, bytearray),
    FieldType.JSON: (dict, list, str, int, float, bool),
    FieldType.UUID: (UUID,),
}


def build_row(table: "Table", values: Mapping[str, Any], last_ids: dict[str, Any]) -> Row:
    """Builds a full row from partial ``values``, validating nullability and types; advances ``last_ids`` in place past every id used."""
    for name in values:
        if name not in table.column_names:
            raise UnknownColumnError(table.table_name, name)

    row: Row = {}
    for col in table.columns:
        value = values[col.name] if col.name in values else copy.deepcopy(col.default)
        if value is None and col.auto_increment:
            value = last_ids[col.name] + 1
        if value is None:
            if not col.nullable or col.name in table.primary_key:
                raise NotNullViolationError(table.table_name, col.name)
        else:
            check_type(table.table_name, col, value)
            if col.auto_increment and isinstance(value, (int, float, Decimal)):
                last_ids[col.name] = max(last_ids[col.name], value)
        row[col.name] = value
    return row


def check_type(table_name: str, col: "Field", value: Any) -> None:
    """Checks ``value`` against the column's accepted Python types (rejecting bool-as-int and datetime-as-date) and VARCHAR length."""
    accepted = ACCEPTED[col.type]
    wrong = (
        not isinstance(value, accepted)
        or (isinstance(value, bool) and bool not in accepted)  # bool is a subclass of int
        or (col.type is FieldType.DATE and isinstance(value, datetime))  # datetime is a subclass of date
    )
    if wrong:
        raise ColumnTypeError(table_name, col.name, col.type.value, value)
    if col.type is FieldType.VARCHAR and len(value) > col.length:
        raise StringTooLongError(table_name, col.name, col.length, value)


def unique_key(row: Row, group: tuple[str, ...]) -> tuple[Any, ...] | None:
    """The row's values for ``group`` in a form a set can hold; None if any is NULL, since SQL exempts those from uniqueness."""
    values = [row.get(c) for c in group]
    return None if None in values else tuple(map(hashable, values))


def hashable(value: Any) -> Any:
    """Converts JSON containers and bytearrays so that equal values stay equal; anything else is returned unchanged."""
    match value:
        case dict():
            return dict, frozenset((k, hashable(v)) for k, v in value.items())
        case list() | tuple():
            return type(value), *map(hashable, value)
        case bytearray():
            return bytes(value)
        case _:
            return value


def check_unique(table: "Table", row: Row, pending_keys: UniqueKeys) -> None:
    """Raises if ``row`` repeats a stored or pending key; otherwise records its keys in ``pending_keys``."""
    for group, pending in pending_keys.items():
        key = unique_key(row, group)
        if key is None:
            continue
        if key in table._used_keys[group] or key in pending:
            raise UniqueViolationError(table.table_name, group, tuple(row[c] for c in group))
        pending.add(key)


def check_row_foreign_keys(table: "Table", row: Row, tables: Mapping[str, "Table"], pending: list[Row]) -> None:
    """Verifies each non-NULL FK value exists in its target table; self-references also see ``pending`` rows and ``row`` itself."""
    for col in table.columns:
        fk, value = col.references, row[col.name]
        if fk is None or value is None:
            continue
        target = tables[fk.table]
        candidates = target.rows + pending + [row] if target is table else target.rows
        if not any(r[fk.column] == value for r in candidates):
            raise ForeignKeyViolationError(table.table_name, col.name, fk.table, fk.column, value)
