from errors.db.base import DBError


class QueryError(DBError):
    """Base class for queries the database refuses to run."""


class ColumnNotFoundError(QueryError):
    """Raised when a query names a column its rows don't have."""

    def __init__(self, column: str, available: list[str]) -> None:
        self.column = column
        self.available = available
        super().__init__(f"column {column!r} does not exist (available: {', '.join(available) or 'none'})")


class AmbiguousColumnError(QueryError):
    """Raised when an unqualified column name matches columns of more than one joined table."""

    def __init__(self, column: str, candidates: list[str]) -> None:
        self.column = column
        self.candidates = candidates
        super().__init__(f"column {column!r} is ambiguous: {', '.join(candidates)}")
