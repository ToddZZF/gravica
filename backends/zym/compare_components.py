"""Compare the tensor-component dumps of the Symbolica and Zym backends.

Both dumps store expressions as text.  This script parses each expression with
SymPy and evaluates it at three random rational sample points, so the check is
independent of the two engines' printing conventions (``der(2,a(t))`` versus
``Derivative(Derivative(a(t), t), t)``).
"""

from __future__ import annotations

import json
import math
from fractions import Fraction

import sympy
from sympy import Derivative, Function, Symbol
from sympy.parsing.sympy_parser import parse_expr

METRICS = {
    "minkowski": {
        "symbols": {"t": Symbol("t"), "x": Symbol("x"), "y": Symbol("y"), "z": Symbol("z")},
        "points": [
            {"t": Fraction(7, 10), "x": Fraction(13, 10), "y": Fraction(-4, 10), "z": Fraction(21, 10)},
            {"t": Fraction(-3, 10), "x": Fraction(5, 10), "y": Fraction(9, 10), "z": Fraction(-2, 10)},
            {"t": Fraction(11, 10), "x": Fraction(-7, 10), "y": Fraction(3, 10), "z": Fraction(17, 10)},
        ],
    },
    "schwarzschild": {
        "symbols": {
            "t": Symbol("t"),
            "r": Symbol("r"),
            "theta": Symbol("theta"),
            "phi": Symbol("phi"),
            "r_s": Symbol("r_s"),
        },
        "points": [
            {"t": Fraction(7, 10), "r": Fraction(17, 10), "theta": Fraction(11, 10), "phi": Fraction(4, 10), "r_s": Fraction(6, 10)},
            {"t": Fraction(-2, 10), "r": Fraction(23, 10), "theta": Fraction(9, 10), "phi": Fraction(13, 10), "r_s": Fraction(5, 10)},
            {"t": Fraction(3, 10), "r": Fraction(31, 10), "theta": Fraction(7, 10), "phi": Fraction(-6, 10), "r_s": Fraction(8, 10)},
        ],
    },
    "flrw": {
        "symbols": {
            "t": Symbol("t"),
            "r": Symbol("r"),
            "theta": Symbol("theta"),
            "phi": Symbol("phi"),
            "k": Symbol("k"),
        },
        "points": [
            {"t": Fraction(7, 10), "r": Fraction(17, 10), "theta": Fraction(11, 10), "phi": Fraction(4, 10), "k": Fraction(2, 10), "a": Fraction(13, 10), "da": Fraction(42, 100), "dda": Fraction(-17, 100)},
            {"t": Fraction(-2, 10), "r": Fraction(23, 10), "theta": Fraction(9, 10), "phi": Fraction(13, 10), "k": Fraction(-3, 10), "a": Fraction(17, 10), "da": Fraction(-31, 100), "dda": Fraction(29, 100)},
            {"t": Fraction(3, 10), "r": Fraction(13, 10), "theta": Fraction(7, 10), "phi": Fraction(-6, 10), "k": Fraction(5, 10), "a": Fraction(11, 10), "da": Fraction(23, 100), "dda": Fraction(11, 100)},
        ],
    },
}


def _parse(text: str, metric: str):
    t = METRICS[metric]["symbols"]["t"]
    local = dict(METRICS[metric]["symbols"])
    local.update(
        {
            "sin": sympy.sin,
            "cos": sympy.cos,
            "exp": sympy.exp,
            "a": Function("a"),
            "der": lambda n, f: Derivative(f, (t, n)),
        }
    )
    return parse_expr(text.replace("^", "**"), local_dict=local, evaluate=False)


def _sample(expr, metric: str):
    values = []
    for point in METRICS[metric]["points"]:
        subs = {}
        for name, value in point.items():
            if name == "a":
                subs[Function("a")(METRICS[metric]["symbols"]["t"])] = sympy.Rational(value)
            elif name == "da":
                subs[Derivative(Function("a")(METRICS[metric]["symbols"]["t"]), METRICS[metric]["symbols"]["t"])] = sympy.Rational(value)
            elif name == "dda":
                subs[Derivative(Function("a")(METRICS[metric]["symbols"]["t"]), (METRICS[metric]["symbols"]["t"], 2))] = sympy.Rational(value)
            else:
                subs[METRICS[metric]["symbols"][name]] = sympy.Rational(value)
        values.append(complex(sympy.N(expr.subs(subs), 40)))
    return values


def _walk(node, path, out):
    if isinstance(node, str):
        out[path] = node
    elif isinstance(node, list):
        for i, item in enumerate(node):
            _walk(item, path + (i,), out)
    elif isinstance(node, dict):
        for key, item in node.items():
            _walk(item, path + (key,), out)


def main():
    with open("backends/zym/components-symbolica.json") as fh:
        sym = json.load(fh)
    with open("backends/zym/components-zym.json") as fh:
        zym = json.load(fh)

    flat_sym, flat_zym = {}, {}
    for metric in sym:
        _walk(sym[metric], (metric,), flat_sym)
        _walk(zym[metric], (metric,), flat_zym)

    assert flat_sym.keys() == flat_zym.keys(), "component sets differ"

    failures = []
    per_tensor = {}
    max_err = 0.0
    compared = 0
    for path in flat_sym:
        metric = path[0]
        tensor = path[1]
        try:
            e_sym = _parse(flat_sym[path], metric)
            e_zym = _parse(flat_zym[path], metric)
            v_sym = _sample(e_sym, metric)
            v_zym = _sample(e_zym, metric)
        except Exception as exc:  # noqa: BLE001 - report parse/eval failures
            failures.append((path, f"parse/eval: {type(exc).__name__}: {exc}"))
            continue

        local_max = 0.0
        for a, b in zip(v_sym, v_zym):
            err = abs(a - b) / max(1.0, abs(a), abs(b))
            local_max = max(local_max, err)
        max_err = max(max_err, local_max)
        key = (metric, tensor)
        per_tensor[key] = max(per_tensor.get(key, 0.0), local_max)
        compared += 1
        if local_max > 1e-9:
            failures.append((path, f"max relative error {local_max:.3e}"))

    print(f"compared {compared} components")
    print(f"max relative error: {max_err:.3e}")
    print("\nPer-tensor max relative error:")
    for (metric, tensor), err in sorted(per_tensor.items()):
        print(f"  {metric:14s} {tensor:12s} {err:.3e}")

    if failures:
        print(f"\n{len(failures)} FAILURES")
        for path, msg in failures[:20]:
            print(" ", path, msg)
        raise SystemExit(1)
    print("\nAll components agree within 1e-9 relative tolerance.")


if __name__ == "__main__":
    main()
