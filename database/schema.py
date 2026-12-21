from typing import Any, Self

from pydantic import BaseModel, field_validator, model_validator
from pydantic import Field as PydanticField

from database.enums import FieldType
from database.helpers.render import render_table
from database.helpers.validate import require_columns, require_unique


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


class Index(BaseModel):
    name: str
    columns: list[str] = PydanticField(min_length=1)
    unique: bool = False


class Table(BaseModel):
    table_name: str
    columns: list[Field] = PydanticField(min_length=1)
    primary_key: list[str] = []  # empty -> the first column
    indexes: list[Index] = []
    rows: list[dict[str, Any]] = []  # filled by SQL.insert

    @field_validator("primary_key", mode="before")
    @classmethod
    def _wrap_single_key(cls, value: Any) -> Any:
        """Accept ``primary_key="id"`` as shorthand for ``["id"]``; ``None`` means the default."""
        if value is None:
            return []
        return [value] if isinstance(value, str) else value

    @model_validator(mode="after")
    def _check(self) -> Self:
        names = self.column_names
        require_unique(names, f"duplicate column names in table {self.table_name!r}")
        self.primary_key = self.primary_key or names[:1]
        require_columns(names, self.primary_key, "primary key columns not in table")
        for idx in self.indexes:
            require_columns(names, idx.columns, f"index {idx.name!r} references unknown columns")
        return self

    @property
    def column_names(self) -> list[str]:
        return [c.name for c in self.columns]

    @property
    def unique_groups(self) -> list[tuple[str, ...]]:
        """Column sets whose values must be unique: the primary key, unique columns, unique indexes."""
        groups = [tuple(self.primary_key)]
        groups += [(c.name,) for c in self.columns if c.unique]
        groups += [tuple(i.columns) for i in self.indexes if i.unique]
        return list(dict.fromkeys(groups))

    def __str__(self) -> str:
        return render_table(self)
