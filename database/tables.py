from database.helpers.render import render_rows
from database.schema import Table
from errors.db import TableNotFoundError


class Tables(dict[str, Table]):
    """The tables registered on a database, keyed by name. A dict with printing helpers."""

    def render(self, *names: str) -> str:
        return "\n\n".join(map(str, self._select(names))) or "(no tables)"

    def print(self, *names: str) -> None:
        print(self.render(*names))

    def render_rows(self, *names: str) -> str:
        return "\n\n".join(map(render_rows, self._select(names))) or "(no tables)"

    def print_rows(self, *names: str) -> None:
        print(self.render_rows(*names))

    def _select(self, names: tuple[str, ...]) -> list[Table]:
        if missing := [n for n in names if n not in self]:
            raise TableNotFoundError(missing[0])
        return [self[n] for n in names] if names else list(self.values())

    def __str__(self) -> str:
        return self.render()
