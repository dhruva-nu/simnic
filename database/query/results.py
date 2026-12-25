"""Reading a query's results: the methods that run it."""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from itertools import islice
from typing import Any

from database.helpers.render import grid, value_label
from database.query.keys import Key, average, callable_fn, non_null, total
from database.query.rows import Group
from database.query.steps import filter_rows

Source = Callable[[], Iterable[Any]]
Predicate = Callable[[Any], bool]


@dataclass(frozen=True, repr=False)
class Results:
    """The reading half of ``Query``. Every method runs the query again, so it sees the tables' current rows."""

    _source: Source
    _columns: tuple[str, ...] | None  # None once a lambda has reshaped the rows

    def __iter__(self) -> Iterator[Any]:
        return iter(self._source())

    def to_list(self) -> list[Any]:
        return list(self)

    def first(self, predicate: Predicate | None = None) -> Any:
        for r in self._filtered(predicate):
            return r
        raise LookupError("query returned no rows")

    def first_or_none(self, predicate: Predicate | None = None) -> Any:
        return next(iter(self._filtered(predicate)), None)

    def single(self, predicate: Predicate | None = None) -> Any:
        found = list(islice(self._filtered(predicate), 2))
        if not found:
            raise LookupError("query returned no rows")
        if len(found) > 1:
            raise ValueError("query returned more than one row")
        return found[0]

    def count(self, predicate: Predicate | None = None) -> int:
        return sum(1 for _ in self._filtered(predicate))

    def any(self, predicate: Predicate | None = None) -> bool:
        return any(True for _ in self._filtered(predicate))

    def all(self, predicate: Predicate) -> bool:
        fn = callable_fn(predicate, "all() predicate")
        return all(fn(r) for r in self)

    def sum(self, key: Key | None = None) -> Any:
        return total(self._values(key))

    def min(self, key: Key | None = None) -> Any:
        return min(self._values(key), default=None)

    def max(self, key: Key | None = None) -> Any:
        return max(self._values(key), default=None)

    def average(self, key: Key | None = None) -> Any:
        return average(self._values(key))

    def render(self, max_width: int = 40) -> str:
        items = [{"key": i.key, "rows": len(i.rows)} if isinstance(i, Group) else i for i in self]
        n = len(items)
        title = f"{n} row{'' if n == 1 else 's'}"
        if not items:
            return title
        if all(isinstance(i, Mapping) for i in items):
            headers = list(self._columns or dict.fromkeys(k for i in items for k in i))
            cells = [[value_label(i.get(h), max_width) for h in headers] for i in items]
        else:
            headers = ["value"]
            cells = [[value_label(i, max_width)] for i in items]
        return f"{title}\n{grid(headers, cells)}"

    def print(self) -> None:
        print(self.render())

    def _filtered(self, predicate: Predicate | None) -> Iterable[Any]:
        return self if predicate is None else filter_rows(self, [callable_fn(predicate, "where() condition")])

    def _values(self, key: Key | None) -> list[Any]:
        return non_null(self, key, self._columns)
