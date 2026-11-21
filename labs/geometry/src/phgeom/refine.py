"""Minimum-feature-size refinement of a procedural planetoid.

A local search over generator choices, with the exact construction in the
loop:

    state: key -> accepted perturbation attempt (absent: the base draw)

    repeat:
      build(state) -> small features, each with its owners (generator keys)
      pick at most one owner per feature, such that no two picked keys own a
        common feature (so each key's effect can be judged on its own)
      try a fresh, small perturbation attempt for every picked key
      build(trial) -> keep each key's attempt only if the number of small
        features it owns went down; otherwise revert that key
      if the reconciled state has more small features than before the round,
        revert the whole round (the total never increases)

Perturbations are small and escalate with the attempt number (see
``scene._perturb_shape``): re-rolling a pyramid outright gives it as many
near-coincidences as it had before, so blind re-rolls do not converge.

Only generator choices change; the exact kernel is untouched. Inner builds
use ``phbrep --fast``. The final model is built and validated in full. The
accepted perturbation table is stored in the scene's params, so the refined
planetoid is reproducible from (seed, params) alone.
"""

from __future__ import annotations

import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from .features import Feature, find_features, summarise
from .scene import Scene, generate_planetoid
from .validate import Brep

DEFAULT_MIN_FEATURE = 2e-3  # in units of R
DEFAULT_MIN_TURN_DEG = 1.0
DEFAULT_MAX_ROUNDS = 100

_PRIORITY = {"s": 0, "f": 1, "p": 2}  # most local first


@dataclass
class RefineResult:
    scene: Scene
    brep_filepath: Path
    features: list[Feature]
    history: list[dict[str, Any]]

    @property
    def converged(self) -> bool:
        return not self.features


def _ownership(features: list[Feature]) -> Counter:
    c: Counter = Counter()
    for f in features:
        for o in f.owners:
            c[o] += 1
    return c


def pick_keys(features: list[Feature], attempts: dict[str, int]) -> list[str]:
    """One owner per feature, smallest features first, never two keys that
    co-own a feature."""
    picked: list[str] = []
    blocked: set[str] = set()
    for ft in sorted(features, key=lambda f: f.size):
        if not ft.owners or any(o in blocked for o in ft.owners):
            continue
        key = min(ft.owners, key=lambda o: (attempts.get(o, 0), _PRIORITY[o[0]], o))
        picked.append(key)
        blocked.update(ft.owners)
    # Keys co-owning features with picked keys must not be picked later.
    for ft in features:
        if any(o in picked for o in ft.owners):
            blocked.update(ft.owners)
    return picked


def run_phbrep(phbrep_filepath: Path, scene_filepath: Path, brep_filepath: Path, fast: bool) -> int:
    cmd = [str(phbrep_filepath), str(scene_filepath), "-o", str(brep_filepath), "--quiet"]
    if fast:
        cmd.append("--fast")
    return subprocess.run(cmd, capture_output=True, text=True).returncode


def refine(
    seed: int,
    params: dict[str, Any],
    name: str,
    work_dirpath: Path,
    phbrep_filepath: Path,
    min_feature: float = DEFAULT_MIN_FEATURE,
    min_turn_deg: float = DEFAULT_MIN_TURN_DEG,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    log: Callable[[str], None] = print,
) -> RefineResult:
    scene_filepath = work_dirpath / f"{name}.scene.json"
    brep_filepath = work_dirpath / f"{name}.brep.json"

    def evaluate(perturb: dict[str, int]) -> list[Feature]:
        scene = generate_planetoid(seed, dict(params, perturb=perturb), name=name)
        scene.save(scene_filepath)
        code = run_phbrep(phbrep_filepath, scene_filepath, brep_filepath, fast=True)
        if code not in (0, 3):
            raise RuntimeError(f"{name}: exact construction failed (exit {code}) with perturbations {perturb}")
        return find_features(Brep.load(brep_filepath), min_feature, min_turn_deg)

    state: dict[str, int] = dict(params.get("perturb", {}))
    attempts: dict[str, int] = dict(state)
    feats = evaluate(state)
    history = [{"round": 0, **summarise(feats), "accepted": 0, "tried": 0}]
    log(f"  refine {name}: {len(feats)} small features initially")
    for rnd in range(1, max_rounds + 1):
        if not feats:
            break
        before = _ownership(feats)
        keys = pick_keys(feats, attempts)
        if not keys:
            break
        trial = dict(state)
        for k in keys:
            attempts[k] = attempts.get(k, 0) + 1
            trial[k] = attempts[k]
        trial_feats = evaluate(trial)
        after = _ownership(trial_feats)
        accepted = [k for k in keys if after[k] < before[k]]
        candidate = dict(state)
        for k in accepted:
            candidate[k] = trial[k]
        cand_feats = trial_feats if len(accepted) == len(keys) else evaluate(candidate)
        # Keys were judged while their neighbours were also changing; if the
        # reconciled state is worse overall, keep none of this round's changes.
        if len(cand_feats) <= len(feats):
            state, feats = candidate, cand_feats
        else:
            accepted = []
        history.append({"round": rnd, **summarise(feats), "accepted": len(accepted), "tried": len(keys)})
        log(f"  refine {name} round {rnd}: tried {len(keys)}, accepted {len(accepted)} -> {len(feats)} small features")

    scene = generate_planetoid(seed, dict(params, perturb=state), name=name)
    scene.params["refinement"] = {
        "min_feature": min_feature,
        "min_turn_deg": min_turn_deg,
        "rounds": len(history) - 1,
        "converged": not feats,
        "remaining_features": len(feats),
        "perturbed": len(state),
    }
    scene.save(scene_filepath)
    code = run_phbrep(phbrep_filepath, scene_filepath, brep_filepath, fast=False)
    if code != 0:
        raise RuntimeError(f"{name}: final exact construction failed validation (exit {code})")
    return RefineResult(scene, brep_filepath, feats, history)


# ---------------------------------------------------------------------------
# Stored refinements
# ---------------------------------------------------------------------------
#
# Refinement is deterministic but takes minutes for a large planetoid, so the
# accepted perturbation table is stored (committed) under
# labs/geometry/refinements/. A stored table is reused only if the seed, the
# base params and the thresholds all match; the result is always rebuilt,
# fully validated and re-checked for small features.

REFINEMENTS_DIRPATH = Path(__file__).resolve().parents[2] / "refinements"


def _base_params(params: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in params.items() if k not in ("perturb", "refinement")}


def load_or_refine(
    seed: int,
    params: dict[str, Any],
    name: str,
    work_dirpath: Path,
    phbrep_filepath: Path,
    min_feature: float = DEFAULT_MIN_FEATURE,
    min_turn_deg: float = DEFAULT_MIN_TURN_DEG,
    max_rounds: int = DEFAULT_MAX_ROUNDS,
    log: Callable[[str], None] = print,
) -> RefineResult:
    import json

    record_filepath = REFINEMENTS_DIRPATH / f"{name}.json"
    base = _base_params(params)
    if record_filepath.exists():
        rec = json.loads(record_filepath.read_text())
        if (rec["seed"], rec["params"], rec["min_feature"], rec["min_turn_deg"]) == (seed, base, min_feature, min_turn_deg):
            log(f"  refine {name}: reusing stored perturbation table ({len(rec['perturb'])} entries)")
            scene_filepath = work_dirpath / f"{name}.scene.json"
            brep_filepath = work_dirpath / f"{name}.brep.json"
            scene = generate_planetoid(seed, dict(base, perturb=rec["perturb"]), name=name)
            scene.params["refinement"] = rec["refinement"]
            scene.save(scene_filepath)
            if run_phbrep(phbrep_filepath, scene_filepath, brep_filepath, fast=False) != 0:
                raise RuntimeError(f"{name}: stored refinement no longer builds validly")
            feats = find_features(Brep.load(brep_filepath), min_feature, min_turn_deg)
            return RefineResult(scene, brep_filepath, feats, rec["history"])
        log(f"  refine {name}: stored table is for different inputs; refining afresh")
    result = refine(seed, base, name, work_dirpath, phbrep_filepath, min_feature, min_turn_deg, max_rounds, log)
    REFINEMENTS_DIRPATH.mkdir(exist_ok=True)
    record = {
        "name": name,
        "seed": seed,
        "params": base,
        "min_feature": min_feature,
        "min_turn_deg": min_turn_deg,
        "perturb": dict(sorted(result.scene.params.get("perturb", {}).items())),
        "refinement": result.scene.params["refinement"],
        "history": result.history,
    }
    record_filepath.write_text(json.dumps(record, indent=1) + "\n")
    return result
