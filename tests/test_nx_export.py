from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from evaluator import validation as v
from tools import nx_export as nx
from tools.nx_clsf import arc, operation

HEADER = """TOOL PATH/FACE,TOOL,T01
TLDATA/MILL,4,0,50,0,0
MSYS/10,20,30,1,0,0,0,0,-1
RAPID
GOTO/1,0,20,0,0,1
"""
ROW = dict(name="FACE", tool="T01", tool_length_mm=50, diameter=4, flute_mm=12, length_mm=20)
MOUNT = dict(stickout_mm=22, holder_diameter_mm=25)


def fixture(tmp_path, text=HEADER+"GOTO/1,0,0\nEND-OF-PATH"):
    f = tmp_path / "op001.cls"
    f.write_text(text)
    return f


def sample(tmp_path):
    op = operation(fixture(tmp_path), ROW, MOUNT, .004)
    return dict(id="CAM-001", units="mm", frame="absolute STEP XYZ", operations=[op])


def test_transform_and_stable_zip(tmp_path):
    data = sample(tmp_path)
    op = data["operations"][0]
    assert op["points"] == [[11, 0, 30, True], [11, 20, 30, False]]
    assert op["axis"] == [0, -1, 0]
    blob, report = nx.build([data], "Test", "NX", False)
    assert blob == nx.build([data], "Test", "NX", False)[0]
    assert report["moves"] == 2
    meta, entries = v.parse(blob)
    assert meta["version"] == "0.2" and meta["human_in_loop"] is False
    assert [m["mode"] for m in entries["CAM-001"][1]] == ["start", "cut"]
    assert set(ZipFile(BytesIO(blob)).namelist()) == {"meta.json","CAM-001/tools.json","CAM-001/motion.jsonl"}


def test_drill(tmp_path):
    text = HEADER.replace("MILL,4,0,50,0,0", "DRILL,MILL,4,0,50,118,12")
    text += "CYCLE/DRILL,CLEAR,3,FEDTO,-6,RTRCTO,AUTO,MMPM,270\nGOTO/1,0,0\nCYCLE/OFF\nEND-OF-PATH"
    op = operation(fixture(tmp_path, text), dict(ROW, length_mm=52), MOUNT, .004)
    assert op["type"] == "drill" and op["point_angle"] == 118
    assert [p[1:] for p in op["points"]] == [[0,30,True],[17,30,True],[26,30,False],
                                              [17,30,True],[0,30,True]]


def test_helix():
    fields = "0,0,-4,0,0,-1,1,0,0,0,0,TIMES,2".split(",")
    pts = list(arc([1,0,0], [1,0,-4], fields, .004, .02))
    assert len(pts) == 70
    assert pts[0][1] > 0 and abs(pts[-1][2]+4) < .06


@pytest.mark.parametrize("change", ["duplicate", "partial", "bad_id", "bad_frame", "gouge", "rapid", "nonfinite"])
def test_reject(tmp_path, change):
    data = sample(tmp_path)
    op = data["operations"][0]
    if change == "bad_id":
        data["id"] = "../CAM-001"
    if change == "bad_frame":
        data["frame"] = "local"
    if change == "gouge":
        op["gouges"] = 1
    if change == "rapid":
        op["points"][-1][-1] = "False"
    if change == "nonfinite":
        op["points"][0][0] = float("nan")
    with pytest.raises(ValueError):
        nx.build([data]*(2 if change == "duplicate" else 1), "Test", "NX", True, change == "partial")


@pytest.mark.parametrize("cmd", ["UNITS/INCH", "GOTO/1,2,3,1,0,0", "CYCLE/TAP", "CIRCLE/0", "UNKNOWN/1"])
def test_bad_cls(tmp_path, cmd):
    with pytest.raises(ValueError):
        operation(fixture(tmp_path, HEADER+cmd+"\nEND-OF-PATH"), ROW, MOUNT, .004)


def test_stream_boundaries(tmp_path, monkeypatch):
    data = sample(tmp_path)
    cases = [dict(data, id=tid) for tid in v.TASKS]
    assert v.TOTAL_MOVES == v.TASK_MOVES * 10 == 1_000_000
    blob, _ = nx.build(cases, "Test", "NX", True, True)
    monkeypatch.setattr(v, "TASK_MOVES", 2)
    monkeypatch.setattr(v, "TOTAL_MOVES", 20)
    assert len(v.parse(blob)[1]) == 10
    monkeypatch.setattr(v, "TOTAL_MOVES", 19)
    with pytest.raises(v.Invalid, match="CAM-050.*Archive exceeds"):
        v.parse(blob)
    monkeypatch.setattr(v, "TASK_MOVES", 1)
    with pytest.raises(v.Invalid, match="CAM-001.*Task exceeds"):
        v.parse(blob)


def test_roundtrip_capture(tmp_path):
    fixture(tmp_path)
    (tmp_path / "capture.json").write_text(json.dumps([dict(ROW, file="op001.cls")]))
    settings = dict(id="CAM-001", chord_mm=.004, tools={"T01": MOUNT})
    assert nx.native(tmp_path, settings) == sample(tmp_path)
    with pytest.raises(v.Invalid, match="assembly data"):
        nx.native(tmp_path, dict(settings, tools={}))
