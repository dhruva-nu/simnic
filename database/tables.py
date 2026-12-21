from errors.db import TableNotFoundError

from database.helpers.render import render_rows
from database.schema import Table


class Tables(dict[str, Table]):
    """The tables registered on a database, keyed by name. A dict with printing helpers."""

    def render(self, *names: str) -> str:
        """Formatted text for the named tables, or all tables if no names are given.

        Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        return "\n\n".join(map(str, self._select(names))) or "(no tables)"

    def print(self, *names: str) -> None:
        """Print all tables: ``db.tables.print()``, or some: ``db.tables.print("users", "posts")``.

        Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        print(self.render(*names))

    def render_rows(self, *names: str) -> str:
        """The rows of the named tables, or of all tables if no names are given.

        Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        return "\n\n".join(map(render_rows, self._select(names))) or "(no tables)"

    def print_rows(self, *names: str) -> None:
        """Print the data in all tables: ``db.tables.print_rows()``, or some: ``db.tables.print_rows("users")``.

        Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        print(self.render_rows(*names))

    def _select(self, names: tuple[str, ...]) -> list[Table]:
        """Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        if missing := [n for n in names if n not in self]:
            raise TableNotFoundError(missing[0])
        return [self[n] for n in names] if names else list(self.values())

    def __str__(self) -> str:
        return self.render()
