from errors.db.base import DBError


class ForeignKeyError(DBError):
    """Base class for foreign keys that point at something the database doesn't have."""

    def __init__(self, table: str, column: str, ref_table: str, ref_column: str, message: str) -> None:
        self.table = table
        self.column = column
        self.ref_table = ref_table
        self.ref_column = ref_column
        super().__init__(message)


class ReferencedTableNotFoundError(ForeignKeyError):
    """Raised when a foreign key references a table that hasn't been added."""

    def __init__(self, table: str, column: str, ref_table: str, ref_column: str) -> None:
        super().__init__(
            table, column, ref_table, ref_column,
            f"{table}.{column} references unknown table {ref_table!r}",
        )


class ReferencedColumnNotFoundError(ForeignKeyError):
    """Raised when a foreign key references a column the target table doesn't have."""

    def __init__(self, table: str, column: str, ref_table: str, ref_column: str) -> None:
        super().__init__(
            table, column, ref_table, ref_column,
            f"{table}.{column} references unknown column {ref_table}.{ref_column}",
        )
