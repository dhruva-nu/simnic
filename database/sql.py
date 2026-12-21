from enum import Enum
from typing import Any, Self

from pydantic import BaseModel, GetCoreSchemaHandler, model_validator
from pydantic import Field as PydanticField
from pydantic_core import core_schema

from errors.db import (
    ReferencedColumnNotFoundError,
    ReferencedTableNotFoundError,
    TableExistsError,
    TableNotFoundError,
)


class Dialect(Enum):
    SQLITE = "sqlite"
    POSTGRES = "postgres"
    MYSQL = "mysql"


class FieldType(Enum):
    INTEGER = "integer"
    BIGINT = "bigint"
    FLOAT = "float"
    DECIMAL = "decimal"
    BOOLEAN = "boolean"
    VARCHAR = "varchar"
    TEXT = "text"
    DATE = "date"
    DATETIME = "datetime"
    BLOB = "blob"
    JSON = "json"
    UUID = "uuid"


class ForeignKey(BaseModel):
    table: str
    column: str
    on_delete: str | None = None
    on_update: str | None = None


class Field(BaseModel):
    name: str
    type: FieldType
    nullable: bool = True
    unique: bool = False
    default: Any = None
    auto_increment: bool = False
    length: int = PydanticField(default=255, gt=0)
    precision: int = PydanticField(default=10, gt=0)
    scale: int = PydanticField(default=2, ge=0)
    references: ForeignKey | None = None

    @property
    def type_label(self) -> str:
        """The type as it would read in SQL, e.g. ``varchar(320)`` or ``decimal(10,2)``."""
        if self.type is FieldType.VARCHAR:
            return f"varchar({self.length})"
        if self.type is FieldType.DECIMAL:
            return f"decimal({self.precision},{self.scale})"
        return self.type.value


class Index(BaseModel):
    name: str
    columns: list[str] = PydanticField(min_length=1)
    unique: bool = False


def _grid(headers: list[str], rows: list[list[str]]) -> str:
    """Render rows as an ASCII table. Columns that are empty in every row are dropped,
    except the first four (Column, Type, Null, Key)."""
    keep = [i for i in range(len(headers)) if i < 4 or any(r[i] for r in rows)]
    headers = [headers[i] for i in keep]
    rows = [[r[i] for i in keep] for r in rows]

    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def line(cells: list[str]) -> str:
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"

    return "\n".join([sep, line(headers), sep, *(line(r) for r in rows), sep])


class Table(BaseModel):
    table_name: str
    columns: list[Field] = PydanticField(min_length=1)
    primary_key: list[str] | str | None = None
    indexes: list[Index] = []

    @model_validator(mode="after")
    def _check(self) -> Self:
        names = [c.name for c in self.columns]
        if len(names) != len(set(names)):
            raise ValueError(f"duplicate column names in table {self.table_name!r}")

        # Primary key: whatever the user chose, otherwise the first column.
        if self.primary_key is None:
            self.primary_key = [names[0]]
        elif isinstance(self.primary_key, str):
            self.primary_key = [self.primary_key]
        if missing := [c for c in self.primary_key if c not in names]:
            raise ValueError(f"primary key columns not in table: {missing}")

        for idx in self.indexes:
            if bad := [c for c in idx.columns if c not in names]:
                raise ValueError(f"index {idx.name!r} references unknown columns: {bad}")
        return self

    def __str__(self) -> str:
        pk = set(self.primary_key or [])
        rows = []
        for col in self.columns:
            keys = [k for k, on in (("PK", col.name in pk), ("UNIQUE", col.unique), ("FK", col.references)) if on]
            ref = ""
            if fk := col.references:
                ref = f"{fk.table}.{fk.column}"
                if fk.on_delete:
                    ref += f" ON DELETE {fk.on_delete}"
                if fk.on_update:
                    ref += f" ON UPDATE {fk.on_update}"
            rows.append([
                col.name,
                col.type_label,
                "YES" if col.nullable else "NO",
                ", ".join(keys),
                "" if col.default is None else repr(col.default),
                ref,
                "auto_increment" if col.auto_increment else "",
            ])

        out = [self.table_name, _grid(["Column", "Type", "Null", "Key", "Default", "References", "Extra"], rows)]
        if self.indexes:
            out.append("Indexes:")
            out += [
                f"  {'UNIQUE ' if idx.unique else ''}{idx.name} ({', '.join(idx.columns)})"
                for idx in self.indexes
            ]
        return "\n".join(out)


class Tables(dict[str, Table]):
    """The tables registered on a database, keyed by name. A dict with printing helpers."""

    @classmethod
    def __get_pydantic_core_schema__(cls, source: Any, handler: GetCoreSchemaHandler) -> core_schema.CoreSchema:
        # Validate as dict[str, Table], then wrap the result in Tables.
        return core_schema.no_info_after_validator_function(cls, handler(dict[str, Table]))

    def render(self, *names: str) -> str:
        """Formatted text for the named tables, or all tables if no names are given.

        Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        for name in names:
            if name not in self:
                raise TableNotFoundError(name)
        selected = [self[n] for n in names] if names else list(self.values())
        if not selected:
            return "(no tables)"
        return "\n\n".join(str(t) for t in selected)

    def print(self, *names: str) -> None:
        """Print all tables: ``db.tables.print()``, or some: ``db.tables.print("users", "posts")``.

        Raises:
            TableNotFoundError: a name isn't a registered table.
        """
        print(self.render(*names))

    def __str__(self) -> str:
        return self.render()


class SQL(BaseModel):
    dialect: Dialect = Dialect.POSTGRES
    tables: Tables = PydanticField(default_factory=Tables)

    def add_table(self, table: Table, *tables: Table) -> None:
        pending: dict[str, Table] = {}
        for t in (table, *tables):
            if t.table_name in self.tables or t.table_name in pending:
                raise TableExistsError(t.table_name)
            pending[t.table_name] = t

        known = self.tables | pending
        for t in pending.values():
            for col in t.columns:
                fk = col.references
                if fk is None:
                    continue
                target = known.get(fk.table)
                if target is None:
                    raise ReferencedTableNotFoundError(t.table_name, col.name, fk.table, fk.column)
                if fk.column not in {c.name for c in target.columns}:
                    raise ReferencedColumnNotFoundError(t.table_name, col.name, fk.table, fk.column)

        self.tables.update(pending)

    def __str__(self) -> str:
        n = len(self.tables)
        header = f"SQL ({self.dialect.value}) - {n} table{'' if n == 1 else 's'}"
        return f"{header}\n\n{self.tables}" if self.tables else header
