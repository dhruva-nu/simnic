"""``this``: a stand-in for the row that turns into a condition, so queries need no ``lambda``.

``db.query("users").where(this.is_active, this.name.startswith("A"))`` reads like LINQ's
``users.Where(u => u.IsActive && u.Name.StartsWith("A"))``. Anything done to ``this`` (attribute
access, comparison, arithmetic, method calls) is recorded and replayed on each row.
"""

import operator
import re
from collections.abc import Callable, Iterable
from typing import Any

RowFn = Callable[[Any], Any]


def _op(op: Callable[[Any, Any], Any], symbol: str, null_safe: bool = False, reflected: bool = False) -> Any:

    def method(self: "Expr", other: Any) -> "Expr":
        left, right = (other, self) if reflected else (self, other)
        return _binary(left, right, op, symbol, null_safe)

    return method


class Expr:
    """A recorded operation on the row, run per row by ``Query``.

    Python doesn't let ``and``/``or``/``not``/``in`` be overloaded, so use ``&``, ``|``, ``~`` and
    ``isin``/``contains`` instead; each side of ``&``/``|`` needs parentheses. Using ``and`` and
    friends raises ``TypeError`` rather than silently doing the wrong thing.

    NULLs follow SQL: ``<``, ``>``, arithmetic, method calls and ``~`` on a NULL give NULL, so those
    rows drop out of ``where``. ``==``/``!=`` stay Python's, so ``this.name == None`` means ``IS NULL``.
    """

    __slots__ = ("_eval", "_text")

    def __init__(self, fn: RowFn, text: str) -> None:
        self._eval = fn
        self._text = text

    def __getattr__(self, name: str) -> "Expr":
        if name.startswith("__"):  # keep copy/pickle/inspect protocol lookups working
            raise AttributeError(name)
        f = self._eval
        return Expr(lambda r: None if (v := f(r)) is None else getattr(v, name), f"{self._text}.{name}")

    def __getitem__(self, key: Any) -> "Expr":
        f, k = self._eval, _lift(key)
        return Expr(lambda r: None if (v := f(r)) is None else v[k(r)], f"{self._text}[{_text(key)}]")

    def __call__(self, *args: Any, **kwargs: Any) -> "Expr":
        f = self._eval
        lifted = [_lift(a) for a in args]
        lifted_kw = {k: _lift(v) for k, v in kwargs.items()}

        def call(r: Any) -> Any:
            method = f(r)
            if method is None:
                return None
            if getattr(method, "per_row", False):  # e.g. Group.sum: ``this`` args mean each row of the group
                return method(*args, **kwargs)
            return method(*(a(r) for a in lifted), **{k: v(r) for k, v in lifted_kw.items()})

        shown = ", ".join([*map(_text, args), *(f"{k}={_text(v)}" for k, v in kwargs.items())])
        return Expr(call, f"{self._text}({shown})")

    # --- comparisons: == and != are plain Python; ordering propagates NULL ---
    __eq__ = _op(operator.eq, "==", null_safe=True)
    __ne__ = _op(operator.ne, "!=", null_safe=True)
    __lt__ = _op(operator.lt, "<")
    __le__ = _op(operator.le, "<=")
    __gt__ = _op(operator.gt, ">")
    __ge__ = _op(operator.ge, ">=")
    __hash__ = None  # type: ignore[assignment]

    # --- arithmetic, NULL-propagating, both directions ---
    __add__ = _op(operator.add, "+")
    __sub__ = _op(operator.sub, "-")
    __mul__ = _op(operator.mul, "*")
    __truediv__ = _op(operator.truediv, "/")
    __floordiv__ = _op(operator.floordiv, "//")
    __mod__ = _op(operator.mod, "%")
    __pow__ = _op(operator.pow, "**")
    __radd__ = _op(operator.add, "+", reflected=True)
    __rsub__ = _op(operator.sub, "-", reflected=True)
    __rmul__ = _op(operator.mul, "*", reflected=True)
    __rtruediv__ = _op(operator.truediv, "/", reflected=True)
    __rfloordiv__ = _op(operator.floordiv, "//", reflected=True)
    __rmod__ = _op(operator.mod, "%", reflected=True)
    __rpow__ = _op(operator.pow, "**", reflected=True)

    def __neg__(self) -> "Expr":
        f = self._eval
        return Expr(lambda r: None if (v := f(r)) is None else -v, f"-{self._text}")

    # --- logic: & | ~ stand in for and / or / not ---

    def __and__(self, other: Any) -> "Expr":
        a, b = self._eval, _lift(other)
        return Expr(lambda r: bool(a(r)) and bool(b(r)), f"({self._text} & {_text(other)})")

    def __or__(self, other: Any) -> "Expr":
        a, b = self._eval, _lift(other)
        return Expr(lambda r: bool(a(r)) or bool(b(r)), f"({self._text} | {_text(other)})")

    def __rand__(self, other: Any) -> "Expr":
        return Expr(_lift(other), _text(other)) & self

    def __ror__(self, other: Any) -> "Expr":
        return Expr(_lift(other), _text(other)) | self

    def __invert__(self) -> "Expr":
        f = self._eval
        return Expr(lambda r: None if (v := f(r)) is None else not v, f"~{self._text}")

    # --- SQL-flavoured helpers ---

    def is_null(self) -> "Expr":
        f = self._eval
        return Expr(lambda r: f(r) is None, f"{self._text}.is_null()")

    def is_not_null(self) -> "Expr":
        f = self._eval
        return Expr(lambda r: f(r) is not None, f"{self._text}.is_not_null()")

    def isin(self, values: Iterable[Any]) -> "Expr":
        f, options = self._eval, list(values)
        return Expr(lambda r: (v := f(r)) is not None and v in options, f"{self._text}.isin({options!r})")

    def contains(self, item: Any) -> "Expr":
        f, i = self._eval, _lift(item)
        return Expr(lambda r: (v := f(r)) is not None and i(r) in v, f"{self._text}.contains({_text(item)})")

    def between(self, low: Any, high: Any) -> "Expr":
        return (self >= low) & (self <= high)

    def like(self, pattern: str) -> "Expr":
        regex = re.compile("".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern), re.DOTALL)
        f = self._eval
        return Expr(
            lambda r: isinstance(v := f(r), str) and regex.fullmatch(v) is not None,
            f"{self._text}.like({pattern!r})",
        )

    # --- guards against Python operators that can't be recorded ---

    def __bool__(self) -> bool:
        raise TypeError(
            f"{self._text} can't be used with and / or / not / if, or in chained comparisons like 1 < x < 5. "
            "Use & | ~ with parentheses, pass several conditions to where(), or use between()."
        )

    def __iter__(self) -> Any:
        raise TypeError(f"{self._text} can't be iterated; pass it to a query method instead")

    def __contains__(self, item: Any) -> bool:
        raise TypeError(f"'in' can't be recorded; use {self._text}.contains(...) or x.isin([...])")

    def __repr__(self) -> str:
        return self._text


def _lift(value: Any) -> RowFn:
    if isinstance(value, Expr):
        return value._eval
    return lambda r: value


def _text(value: Any) -> str:
    return value._text if isinstance(value, Expr) else repr(value)


def _binary(left: Any, right: Any, op: Callable[[Any, Any], Any], symbol: str, null_safe: bool = False) -> Expr:
    a, b = _lift(left), _lift(right)

    def fn(r: Any) -> Any:
        x, y = a(r), b(r)
        return None if not null_safe and (x is None or y is None) else op(x, y)

    return Expr(fn, f"({_text(left)} {symbol} {_text(right)})")


def as_fn(value: Any) -> Any:
    return value._eval if isinstance(value, Expr) else value


this = Expr(lambda r: r, "this")
"""The row. ``from database import this as u`` if you prefer LINQ's ``u => u.Name`` look."""
