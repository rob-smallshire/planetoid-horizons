"""Deterministic random numbers.

We deliberately use only ``random.Random.random()`` (the Mersenne Twister
stream, which CPython guarantees to be stable across versions for a given
integer seed) and derive every distribution ourselves. ``random.gauss`` and
friends are avoided because their algorithms are not part of that guarantee.

Floating-point transcendental functions (``math.sin`` etc.) come from the
platform libm, so bit-exact reproduction of a *scene* from a *seed* is only
guaranteed on a given platform. The scene file itself (which stores every
double in round-trippable form) is therefore the authoritative input to the
exact construction; see docs/geometry/construction.md.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Any


class Rng:
    def __init__(self, seed: int):
        self._r = random.Random(int(seed))

    def uniform(self, lo: float = 0.0, hi: float = 1.0) -> float:
        return lo + (hi - lo) * self._r.random()

    def normal(self) -> float:
        # Box-Muller; u1 in (0, 1] to avoid log(0).
        u1 = 1.0 - self._r.random()
        u2 = self._r.random()
        return math.sqrt(-2.0 * math.log(u1)) * math.cos(2.0 * math.pi * u2)

    def chance(self, p: float) -> bool:
        return self._r.random() < p

    def unit_vector(self) -> tuple[float, float, float]:
        """Uniformly distributed direction (Archimedes' hat-box theorem)."""
        z = self.uniform(-1.0, 1.0)
        phi = self.uniform(0.0, 2.0 * math.pi)
        s = math.sqrt(max(0.0, 1.0 - z * z))
        return (s * math.cos(phi), s * math.sin(phi), z)

    def fork(self) -> "Rng":
        """An independent stream, so that adding draws to one stage of the
        generator does not perturb the draws of later stages."""
        return Rng(int(self._r.random() * 2**53))


@dataclass(frozen=True)
class Distribution:
    """A configurable scalar distribution.

    kinds:
      ``constant``  {value}
      ``uniform``   {min, max}
      ``lognormal`` {median, sigma, [min], [max]}  (clamped by resampling)
    """

    kind: str
    params: dict[str, float]

    @staticmethod
    def from_json(obj: Any) -> "Distribution":
        if isinstance(obj, (int, float)):
            return Distribution("constant", {"value": float(obj)})
        kind = obj["kind"]
        params = {k: float(v) for k, v in obj.items() if k != "kind"}
        return Distribution(kind, params)

    def to_json(self) -> dict[str, Any]:
        return {"kind": self.kind, **self.params}

    def sample(self, rng: Rng) -> float:
        p = self.params
        if self.kind == "constant":
            return p["value"]
        if self.kind == "uniform":
            return rng.uniform(p["min"], p["max"])
        if self.kind == "lognormal":
            lo = p.get("min", 0.0)
            hi = p.get("max", math.inf)
            for _ in range(1000):
                x = p["median"] * math.exp(p["sigma"] * rng.normal())
                if lo <= x <= hi:
                    return x
            raise ValueError(f"lognormal distribution {p} rejects everything")
        raise ValueError(f"unknown distribution kind {self.kind!r}")
