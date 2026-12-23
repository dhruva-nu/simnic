# simnic

simnic provides mock services (a database today; web servers, web pages and others later).

## Errors

Who raises an error decides how it is defined:

- **A mock service raising an error as that service** (e.g. the mock DB refusing a duplicate table, a mock web server returning "not found") → a custom exception class.
- **simnic's own code raising an error** (bad arguments, failed validation, internal bugs, e.g. pydantic validators on `Table`, `Field`, `Index`) → a built-in exception such as `ValueError` or `TypeError`. Don't create custom classes for these.

### Defining custom errors

Each mock service gets its own package under `errors/`:

```
errors/
├── db/          # mock database
├── <service>/   # e.g. web_server/, web_page/
│   ├── __init__.py   # exports every class, listed in __all__
│   ├── base.py       # the service's base error, e.g. DBError
│   └── <topic>.py    # related errors grouped by topic, e.g. table.py, foreign_key.py
```

- Every error subclasses its service's base error (`DBError`, `WebServerError`, …), directly or through a group base such as `ForeignKeyError`.
- Store the relevant values as attributes on the exception (e.g. `TableExistsError.table_name`), not only in the message.
- List the exceptions a method can raise in its docstring under `Raises:`.

### Current custom errors

```
DBError                                  errors/db
├── TableExistsError
├── TableNotFoundError
├── ForeignKeyError
│   ├── ReferencedTableNotFoundError
│   └── ReferencedColumnNotFoundError
├── QueryError                           (db.query)
│   ├── ColumnNotFoundError
│   └── AmbiguousColumnError
└── RowError                             (insert)
    ├── UnknownColumnError
    ├── NotNullViolationError
    ├── ColumnTypeError
    ├── StringTooLongError
    ├── UniqueViolationError
    └── ForeignKeyViolationError
```

## Docstring Standards

- All public functions and classes require docstrings.
- Prefer single-line docstrings.
- Never repeat function names, parameter names or type annotations
  without adding meaningful information.
- Document behavioral contracts, side effects and constraints.
- Document exceptions only when their conditions are non-obvious.
- Explain why, rather than restating what the implementation does.
- Use multiline docstrings only when additional context is necessary.
- Do not generate Args, Returns, Raises or Examples sections
  unless they provide information not already present in the signature.
- Do not add filler documentation solely to satisfy linting rules.
