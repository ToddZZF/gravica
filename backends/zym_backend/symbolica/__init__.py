"""A minimal ``symbolica``-compatible facade implemented on top of Zym.

Gravica imports only a small slice of Symbolica's Python API.  This module
provides exactly that slice, backed by :mod:`zym`, so the unmodified Gravica
package (and its benchmark) can run with Zym as the symbolic engine:

    PYTHONPATH=backends/zym_backend:... benchmarks/run_benchmarks.py

Nothing in Zym itself is modified.  The adapter works at the Python layer:

* ``Expression`` is Zym's native ``Expr`` class, so operator overloading and
  all expression results stay native (no Python wrapper overhead).
* Missing Symbolica methods are attached to the class once at import:
  ``Expression.num`` (constructor), ``Expression.derivative`` (alias of
  ``Expr.diff``) and ``Expression.replace`` (alias of ``Expr.xreplace``).
* ``S(name)`` returns a native Zym symbol for ordinary coordinates, and a
  small callable proxy for names that Gravica uses as functions (``sin``,
  ``cos``, ``exp``, plus user functions such as the FLRW scale factor ``a``).
* ``PrintMode`` / ``custom_print`` are accepted and ignored; they only affect
  Symbolica's LaTeX rendering, not the algebra or the benchmark.
* On Zym builds with the R1 opaque-atom rational engine (``f1fafd0``+), native
  ``together()/cancel()`` already cancels across function atoms; the adapter
  detects this and leaves those methods untouched.  On older builds it installs
  a Python lifting fallback that temporarily replaces function atoms by
  symbols.

Known semantic differences from Symbolica are documented in the comparison
report under ``zym/docs``.
"""

from __future__ import annotations

import uuid

import zym

# Gravica uses the native expression class directly.
Expression = zym.Expr


def _num(value):
    """Symbolica's ``Expression.num`` (exact integer/rational constructor)."""
    if isinstance(value, bool):  # bool is an int, keep Python's usual meaning
        return zym.Integer(int(value))
    if isinstance(value, int):
        return zym.Integer(value)
    if isinstance(value, float):
        return zym.Float(value)
    return zym.from_sympy(value) if not isinstance(value, zym.Expr) else value


# --- Symbolica methods absent from Zym's Python surface -------------------
if not hasattr(Expression, "num"):
    Expression.num = staticmethod(_num)
if not hasattr(Expression, "derivative"):
    Expression.derivative = lambda self, var: self.diff(var)
def _unwrap_symbol(value):
    """Unwrap ``_FunctionSymbol`` proxies before passing them to Zym."""
    if isinstance(value, _FunctionSymbol):
        return value._symbol
    return value


if not hasattr(Expression, "replace"):
    # Symbolica's replace accepts arbitrary subexpressions; Zym's subs only
    # accepts symbols, so use xreplace (structural replacement).
    Expression.replace = lambda self, old, new: self.xreplace(
        {_unwrap_symbol(old): _unwrap_symbol(new)}
    )


# --- Rational cancellation with function atoms ----------------------------
#
# Zym's ``together().cancel()`` only cancels rational functions over plain
# polynomial symbols.  If a function application (``sin(theta)``, ``a(t)``,
# ``Derivative(a(t), t)``, ...) occurs as an atom, ``cancel()`` expands the
# expression and leaves the common factors uncancelled.  Symbolica treats
# those applications as independent indeterminates and cancels them.
#
# The adapter restores Symbolica's behaviour at the Python layer: before
# ``together()/cancel()`` every maximal function node is replaced by a fresh
# temporary symbol, cancellation runs on that purely rational expression, and
# the temporaries are substituted back afterwards.  Treating function values
# as indeterminates is sound for rational cancellation (no trig identities are
# used, exactly as in Symbolica's ``cancel``).  The substitution is invisible
# to callers: the result is again a normal expression containing ``sin(...)``/
# ``a(t)`` nodes, so later derivatives keep working.

_LIFT_PREFIX = f"__zym_lift_{uuid.uuid4().hex[:8]}_"
# Keyed by the Context object itself; this also keeps the context alive so its
# temporary symbols cannot be confused with a recycled id().
_lift_symbol_cache: dict[object, list] = {}
_orig_together = Expression.together
_orig_cancel = Expression.cancel
_orig_simplify = Expression.simplify


def _fresh_symbol(context, index: int):
    """Return a cached temporary symbol in *context* (one per index)."""
    pool = _lift_symbol_cache.setdefault(context, [])
    while len(pool) <= index:
        name = f"{_LIFT_PREFIX}{len(pool)}__"
        pool.append(context.symbol(name))
    return pool[index]


def _collect_function_nodes(expr, out: list, seen: set) -> None:
    """Collect maximal AST nodes that are function applications."""
    if expr in seen:
        return
    seen.add(expr)
    if expr.op_kind == "Fun":
        out.append(expr)
        return
    for arg in expr.args:
        _collect_function_nodes(arg, out, seen)


def _lift_functions(expr):
    """Replace maximal function nodes by temporary symbols.

    Returns ``(lifted_expr, back_substitution)``.
    """
    nodes: list = []
    _collect_function_nodes(expr, nodes, set())
    if not nodes:
        return expr, {}

    context = expr.context
    forward = {}
    backward = {}
    for i, node in enumerate(nodes):
        sym = _fresh_symbol(context, i)
        forward[node] = sym
        backward[sym] = node
    return expr.xreplace(forward), backward


def _is_negative_power(expr) -> bool:
    """True for a ``Pow(base, exponent)`` with a negative numeric exponent."""
    if expr.op_kind != "Pow":
        return False
    args = expr.args
    if len(args) != 2:
        return False
    exponent = args[1]
    if exponent.is_Integer and exponent.p is not None:
        return exponent.p < 0
    if exponent.is_Rational and exponent.p is not None and exponent.q is not None:
        return exponent.p * exponent.q < 0
    return False


def _top_level_denominator_bases(expr, out: list) -> None:
    """Collect the bases of negative-power factors at the top level."""
    if _is_negative_power(expr):
        out.append(expr.args[0])
        return
    if expr.op_kind in ("Mul", "Add"):
        for arg in expr.args:
            _top_level_denominator_bases(arg, out)


def _contains_negative_power(expr) -> bool:
    """True if *expr* contains any negative-power node."""
    stack = [expr]
    while stack:
        node = stack.pop()
        if _is_negative_power(node):
            return True
        stack.extend(node.args)
    return False


def _has_nested_denominator(expr) -> bool:
    """True if a top-level denominator itself contains a fraction.

    The R1 rational engine keeps factored denominators in place.  A shape such
    as ``(l^2 + r^2) / ((r^2/l^2 + 1) * l^2)`` is therefore left uncancelled
    by ``together().cancel()`` even though it equals 1.  ``rat_normal()``
    flattens that form; this cheap AST check restricts the extra pass to the
    affected expressions.  Only denominator bases are scanned, so a large
    numerator never pays for the check.
    """
    if expr.op_kind not in ("Mul", "Add", "Pow"):
        return False
    bases: list = []
    _top_level_denominator_bases(expr, bases)
    return any(_contains_negative_power(base) for base in bases)


def _cleanup(expr):
    """Flatten a nested denominator left by the factored-denominator engine."""
    try:
        if _has_nested_denominator(expr):
            return expr.rat_normal()
    except Exception:
        return expr
    return expr


class _CancelableTogether:
    """Result of the patched ``together()``; ``cancel()`` restores functions."""

    __slots__ = ("_expr", "_backward")

    def __init__(self, expr, backward):
        self._expr = expr
        self._backward = backward

    def cancel(self):
        result = _orig_cancel(self._expr)
        if self._backward:
            result = result.xreplace(self._backward)
        return _cleanup(result)

    def cancel_exact(self):
        cancel_exact = getattr(self._expr, "cancel_exact", None)
        if cancel_exact is None:
            return self.cancel()
        result = cancel_exact()
        if self._backward:
            result = result.xreplace(self._backward)
        return _cleanup(result)

    def cancel_with_status(self):
        cancel_with_status = getattr(self._expr, "cancel_with_status", None)
        if cancel_with_status is None:
            return self.cancel(), "Exact"
        result, status = cancel_with_status()
        if self._backward:
            result = result.xreplace(self._backward)
        return _cleanup(result), status

    def __str__(self):
        result = self._expr
        if self._backward:
            result = result.xreplace(self._backward)
        return str(result)

    def __repr__(self):
        return repr(str(self))


def _patched_together(self):
    lifted, backward = _lift_functions(self)
    return _CancelableTogether(_orig_together(lifted), backward)


def _patched_cancel(self):
    lifted, backward = _lift_functions(self)
    result = _orig_cancel(lifted)
    if backward:
        result = result.xreplace(backward)
    return _cleanup(result)


def _patched_simplify(self):
    lifted, backward = _lift_functions(self)
    result = _orig_simplify(lifted)
    if backward:
        result = result.xreplace(backward)
    return _cleanup(result)


def _native_opaque_cancel_available() -> bool:
    """Probe whether Zym cancels rational functions across function atoms.

    Zym builds with the R1 opaque-atom engine (commit ``f1fafd0`` and later)
    lift ``sin(...)``, ``a(t)`` and ``Derivative(...)`` directly into the
    polynomial generator list, so the Python lifting fallback is unnecessary.
    Older builds expand the expression instead, in which case the fallback is
    installed.
    """
    probe_name = f"{_LIFT_PREFIX}probe__"
    t = zym.Symbol(probe_name)
    s = zym.sin(t)
    try:
        result = ((s**2 - 1) / (s - 1)).together().cancel()
        expected = s + 1
        return result == expected or str(result) == str(expected)
    except BaseException:  # panic / unsupported cancel implementation
        return False


_NATIVE_OPAQUE_CANCEL = _native_opaque_cancel_available()

if not _NATIVE_OPAQUE_CANCEL:
    Expression.together = _patched_together
    Expression.cancel = _patched_cancel
    Expression.simplify = _patched_simplify
else:
    # Native opaque-atom cancellation is available; only add the nested
    # denominator cleanup that the factored-denominator engine can leave.
    def _patched_native_cancel(self):
        return _cleanup(_orig_cancel(self))

    def _patched_native_simplify(self):
        return _cleanup(_orig_simplify(self))

    Expression.cancel = _patched_native_cancel
    Expression.simplify = _patched_native_simplify


class PrintMode:
    """Placeholder for Symbolica's print-mode enum (display only)."""

    Default = "Default"
    Latex = "Latex"
    Mathematica = "Mathematica"
    Sympy = "Sympy"
    NumPy = "NumPy"


# Builtin functions Gravica calls through ``S(name)(arg)``.
_BUILTIN_FUNCTIONS = {
    "sin": zym.sin,
    "cos": zym.cos,
    "tan": zym.tan,
    "cot": zym.cot,
    "sec": zym.sec,
    "csc": zym.csc,
    "exp": zym.exp,
    "log": zym.log,
    "ln": zym.ln,
    "sqrt": zym.sqrt,
    "sinh": zym.sinh,
    "cosh": zym.cosh,
    "tanh": zym.tanh,
    "asin": zym.asin,
    "atan": zym.atan,
    "abs": zym.abs_,
}


class _FunctionSymbol:
    """Callable symbol proxy for names used as functions (e.g. ``a(t)``).

    Ordinary coordinates/functions are created with ``S("t")``; when such a
    name is called we build the corresponding Zym function application.
    Arithmetic is forwarded to the underlying native symbol so that the proxy
    can also be used as a plain symbol if needed.
    """

    __slots__ = ("_name", "_symbol")

    def __init__(self, name: str):
        self._name = name
        self._symbol = zym.Symbol(name)

    def __call__(self, *args):
        fn = _BUILTIN_FUNCTIONS.get(self._name)
        if fn is not None:
            return fn(*args)
        return zym.custom_fun(self._name, list(args))

    # -- arithmetic delegation -----------------------------------------
    def __add__(self, other):
        return self._symbol + other

    def __radd__(self, other):
        return other + self._symbol

    def __sub__(self, other):
        return self._symbol - other

    def __rsub__(self, other):
        return other - self._symbol

    def __mul__(self, other):
        return self._symbol * other

    def __rmul__(self, other):
        return other * self._symbol

    def __truediv__(self, other):
        return self._symbol / other

    def __rtruediv__(self, other):
        return other / self._symbol

    def __pow__(self, other, modulo=None):
        return self._symbol**other

    def __rpow__(self, other):
        return other**self._symbol

    def __neg__(self):
        return -self._symbol

    def __pos__(self):
        return +self._symbol

    def __str__(self):
        return str(self._symbol)

    def __repr__(self):
        return repr(self._symbol)


# Names that Gravica's metric definitions either call as functions or use as
# plain symbols.  ``a`` is the FLRW scale factor (called as ``a(t)``) and the
# Kerr spin parameter (used in arithmetic); the proxy supports both roles.
# Only names in this set are callable: ``S("f")`` for an unlisted name returns
# a plain symbol, so a new callable name must be added here.
_FUNCTION_NAMES = set(_BUILTIN_FUNCTIONS) | {"a"}


def S(name: str, **kwargs):
    """Symbolica-style symbol constructor.

    ``custom_print`` and related keyword arguments are display-only in
    Symbolica; Zym does not support per-symbol printers, so they are ignored.
    """
    if name in _FUNCTION_NAMES:
        return _FunctionSymbol(name)
    return zym.Symbol(name)


__all__ = ["Expression", "PrintMode", "S"]
