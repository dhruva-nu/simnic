"""Building and checking rows before the mock database stores them."""

import copy
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any
from uuid import UUID

from errors.db import (
    ColumnTypeError,
    ForeignKeyViolationError,
    NotNullViolationError,
    StringTooLongError,
    UniqueViolationError,
    UnknownColumnError,
)

from database.enums import FieldType

if TYPE_CHECKING:
    from database.schema import Field, Table

Row = dict[str, Any]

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


def build_row(table: "Table", values: Mapping[str, Any], existing: list[Row]) -> Row:
    """Fill in defaults and auto-increment values, then check NULLs and types.

    ``existing`` is every row already in the table, including earlier rows of the same insert.

    Raises:
        UnknownColumnError, NotNullViolationError, ColumnTypeError, StringTooLongError
    """
    for name in values:
        if name not in table.column_names:
            raise UnknownColumnError(table.table_name, name)

    row: Row = {}
    for col in table.columns:
        value = values[col.name] if col.name in values else copy.deepcopy(col.default)
        if value is None and col.auto_increment:
            value = max((r[col.name] for r in existing if r[col.name] is not None), default=0) + 1
        if value is None:
            if not col.nullable or col.name in table.primary_key:
                raise NotNullViolationError(table.table_name, col.name)
        else:
            check_type(table.table_name, col, value)
        row[col.name] = value
    return row


def check_type(table_name: str, col: "Field", value: Any) -> None:
    """Raises:
        ColumnTypeError: ``value`` isn't a Python type accepted for the column.
        StringTooLongError: a varchar value is longer than the column's length.
    """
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


def check_unique(table: "Table", row: Row, existing: list[Row]) -> None:
    """NULLs never clash, as in SQL.

    Raises:
        UniqueViolationError: the primary key, a unique column, or a unique index repeats.
    """
    for group in table.unique_groups:
        key = tuple(row[c] for c in group)
        if None in key:
            continue
        if any(tuple(r[c] for c in group) == key for r in existing):
            raise UniqueViolationError(table.table_name, group, key)


def check_row_foreign_keys(table: "Table", row: Row, tables: Mapping[str, "Table"], pending: list[Row]) -> None:
    """Every non-NULL foreign key value must match a row in the referenced table. A table
    referencing itself can also match rows from the same insert, including this row.

    Raises:
        ForeignKeyViolationError: no referenced row has that value.
    """
    for col in table.columns:
        fk, value = col.references, row[col.name]
        if fk is None or value is None:
            continue
        target = tables[fk.table]
        candidates = target.rows + pending + [row] if target is table else target.rows
        if not any(r[fk.column] == value for r in candidates):
            raise ForeignKeyViolationError(table.table_name, col.name, fk.table, fk.column, value)
