from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict
from pydantic import Field as PydanticField

from database.enums import Dialect
from database.helpers.rows import Row, UniqueKeys, build_row, check_row_foreign_keys, check_unique
from database.helpers.validate import check_foreign_keys, check_new_names
from database.query import Query
from database.schema import Table
from database.tables import Tables
from errors.db import TableNotFoundError


class SQL(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    dialect: Dialect = Dialect.POSTGRES
    tables: Tables = PydanticField(default_factory=Tables)

    def add_table(self, table: Table, *tables: Table) -> None:
        batch = (table, *tables)
        check_new_names(self.tables, batch)
        new = {t.table_name: t for t in batch}
        check_foreign_keys(new.values(), known=self.tables | new)
        self.tables.update(new)

    def insert(self, table_name: str, row: Mapping[str, Any], *rows: Mapping[str, Any]) -> None:
        if table_name not in self.tables:
            raise TableNotFoundError(table_name)
        table = self.tables[table_name]

        pending: list[Row] = []
        last_ids = dict(table.last_ids)  # a copy, so a rejected batch uses up no ids
        pending_keys: UniqueKeys = {group: set() for group in table._used_keys}
        for values in (row, *rows):
            new = build_row(table, values, last_ids)
            check_unique(table, new, pending_keys)
            check_row_foreign_keys(table, new, self.tables, pending)
            pending.append(new)
        table.rows.extend(pending)
        table.last_ids = last_ids
        for group, keys in pending_keys.items():
            table._used_keys[group] |= keys

    def query(self, table_name: str, alias: str | None = None) -> Query:
        return Query.from_table(self.tables, table_name, alias)

    def __str__(self) -> str:
        n = len(self.tables)
        header = f"SQL ({self.dialect.value}) - {n} table{'' if n == 1 else 's'}"
        return f"{header}\n\n{self.tables}" if self.tables else header
