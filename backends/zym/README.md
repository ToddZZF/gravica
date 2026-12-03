# Zym backend for Gravica

This directory contains an upper-layer adapter that lets unmodified Gravica run
on [Zym](https://github.com/ToddZZF/zym) instead of Symbolica.  No Zym source is changed;
the adapter lives entirely in Python and shadows the `symbolica` import.

```
backends/
├── zym_backend/symbolica/__init__.py   # Symbolica-compatible facade over zym
└── zym/
    ├── dump_components.py              # dump all benchmark tensor components
    ├── compare_components.py           # numeric Symbolica-vs-Zym comparison
    └── run_validation.sh               # run both dumps + comparison
```

## Run the benchmark with Zym

```bash
# 3.14 environment with gravica, sympy, einsteinpy, symbolica and zym
uv venv --python 3.14 .venv-bench
uv pip install --python .venv-bench/bin/python -e . sympy einsteinpy "symbolica==1.4.0" pytest

# optimized Zym build: build a fresh cp314 wheel from Zym HEAD, because the
# checked-in crates/zym-py/dist wheel may predate the R1 opaque-atom engine
(cd /home/todd/Code/zym/crates/zym-py && \
  /home/todd/zym-py-venv/bin/maturin build --release \
    --out /tmp/zym-wheel --interpreter python3.14)
uv pip install --python .venv-bench/bin/python \
  /tmp/zym-wheel/zym-0.1.0-cp314-cp314-manylinux_2_35_x86_64.whl

# baseline
.venv-bench/bin/python benchmarks/run_benchmarks.py

# Zym backend (wheel installed in the environment)
PYTHONPATH="$PWD/backends/zym_backend" \
  .venv-bench/bin/python benchmarks/run_benchmarks.py
```

The benchmark writes `benchmarks/results.json` relative to the current working
directory, so run each backend from its own directory when collecting both sets
of numbers.

## Validate

```bash
./backends/zym/run_validation.sh
```

This parses every component of the Christoffel, Riemann, Ricci, Ricci-scalar,
Einstein and Weyl tensors for Minkowski, Schwarzschild and FLRW from both
backends, evaluates them at three rational sample points, and reports the
maximum relative difference.  The expected result is `0.000e+00`.

## What the adapter implements

See the module docstring in `backends/zym_backend/symbolica/__init__.py`.  The
short version:

* `Expression.num`, `Expression.derivative`, `Expression.replace`;
* `S(name)` with callable builtin/undefined functions;
* `PrintMode`/`custom_print` as display-only no-ops;
* on older Zym builds, rational cancellation across function atoms (`sin(θ)`,
  `a(t)`, `Derivative(a(t), t)`) by temporarily lifting them to symbols;
  builds with the R1 opaque-atom engine (`f1fafd0`+) cancel natively, and the
  adapter detects this and leaves `together()/cancel()` untouched.

Known gaps and performance results are in the Zym repository under
`docs/compare/benchmark-2026-12-03-gravica-zym-backend.md`.
