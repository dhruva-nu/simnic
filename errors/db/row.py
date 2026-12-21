from typing import Any

from errors.db.base import DBError


class RowError(DBError):
    """Base class for rows the database refuses to insert."""

    def __init__(self, table: str, message: str) -> None:
        self.table = table
        super().__init__(message)


class UnknownColumnError(RowError):
    """Raised when a row sets a column the table doesn't have."""

    def __init__(self, table: str, column: str) -> None:
        self.column = column
        super().__init__(table, f"table {table!r} has no column {column!r}")


class NotNullViolationError(RowError):
    """Raised when a NOT NULL or primary key column would be NULL."""

    def __init__(self, table: str, column: str) -> None:
        self.column = column
        super().__init__(table, f"{table}.{column} cannot be NULL")


class ColumnTypeError(RowError):
    """Raised when a value doesn't match its column's type."""

    def __init__(self, table: str, column: str, expected: str, value: Any) -> None:
        self.column = column
        self.expected = expected
        self.value = value
        super().__init__(table, f"{table}.{column} expects {expected}, got {type(value).__name__} {value!r}")


class StringTooLongError(RowError):
    """Raised when a string is longer than its varchar column allows."""

    def __init__(self, table: str, column: str, max_length: int, value: str) -> None:
        self.column = column
        self.max_length = max_length
        self.value = value
        super().__init__(table, f"{table}.{column} allows {max_length} characters, got {len(value)}")


class UniqueViolationError(RowError):
    """Raised when a row repeats a primary key, unique column, or unique index value."""

    def __init__(self, table: str, columns: tuple[str, ...], values: tuple[Any, ...]) -> None:
        self.columns = columns
        self.values = values
        cols = ", ".join(columns)
        vals = ", ".join(map(repr, values))
        super().__init__(table, f"duplicate value for {table}({cols}): ({vals})")


class ForeignKeyViolationError(RowError):
    """Raised when a foreign key value has no matching row in the referenced table."""

    def __init__(self, table: str, column: str, ref_table: str, ref_column: str, value: Any) -> None:
        self.column = column
        self.ref_table = ref_table
        self.ref_column = ref_column
        self.value = value
        super().__init__(table, f"{table}.{column} = {value!r} has no matching {ref_table}.{ref_column}")
