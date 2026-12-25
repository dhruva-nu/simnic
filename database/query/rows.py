"""What a query yields: rows, and groups of rows."""

from collections.abc import Callable
from typing import Any, NamedTuple

from database.query.keys import Key, average, key_fn, non_null, resolve, total


class QueryRow(dict[str, Any]):
    """A result row whose columns read as attributes: ``row.name``, which is also what lets
    ``this.name`` expressions work.

    Raises:
        ColumnNotFoundError: no column has that name.
        AmbiguousColumnError: several joined tables have a column with that name.
    """

    __slots__ = ()

    def __missing__(self, key: str) -> Any:
        if not isinstance(key, str):
            raise KeyError(key)
        return self[resolve(key, self)]

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):  # keep copy/pickle protocol lookups working
            raise AttributeError(name)
        if name in self:
            return self[name]
        prefix = f"{name}."
        if table := {k.removeprefix(prefix): v for k, v in self.items() if k.startswith(prefix)}:
            return QueryRow(table)
        return self[resolve(name, self)]


def per_row(method: Callable[..., Any]) -> Callable[..., Any]:
    """Marks a method whose ``this`` arguments mean each row of the group, not the group; read by ``Expr.__call__``."""
    method.per_row = True  # type: ignore[attr-defined]
    return method


class Group(NamedTuple):
    """Rows sharing a ``group_by`` key; ``key`` is a tuple when grouping by several columns.

    Aggregates skip NULLs and give NULL when nothing is left, as in SQL:
    ``select(user=this.key, orders=this.count(), spent=this.sum(this.price * this.quantity))``.
    """

    key: Any
    rows: list[QueryRow]

    @per_row
    def count(self, condition: Key | None = None) -> int:  # type: ignore[override]
        if condition is None:
            return len(self.rows)
        fn = key_fn(condition)
        return sum(1 for r in self.rows if fn(r))

    @per_row
    def sum(self, key: Key) -> Any:
        return total(non_null(self.rows, key))

    @per_row
    def min(self, key: Key) -> Any:
        return min(non_null(self.rows, key), default=None)

    @per_row
    def max(self, key: Key) -> Any:
        return max(non_null(self.rows, key), default=None)

    @per_row
    def average(self, key: Key) -> Any:
        return average(non_null(self.rows, key))
