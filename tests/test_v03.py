"""Regression cases for suite boundaries, leaderboards and tilted drilling."""
import pytest

import server
from evaluator import validation as v
from evaluator.replay import FIRST_AXIS
from tools import nx_export as nx
from tools.nx_clsf import operation


def test_modes_have_separate_places(tmp_path):
    store = server.Store(tmp_path, "example")
    for index in range(4):
        assisted = bool(index % 2)
        data = dict(human_in_loop=assisted, agent="Trial", backend="Fixture",
                    suite="extended" if index >= 2 else "core")
        owner = "example" if index < 3 else "other"
        assert store.admit(owner, True, data, str(index))
        store.update(str(index), {"status": "done", "score": index})
    for i in range(4):
        assert [row["score"] for row in store.leaders(i >= 2, bool(i % 2))] == [i]


def test_explicit_extended_suite():
    assert len(FIRST_AXIS) == len(v.EXTENDED) == 50
    assert set(FIRST_AXIS) == set(v.EXTENDED)
    assert FIRST_AXIS["CAM-014"] == -1
    assert FIRST_AXIS["CAM-040"] == -2
    assert FIRST_AXIS["CAM-010"] == -3
    op = dict(name="OP", type="flat", diameter=3, flute_mm=6, stickout_mm=8,
              holder_diameter_mm=10, axis=[0, 0, 1], points=[[0,0,2,True],[0,0,1,False]])
    cases = [dict(id=t, units="mm", frame="absolute STEP XYZ", operations=[op]) for t in v.EXTENDED]
    with pytest.raises(v.Invalid):
        nx.build(cases, "Agent", "Fixture", False)
    blob, info = nx.build(cases, "Agent", "Fixture", False, complete=True, extended=True)
    meta, tasks = v.parse(blob)
    assert info["moves"] == 100
    assert v.suite(meta) == tuple(tasks) == v.EXTENDED
    with pytest.raises(v.Invalid):
        nx.build(cases[:-1], "Agent", "Fixture", False, complete=True, extended=True)
    with pytest.raises(v.Invalid):
        v._metadata(dict(meta, suite="bogus"))


def test_tilted_drill_axial_transform(tmp_path):
    path = tmp_path / "drill.cls"
    path.write_text("""TOOL PATH/TEST,TOOL,T1
TLDATA/DRILL,MILL,5,0,50,90,12
MSYS/1,2,3,1,0,0,0,0.9961947,-0.0871557
RAPID
GOTO/1,48.7811,-1.4865
GOTO/1,48.7811,-6.9865
END-OF-PATH""")
    row = dict(name="TEST", tool="T1", tool_length_mm=50, diameter=5, flute_mm=12, length_mm=5.5)
    result = operation(path, row, dict(stickout_mm=24, holder_diameter_mm=24), .004)
    a, b = result["points"]
    _, y, z = result["axis"]
    assert abs((b[1]-a[1])*z-(b[2]-a[2])*y) < 1e-8
    assert abs((round(b[1],5)-round(a[1],5))*z-(round(b[2],5)-round(a[2],5))*y) > 1e-6
