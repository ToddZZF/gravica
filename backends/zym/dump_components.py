"""Dump every tensor component of the benchmark metrics as text.

Run once per backend (see ``backends/zym/run_validation.sh``).  The resulting
JSON is parsed and compared numerically by ``compare_components.py``.
"""

from __future__ import annotations

import json
import sys

from gravica.christoffel import ChristoffelSymbols
from gravica.einstein import EinsteinTensor
from gravica.ricci import RicciTensor, ricci_scalar
from gravica.riemann import RiemannTensor
from gravica.weyl import WeylTensor


def _metric(name):
    if name == "minkowski":
        from gravica.metrics.minkowski import minkowski

        return minkowski()
    if name == "schwarzschild":
        from gravica.metrics.schwarzschild import schwarzschild

        return schwarzschild()
    if name == "flrw":
        from gravica.metrics.flrw import flrw

        return flrw()
    raise ValueError(name)


def _grid(tensor, rank, n):
    if rank == 1:
        return [str(tensor)]
    if rank == 2:
        return [[str(tensor[a, b]) for b in range(n)] for a in range(n)]
    if rank == 3:
        return [
            [[str(tensor[a, b, c]) for c in range(n)] for b in range(n)]
            for a in range(n)
        ]
    if rank == 4:
        return [
            [
                [[str(tensor[a, b, c, d]) for d in range(n)] for c in range(n)]
                for b in range(n)
            ]
            for a in range(n)
        ]
    raise ValueError(rank)


def main(backend: str) -> None:
    out = {}
    for name in ("minkowski", "schwarzschild", "flrw"):
        metric = _metric(name)
        n = metric.dim
        christoffel = ChristoffelSymbols(metric)
        riemann = RiemannTensor(christoffel)
        ricci = RicciTensor(riemann)
        einstein = EinsteinTensor(ricci)
        weyl = WeylTensor(riemann, ricci)
        out[name] = {
            "christoffel": _grid(christoffel, 3, n),
            "riemann": _grid(riemann, 4, n),
            "ricci": _grid(ricci, 2, n),
            "ricci_scalar": str(ricci_scalar(ricci)),
            "einstein": _grid(einstein, 2, n),
            "weyl": _grid(weyl, 4, n),
        }
        print(f"dumped {name}", file=sys.stderr)

    path = f"backends/zym/components-{backend}.json"
    with open(path, "w") as fh:
        json.dump(out, fh)
    print(f"wrote {path}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
