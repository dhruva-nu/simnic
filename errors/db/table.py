from errors.db.base import DBError


class TableExistsError(DBError):
    """Raised when adding a table whose name is already registered."""

    def __init__(self, table_name: str) -> None:
        self.table_name = table_name
        super().__init__(f"table {table_name!r} already exists")


class TableNotFoundError(DBError):
    """Raised when looking up a table name that isn't registered."""

    def __init__(self, table_name: str) -> None:
        self.table_name = table_name
        super().__init__(f"table {table_name!r} does not exist")
