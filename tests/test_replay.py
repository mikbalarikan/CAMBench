"""Tiny authored reference solids exercise replay without licensed task data."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from evaluator.replay import evaluate
from evaluator.geometry import _hit


def tool(**kwargs):
    model = dict(id="T", kind="flat", diameter_mm=2.0, flute_mm=6.0,
                 stickout_mm=10.0, holder_diameter_mm=5.0)
    model.update(kwargs)
    return model


def block(*positions, axis=(0, 0, 1), modes=None):
    modes = modes or ["start"] + ["cut"] * (len(positions) - 2) + ["rapid"]
    return [dict(tool="T", mode=m, xyz=list(xyz), axis=list(axis))
            for xyz, m in zip(positions, modes, strict=True)]


def plunge(x=0, bottom=0):
    return block((x, 0, 7), (x, 0, bottom), (x, 0, 7))


class Replay(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.ref()

    def ref(self, extra=(), *, axes=None, names=None):
        # 2 mm wide blind bore at the origin and an unrequested zone at x=1.8.
        samples = [(0, 0, 0.1, 3, 0), (0.2, 0.1, 1, 2, 0), (0.9, 0, 3, 3, 0),
                   (0, 0, -0.1, 1, 0), (1.1, 0, 2, 1, 0), (1.8, 0, 2, 0, 0)] + list(extra)
        data = np.array(samples)
        info = dict(points=data[:, :3], role=data[:, 3].astype("u1"),
                    region=data[:, 4].astype("i4"), stock=[[-5, -3, -1], [5, 3, 4]])
        if axes is not None:
            info["axes"] = axes
        if names is not None:
            info["names"] = names
        np.savez(self.path / "CAM-009.npz", **info)

    def replay(self, moves, cutter=None, **kw):
        result = evaluate("CAM-009", [cutter or tool()], moves, self.path, **kw)
        json.dumps(result, allow_nan=False)
        return result

    def rejected(self, result, text):
        self.assertEqual((result["status"], result["score"]), ("rejected", 0.0))
        self.assertIn(text, result["reasons"][0])

    def test_correct_plunge_and_retract(self):
        result = self.replay(plunge())
        self.assertEqual(result["score"], 100.0)
        self.assertEqual(result["metrics"]["completed_regions"], 1)
        self.assertEqual(result["metrics"]["cut_path_mm"], 7)

    def test_repeat_cut_does_not_increase_score(self):
        self.ref([(4, 0, 2, 2, 1), (4, 0, 0.1, 3, 1)])
        self.assertEqual(self.replay(plunge())["score"], 50.0)
        self.assertEqual(self.replay(plunge() * 3)["score"], 50.0)
        self.assertEqual(self.replay(plunge() + plunge(4))["score"], 100.0)

    def test_feature_weight_not_sample_count(self):
        self.ref([(4, 0, 2, 2, 1)] * 300 + [(4, 0, 0.1, 3, 1)])
        self.assertEqual(self.replay(plunge())["score"], 50.0)

    def test_partial_depth_loses_completion(self):
        result = self.replay(plunge(bottom=0.5))
        self.assertEqual(result["score"], 37.5)
        self.assertEqual(result["metrics"]["completed_regions"], 0)

    def test_gouge_and_private_debug(self):
        public = self.replay(plunge(bottom=-0.3))
        self.rejected(public, "protected")
        self.assertEqual(public["metrics"]["motion_line"], 2)
        self.assertNotIn("witness_xyz_mm", public["metrics"])
        debug = self.replay(plunge(bottom=-0.3), debug=True)
        self.assertEqual(debug["metrics"]["witness_xyz_mm"], [0, 0, -0.1])

    def test_rapid_is_sensitive_to_current_stock(self):
        rapid = plunge()
        rapid[1]["mode"] = "rapid"
        self.rejected(self.replay(rapid), "Rapid")
        self.assertEqual(self.replay(plunge() + rapid)["score"], 100.0)

    def test_continuous_ramp_between_endpoints(self):
        # Both endpoints miss the stock. The swept ramp must still catch a gouge.
        moves = block((-8, 0, 7), (-8, 0, 3), (8, 0, 0), (8, 0, 7))
        self.rejected(self.replay(moves), "protected")

    def test_unrequested_stock_does_not_score(self):
        self.rejected(self.replay(plunge(2.5)), "No requested")
        self.rejected(self.replay(plunge(0, 6)), "No requested")

    def test_clearance_on_start_and_exit(self):
        leg = plunge()
        leg[-1]["xyz"][2] = 3.9
        self.rejected(self.replay(leg), "End")
        self.rejected(self.replay(leg + plunge()), "End")
        leg = plunge()
        leg[0]["xyz"][2] = 3.9
        self.rejected(self.replay(leg), "Start")

    def test_axis_constraints(self):
        other = block((7, 0, 1), (-1, 0, 1), (7, 0, 1), axis=(1, 0, 0))
        self.ref(axes=[[0, 0, 1]])
        self.rejected(self.replay(other), "allowed setup")
        leg = plunge()
        leg[1]["axis"] = [1, 0, 0]
        self.rejected(self.replay(leg), "tool or axis")

    def test_first_setup_requires_real_contact(self):
        self.ref([(4, 0, 0.5, 2, 1), (4, 0, 1, 3, 1)])
        other = block((7, 0, 1), (3, 0, 1), (7, 0, 1), axis=(1, 0, 0))
        self.rejected(self.replay(plunge(bottom=6) + other), "First material")
        self.assertEqual(self.replay(plunge() + other)["score"], 100.0)

    def test_labels_do_not_publish_private_coordinates(self):
        self.ref(names=["Hole @ 14.33,15.82"])
        self.assertNotIn("14.33", json.dumps(self.replay(plunge())))
        self.assertIn("14.33", json.dumps(self.replay(plunge(), debug=True)))

    def test_oblique_setup_clearance_and_orientation(self):
        axis = np.array([0, 0.08715574, 0.9961947])
        axis /= np.linalg.norm(axis)
        self.ref(axes=[axis])
        start = (0, 3, 7)
        leg = block(start, (0, 0, 0), start, axis=axis)
        self.rejected(self.replay(leg), "First material")
        leg[0]["xyz"] = [0, 0, 4]
        self.rejected(self.replay(leg), "Start")

    def test_holder(self):
        short = tool(flute_mm=1, stickout_mm=1)
        self.rejected(self.replay(plunge(), short), "Holder")

    def test_shank_collision_and_prior_cut(self):
        short = tool(flute_mm=1)
        self.assertEqual(self.replay(plunge(), short)["score"], 100.0)
        unsafe = block((-8, 0, 7), (-8, 0, 0), (0, 0, 0), (0, 0, 7))
        self.rejected(self.replay(unsafe, short), "shank")

    def test_drill_cone_and_lateral_motion(self):
        drill = tool(kind="drill", tip_angle_deg=90)
        self.assertEqual(self.replay(plunge(), drill)["score"], 100.0)
        self.ref([(0.9, 0, 0.1, 1, 0)])  # outside conical tip, inside flat cutter
        self.assertEqual(self.replay(plunge(), drill)["score"], 100.0)
        self.rejected(self.replay(plunge()), "protected")
        unsafe = block((-8, 0, 7), (-8, 0, 0.2), (0, 0, 0.2), (0, 0, 7))
        self.rejected(self.replay(unsafe, drill), "lateral")

    def test_ball_apex_and_side(self):
        ball = tool(kind="ball")
        self.ref([(0.9, 0, 0.1, 1, 0)])
        self.assertEqual(self.replay(plunge(), ball)["score"], 100.0)
        self.rejected(self.replay(plunge()), "protected")
        self.ref([(0.6, 0, 0.3, 1, 0)])
        self.rejected(self.replay(plunge(), ball), "protected")
        self.assertEqual(self.replay(plunge(), tool(kind="drill", tip_angle_deg=90))["score"], 100.0)
        self.rejected(self.replay(plunge(), tool(kind="ball", flute_mm=0.9)), "flute")

    def test_ball_sweep_between_endpoints(self):
        ball = tool(kind="ball")
        self.ref([(2.5, 0, 0.3, 1, 0)])
        lateral = block((0, 0, 7), (0, 0, 0), (6, 0, 0), (6, 0, 7))
        self.rejected(self.replay(lateral, ball), "protected")

    def test_reused_stock_across_orthogonal_setups(self):
        # Cross the original bore with a *rapid* after cutting from +Z.
        other = block((-7, 0, 1), (0.35, 0, 1), (-7, 0, 1),
                      axis=(-1, 0, 0), modes=["start", "rapid", "rapid"])
        self.rejected(self.replay(other), "Rapid")
        self.assertEqual(self.replay(plunge() + other)["score"], 100.0)

    def test_work_limit(self):
        with patch("evaluator.replay.MAX_WORK", 2):
            self.rejected(self.replay(plunge()), "work limit")

    def test_bad_reference_is_not_failed_participant(self):
        (self.path / "CAM-009.npz").write_bytes(b"broken")
        with self.assertRaises(ValueError):
            self.replay(plunge())

    def test_continuous_hits_match_dense_oracle_away_from_boundary(self):
        rng = np.random.default_rng(17)
        ts = np.linspace(0, 1, 10001)
        for slope in (0.0, 1.4, -1.0):
            for _ in range(125):
                xyz = rng.uniform(-2.5, 2.5, 3)
                vel = rng.uniform(-3, 3, 3)
                x, y, z = xyz
                vx, vy, vz = vel
                hit = _hit(x, y, z, vx, vy, vz, vx*vx + vy*vy,
                           x*vx + y*vy, 0.0, 1.4, 1.0, slope)
                a, b, h = xyz[:, None] - vel[:, None] * ts
                allowed = h * slope if slope else 1.0
                if slope < 0.0:
                    allowed = np.sqrt(np.maximum(0, 1.0 - (h - 1.4)**2))
                clearance = np.minimum(np.minimum(h, 1.4 - h), allowed - np.hypot(a, b))
                if abs(clearance.max()) > 0.001:
                    self.assertEqual(hit, bool(np.any(clearance > 0)))


if __name__ == "__main__":
    unittest.main()
