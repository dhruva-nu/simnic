from collections.abc import Mapping
from typing import Any

from errors.db import TableNotFoundError
from pydantic import BaseModel, ConfigDict
from pydantic import Field as PydanticField

from database.enums import Dialect
from database.helpers.rows import Row, build_row, check_row_foreign_keys, check_unique
from database.helpers.validate import check_foreign_keys, check_new_names
from database.schema import Table
from database.tables import Tables


class SQL(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    dialect: Dialect = Dialect.POSTGRES
    tables: Tables = PydanticField(default_factory=Tables)

    def add_table(self, table: Table, *tables: Table) -> None:
        """Register one or more tables. Either all of them are added or none are, so
        tables in the same call may reference each other in any order.

        Raises:
            TableExistsError: a name is already registered, or repeated in this call.
            ReferencedTableNotFoundError: a foreign key points at an unknown table.
            ReferencedColumnNotFoundError: a foreign key points at an unknown column.
        """
        batch = (table, *tables)
        check_new_names(self.tables, batch)
        new = {t.table_name: t for t in batch}
        check_foreign_keys(new.values(), known=self.tables | new)
        self.tables.update(new)

    def insert(self, table_name: str, row: Mapping[str, Any], *rows: Mapping[str, Any]) -> None:
        """Insert one or more rows: ``db.insert("users", {"email": "a@x.com", ...}, ...)``.

        Missing columns get their default; auto-increment columns are numbered for you.
        Either all rows are inserted or none are, and later rows may reference earlier
        ones in the same call (e.g. a reply to a comment inserted just before it).

        Raises:
            TableNotFoundError: ``table_name`` isn't a registered table.
            UnknownColumnError: a row sets a column the table doesn't have.
            NotNullViolationError: a NOT NULL or primary key column would be NULL.
            ColumnTypeError: a value doesn't match its column's type.
            StringTooLongError: a string is longer than its varchar column allows.
            UniqueViolationError: the primary key, a unique column, or a unique index repeats.
            ForeignKeyViolationError: a foreign key value has no matching referenced row.
        """
        if table_name not in self.tables:
            raise TableNotFoundError(table_name)
        table = self.tables[table_name]

        pending: list[Row] = []
        for values in (row, *rows):
            new = build_row(table, values, existing=table.rows + pending)
            check_unique(table, new, existing=table.rows + pending)
            check_row_foreign_keys(table, new, self.tables, pending)
            pending.append(new)
        table.rows.extend(pending)

    def __str__(self) -> str:
        n = len(self.tables)
        header = f"SQL ({self.dialect.value}) - {n} table{'' if n == 1 else 's'}"
        return f"{header}\n\n{self.tables}" if self.tables else header
