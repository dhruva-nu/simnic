"""Plain-text rendering of tables: their schema (MySQL ``DESCRIBE``-style) and their rows."""

import json
from typing import TYPE_CHECKING, Any

from database.enums import FieldType

if TYPE_CHECKING:
    from database.schema import Field, ForeignKey, Index, Table

HEADERS = ["Column", "Type", "Null", "Key", "Default", "References", "Extra"]


def render_table(table: "Table") -> str:
    rows = [column_row(col, table.primary_key) for col in table.columns]
    lines = [table.table_name, grid(HEADERS, rows, always_keep=4)]
    if table.indexes:
        lines.append("Indexes:")
        lines += [f"  {index_label(idx)}" for idx in table.indexes]
    return "\n".join(lines)


def render_rows(table: "Table", max_width: int = 40) -> str:
    """The table's rows as a grid, columns in schema order. Long values are cut at ``max_width``."""
    n = len(table.rows)
    title = f"{table.table_name} ({n} row{'' if n == 1 else 's'})"
    if not table.rows:
        return title
    cells = [[value_label(r[c], max_width) for c in table.column_names] for r in table.rows]
    return f"{title}\n{grid(table.column_names, cells)}"


def value_label(value: Any, max_width: int) -> str:
    match value:
        case None:
            text = "NULL"
        case bytes() | bytearray():
            text = f"<{len(value)} bytes>"
        case dict() | list():
            text = json.dumps(value, default=str)
        case _:
            text = str(value)
    return text if len(text) <= max_width else text[: max_width - 3] + "..."


def column_row(col: "Field", primary_key: list[str]) -> list[str]:
    keys = [k for k, on in (("PK", col.name in primary_key), ("UNIQUE", col.unique), ("FK", col.references)) if on]
    return [
        col.name,
        type_label(col),
        "YES" if col.nullable else "NO",
        ", ".join(keys),
        "" if col.default is None else repr(col.default),
        fk_label(col.references),
        "auto_increment" if col.auto_increment else "",
    ]


def type_label(col: "Field") -> str:
    """The type as it would read in SQL, e.g. ``varchar(320)`` or ``decimal(10,2)``."""
    match col.type:
        case FieldType.VARCHAR:
            return f"varchar({col.length})"
        case FieldType.DECIMAL:
            return f"decimal({col.precision},{col.scale})"
        case other:
            return other.value


def fk_label(fk: "ForeignKey | None") -> str:
    """e.g. ``users.id ON DELETE CASCADE``; empty when there is no foreign key."""
    if fk is None:
        return ""
    parts = [f"{fk.table}.{fk.column}"]
    if fk.on_delete:
        parts.append(f"ON DELETE {fk.on_delete}")
    if fk.on_update:
        parts.append(f"ON UPDATE {fk.on_update}")
    return " ".join(parts)


def index_label(idx: "Index") -> str:
    return f"{'UNIQUE ' if idx.unique else ''}{idx.name} ({', '.join(idx.columns)})"


def grid(headers: list[str], rows: list[list[str]], always_keep: int = 0) -> str:
    """An ASCII table. Columns empty in every row are dropped, except the first ``always_keep``."""
    keep = [i for i in range(len(headers)) if i < always_keep or any(r[i] for r in rows)]
    headers = [headers[i] for i in keep]
    rows = [[r[i] for i in keep] for r in rows]

    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"

    def line(cells: list[str]) -> str:
        return "| " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"

    return "\n".join([sep, line(headers), sep, *map(line, rows), sep])
