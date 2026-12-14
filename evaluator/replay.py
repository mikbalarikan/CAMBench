"""CAMBench fixed-axis stock replay. Inputs must pass evaluator.validation.parse first."""
from __future__ import annotations

from math import cos, radians, tan
from pathlib import Path
import re

import numpy as np

from . import geometry as geo
from .validation import TASK_MOVES

# Deterministic CPU and memory bounds in addition to worker-level isolation.
MAX_WORK = 1_200_000_000
MAX_SAMPLES = 1_000_000
MAX_INDEXED_SAMPLES = 12_000_000
COS_LIMIT = cos(radians(1.0))
VOLUME_GOAL = 0.98
WITNESS_GOAL = 0.95
# Signed one-based coordinate axes from the published first setups.
FIRST_AXIS = {
    "CAM-001": 2, "CAM-002": 3, "CAM-003": 3, "CAM-004": 3, "CAM-005": 1,
    "CAM-006": 2, "CAM-007": 2, "CAM-008": 2, "CAM-009": 3, "CAM-010": -3,
    "CAM-011": 3, "CAM-012": 1, "CAM-013": 1, "CAM-014": -1, "CAM-015": 3,
    "CAM-016": 3, "CAM-017": 3, "CAM-018": 3, "CAM-019": 2, "CAM-020": 3,
    "CAM-021": 3, "CAM-022": 1, "CAM-023": 3, "CAM-024": 3, "CAM-025": 1,
    "CAM-026": -1, "CAM-027": 3, "CAM-028": 3, "CAM-029": 1, "CAM-030": 1,
    "CAM-031": 1, "CAM-032": 1, "CAM-033": 1, "CAM-034": 1, "CAM-035": 3,
    "CAM-036": 1, "CAM-037": 2, "CAM-038": 2, "CAM-039": 3, "CAM-040": -2,
    "CAM-041": 2, "CAM-042": 1, "CAM-043": 2, "CAM-044": 2, "CAM-045": 2,
    "CAM-046": -2, "CAM-047": 3, "CAM-048": 3, "CAM-049": -3, "CAM-050": 3,
}

ERRORS = {
    geo.GOUGE: "Cutter entered protected part material.",
    geo.RAPID: "Rapid motion entered remaining stock.",
    geo.SHANK: "Non-cutting shank entered remaining stock.",
    geo.HOLDER: "Holder entered remaining stock.",
    geo.DRILL_SIDE: "Drill cut new material during lateral motion.",
    geo.BUDGET: "Replay work limit exceeded.",
}


def _reference(task_id, directory):
    if not re.fullmatch(r"CAM-[0-9]{3}", task_id):
        raise ValueError("Invalid reference identifier.")
    with np.load(Path(directory) / (task_id + ".npz"), allow_pickle=False) as ref:
        points = np.ascontiguousarray(ref["points"], dtype=np.float64)
        role = np.ascontiguousarray(ref["role"])
        region = np.ascontiguousarray(ref["region"])
        stock = np.asarray(ref["stock"], dtype=np.float64)
        axes = np.asarray(ref.get("axes", np.vstack((np.eye(3), -np.eye(3)))), dtype=float)
        names = ref["names"].tolist() if "names" in ref else None
    n = len(points)
    if not (0 < n <= MAX_SAMPLES and points.shape == (n, 3)
            and role.shape == region.shape == (n,) and role.dtype.kind in "iu"
            and region.dtype.kind in "iu" and np.isfinite(points).all()
            and stock.shape == (2, 3) and np.isfinite(stock).all()
            and (stock[0] < stock[1]).all()
            and (points.min(axis=0) >= stock[0] - 0.001).all()
            and (points.max(axis=0) <= stock[1] + 0.001).all()
            and axes.ndim == 2 and axes.shape[1] == 3 and len(axes)
            and np.allclose(np.linalg.norm(axes, axis=1), 1.0, rtol=1e-5, atol=0)
            and role.min() >= 0 and role.max() == 3
            and all(np.any(role == j) for j in (1, 2, 3))):
        raise ValueError("Invalid reference sample set.")
    active = region[role >= 2]
    if active.min() < 0 or active.max() >= 4096:
        raise ValueError("Invalid reference region index.")
    size = int(active.max()) + 1
    if names is None:
        names = [str(i) for i in range(size)]
    if len(names) != size or not all(isinstance(name, str) for name in names):
        raise ValueError("Invalid region name table.")
    return points, role, region.astype(np.int32), stock, axes / np.linalg.norm(
        axes, axis=1, keepdims=True), names


def _scoring(removed, role, region, names, metrics):
    coverage, total = [], []
    for code in (2, 3):
        relevant = role == code
        count = np.bincount(region[relevant], minlength=len(names))
        hits = np.bincount(region[relevant & removed], minlength=len(names))
        total.append(count)
        coverage.append(hits / np.maximum(count, 1))
    volumes, dims = coverage
    if not np.all(total[0] + total[1] > 0):
        raise ValueError("Empty scoring region.")
    done = ((volumes >= VOLUME_GOAL) | (total[0] == 0)) & (
        (dims >= WITNESS_GOAL) | (total[1] == 0))
    completion = float(done.mean())
    witness = float(dims[total[1] > 0].mean())
    cleared = float(volumes[total[0] > 0].mean())
    metrics.update(
        regions=len(names), completed_regions=int(done.sum()),
        completion=round(completion, 6), witness_coverage=round(witness, 6),
        removal_coverage=round(cleared, 6),
        completion_points=round(45 * completion, 4),
        accuracy_points=round(35 * witness, 4),
        removal_points=round(20 * cleared, 4),
    )
    # Limit public report size even on densely drilled plates. Never emit
    # reference coordinates, collision witnesses or untrusted user strings.
    worst = np.argsort(np.where(total[0], volumes, 1) + np.where(total[1], dims, 1),
                       kind="stable")
    metrics["lowest_regions"] = [
        dict(name=names[i], complete=bool(done[i]),
             removal=round(float(volumes[i]), 4) if total[0][i] else None,
             dimensional=round(float(dims[i]), 4) if total[1][i] else None)
        for i in worst[:5]
    ]
    return round(45 * completion + 35 * witness + 20 * cleared, 4)


def evaluate(task_id, tools, moves, reference_dir, *, debug=False):
    """Replay one parsed task. Setup or sampled collisions score zero.

    Reference errors propagate to the worker as infrastructure failures.
    The worker should call the ZIP validation layer before this function.
    """
    metrics = {"moves": len(moves)}

    def reject(reason, line=None):
        if line is not None:
            metrics["motion_line"] = int(line)
        return {"status": "rejected", "score": 0.0, "metrics": metrics, "reasons": [reason]}

    if not moves or moves[0]["mode"] != "start":
        return reject("A starting point and cutting motion are required.")
    if len(moves) > TASK_MOVES:
        return reject("Too many motion records.")
    starts = [i for i, m in enumerate(moves) if m["mode"] == "start"]
    if len(starts) > 512:
        return reject("Too many operation blocks.")
    points, role, region, stock, axes, names = _reference(task_id, reference_dir)
    tools_by_id = {}
    for t in tools:
        rad = t["diameter_mm"] / 2
        drill = t["kind"] == "drill"
        angle = t.get("tip_angle_deg", 180)
        tip = rad / tan(radians(angle * 0.5)) if drill and angle < 180 else 0.0
        if t["kind"] == "ball":
            tip = rad
        if tip > t["flute_mm"]:
            return reject("Tool tip is longer than the stated flute length.")
        tools_by_id[t["id"]] = np.array(
            [rad, t["flute_mm"], t["stickout_mm"], t["holder_diameter_mm"] / 2,
             0.0 if tip < geo.EPS else tip, int(drill)], dtype=np.float64,
        )
    removed = np.zeros(len(points), dtype=np.bool_)
    work = 0
    indexes = {}
    first_contact = False
    cut_mm = rapid_mm = 0.0
    metrics["blocks"] = len(starts)
    for start, end in zip(starts, starts[1:] + [len(moves)]):
        move = moves[start]
        raw_axis = tuple(move["axis"])
        if end - start < 2:
            return reject("Empty operation.", start + 1)
        if raw_axis not in indexes:
            if len(indexes) >= 32 or (len(indexes) + 1) * len(points) > MAX_INDEXED_SAMPLES:
                return reject("Too many distinct setup frames.", start + 1)
            axis = np.asarray(raw_axis, dtype=float)
            norm = np.linalg.norm(axis)
            if abs(norm - 1) > 1e-5:
                return reject("Axis must be a unit vector.", start + 1)
            axis /= norm
            if np.max(axes @ axis) < COS_LIMIT - 1e-12:
                return reject("Axis is outside the allowed setup directions.", start + 1)
            frame = geo.basis(axis)
            clearance = np.maximum(stock[0] * axis, stock[1] * axis).sum()
            indexes[raw_axis] = frame, clearance, geo.grid(points, frame)
        frame, clearance, index = indexes[raw_axis]
        block = moves[start:end]
        if any(m["tool"] != move["tool"] or tuple(m["axis"]) != raw_axis
               or m["mode"] not in ("cut", "rapid") for m in block[1:]):
            return reject("A tool or axis change needs a new start.", start + 1)
        coords = np.asarray([m["xyz"] for m in block], dtype=np.float64) @ frame.T
        if not np.isfinite(coords).all():
            return reject("Non-finite coordinate.", start + 1)
        if coords[0, 2] < clearance - geo.EPS:
            return reject("Start does not clear the original stock.", start + 1)
        if coords[-1, 2] < clearance - geo.EPS:
            return reject("End does not clear the original stock.", end)
        rapid = np.array([m["mode"] == "rapid" for m in block], dtype=np.bool_)
        lengths = np.linalg.norm(np.diff(coords, axis=0), axis=1)
        cut_mm += float(lengths[~rapid[1:]].sum())
        rapid_mm += float(lengths[rapid[1:]].sum())
        code, segment, witness, cost = geo.sweep(
            coords, rapid, tools_by_id[move["tool"]], removed, role, MAX_WORK - work, *index)
        work += int(cost)
        if code != geo.PASS:
            if debug and witness >= 0:
                metrics["witness_xyz_mm"] = points[witness].round(5).tolist()
            return reject(ERRORS[code], start + segment + 1)
        if not first_contact and removed.any():
            axis_id = FIRST_AXIS.get(task_id)
            if axis_id and np.sign(axis_id) * frame[2, abs(axis_id) - 1] < COS_LIMIT - 1e-12:
                return reject("First material contact uses the wrong setup axis.", start + 1)
            first_contact = True

    metrics.update(orientations=len(indexes), cut_path_mm=round(cut_mm, 4),
                   rapid_path_mm=round(rapid_mm, 4))
    if cut_mm < geo.EPS or not np.any(removed & (role >= 2)):
        return reject("No requested material removal detected.")
    labels = names if debug else [f"{i + 1} · {name.split(' @ ')[0]}" for i, name in enumerate(names)]
    score = _scoring(removed, role, region, labels, metrics)
    return {"status": "ok", "score": score, "metrics": metrics, "reasons": []}
