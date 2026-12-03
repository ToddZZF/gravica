# Gravica

[![PyPI](https://img.shields.io/pypi/v/gravica)](https://pypi.org/project/gravica/)

General Relativity computation library built on [Symbolica](https://symbolica.io/) (Rust-powered CAS).

Gravica computes the full GR tensor chain — from metric tensor to Einstein tensor — using Symbolica's high-performance symbolic algebra engine, achieving **23x–4300x speedup** over EinsteinPy/SymPy.

## Features

- Full GR computation chain: Metric → Christoffel → Riemann → Ricci → Einstein → Weyl
- Curvature invariants: Kretschner scalar, Ricci scalar
- Schouten tensor, Stress-Energy-Momentum tensor
- Geodesic equation generator
- Index raising/lowering utilities
- Built-in metrics: Minkowski, Schwarzschild, Kerr, FLRW, Reissner-Nordström, de Sitter, anti-de Sitter, Gödel
- Lazy evaluation with caching
- Cross-validated against EinsteinPy

## Documentation

API reference: [https://site.jijinbei.jp/gravica/](https://site.jijinbei.jp/gravica/)

## Quick Start

| Tutorial | Topics |
|----------|--------|
| [Getting Started](tutorials/getting_started.ipynb) | Schwarzschild metric, full pipeline (Metric → Christoffel → Riemann → Ricci → Einstein) |
| [Predefined Metrics](tutorials/predefined_metrics.ipynb) | All 8 built-in metrics: Minkowski, Schwarzschild, Kerr, FLRW, Gödel, Reissner–Nordström, de Sitter, Anti-de Sitter |
| [Weyl Tensor & Kretschner Scalar](tutorials/weyl_and_kretschner.ipynb) | Curvature invariants, singularity detection, vacuum identity $C_{abcd} = R_{abcd}$ |
| [Geodesic Equations](tutorials/geodesic_equations.ipynb) | Symbolic equations of motion for Schwarzschild and Kerr spacetimes |
| [Index Manipulation](tutorials/index_manipulation.ipynb) | Raising and lowering tensor indices, round-trip verification |
| [Kerr Black Hole](tutorials/kerr_black_hole.ipynb) | Full tensor pipeline on the Kerr metric, vacuum solution verification |
| [FLRW Cosmology](tutorials/cosmology_flrw.ipynb) | Stress-energy tensor, cosmological constant, Schouten tensor |

## Benchmarks: Gravica vs EinsteinPy

All benchmarks measured on the same machine. Median of 3 runs with GC disabled.

### Speedup Heatmap

![Speedup Heatmap](docs/bench_heatmap.png)

### Absolute Time Comparison

![Time Comparison](docs/bench_time_comparison.png)

### Summary

| Computation | Minkowski | Schwarzschild | FLRW |
|---|---|---|---|
| Christoffel | **33x** | **23x** | **23x** |
| Riemann | **91x** | **149x** | **147x** |
| Ricci | **72x** | **40x** | **296x** |
| Ricci Scalar | **472x** | **2021x** | **544x** |
| Einstein | **1391x** | **4342x** | **1029x** |

> Metric inverse is ~0.3–0.5x (Python cofactor overhead), but this is amortized by the massive speedups in downstream computations.

### Reproduce

```bash
uv run benchmarks/run_benchmarks.py    # Run benchmarks
uv run benchmarks/plot_benchmarks.py   # Generate charts
```

## Benchmarks: Symbolica vs Zym backend

Gravica can also run on [Zym](https://github.com/ToddZZF/zym) through the
upper-layer adapter in [`backends/zym_backend`](backends/zym_backend); setup
and validation scripts are in [`backends/zym`](backends/zym). The adapter
shadows the `symbolica` import, so neither Gravica's core nor Zym's source
needs to change.

Measurements use the same machine, metrics and benchmark script as above.
Each backend was run 6 times as a fresh process; each run is one warmup plus
the median of 3 timed runs with GC disabled. The charts show the median of the
6 invocation medians.

### Speedup Heatmap

![Symbolica vs Zym Speedup Heatmap](docs/bench_zym_heatmap.png)

### Absolute Time Comparison

![Symbolica vs Zym Time Comparison](docs/bench_zym_time_comparison.png)

### Summary

| Computation | Minkowski | Schwarzschild | FLRW |
|---|---|---|---|
| Metric Inverse | **2.41x** | **1.12x** | 0.93x |
| Christoffel | **2.29x** | **1.62x** | **1.33x** |
| Riemann | **2.05x** | **1.56x** | **1.45x** |
| Ricci | **1.63x** | 0.84x | **1.28x** |
| Ricci Scalar | **1.26x** | **1.40x** | 0.60x |
| Einstein | **2.35x** | **1.94x** | 0.88x |
| Weyl | **2.65x** | **2.27x** | **1.35x** |

> Values are `Symbolica / Zym`; greater than 1 means Zym is faster. The
> 21-row geometric mean is **1.47x** (Minkowski 2.04x, Schwarzschild 1.47x,
> FLRW 1.07x). All 1827 tensor components match Symbolica numerically, and the
> full test suite (77 tests, including Kerr and Reissner–Nordström) passes.

The complete report, including revision history and the remaining Zym feature
gaps, is in the Zym repository at
`docs/compare/benchmark-2026-12-03-gravica-zym-backend.md`.

### Reproduce

```bash
# Symbolica baseline (Gravica's default environment)
uv run python benchmarks/run_benchmarks.py

# Zym backend: Python 3.14 environment + optimized wheel, see
# backends/zym/README.md for the exact setup commands
PYTHONPATH=backends/zym_backend .venv-bench/bin/python benchmarks/run_benchmarks.py

# Charts (read benchmarks/results_zym_vs_symbolica.json; no Zym install needed)
uv run python benchmarks/plot_zym_comparison.py
```

## Architecture

```
MetricTensor → ChristoffelSymbols → RiemannTensor → RicciTensor → EinsteinTensor
                      ↓                   ↓              ↓       → WeylTensor
               GeodesicEquations   KretschnerScalar  SchoutenTensor
                                                              ↓
                                                     StressEnergyTensor
```

| Module | Computes |
|---|---|
| `metric.py` | $g_{ab}$, $g^{ab}$, $\det(g)$ |
| `christoffel.py` | $\Gamma^a_{\ bc} = g^{ad}\,\tfrac{1}{2}(\partial_b\,g_{ac} + \partial_c\,g_{ab} - \partial_a\,g_{bc})$ |
| `riemann.py` | $R^a_{\ bcd}$, $R_{abcd}$, $R^{abcd}$ |
| `ricci.py` | $R_{ab} = R^c_{\ acb}$, $R = g^{ab}\,R_{ab}$ |
| `einstein.py` | $G_{ab} = R_{ab} - \tfrac{1}{2}\,g_{ab}\,R$ |
| `weyl.py` | $C_{abcd}$ (Weyl conformal tensor) |
| `kretschner.py` | $K = R_{abcd}\,R^{abcd}$ (Kretschner scalar) |
| `geodesic.py` | $\ddot{x}^a + \Gamma^a_{\ bc}\,\dot{x}^b\,\dot{x}^c = 0$ |
| `schouten.py` | $S_{ab} = \tfrac{1}{n-2}\bigl(R_{ab} - \tfrac{R\,g_{ab}}{2(n-1)}\bigr)$ |
| `stress_energy.py` | $8\pi G\,T_{ab} = G_{ab} + \Lambda\,g_{ab}$ |
| `indexing.py` | Index raising / lowering for rank-2 tensors |

## Tests

```bash
uv run pytest
```

Verified properties:
- **Minkowski**: All tensors $= 0$
- **Schwarzschild**: $R_{ab} = 0$, $G_{ab} = 0$ (vacuum), $K = 12\,r_s^2/r^6$
- **Riemann symmetries**: $R^a_{\ bcd} = -R^a_{\ bdc}$
- **Christoffel known values**: $\Gamma^r_{\ tt} = r_s(r-r_s)/(2r^3)$
- **de Sitter / anti-de Sitter**: Ricci scalar matches analytic values
- **Geodesic equations**: Free particle in Minkowski
- **Index roundtrip**: Raise then lower recovers original tensor
- **EinsteinPy cross-validation**: Christoffel and Ricci match

## License

MIT
