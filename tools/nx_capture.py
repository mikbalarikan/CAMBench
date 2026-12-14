"""NX 2206 batch journal for CAMBench. Run via tools/nx_export.py in a fresh session."""
import json
from pathlib import Path
import sys
import traceback

import NXOpen
import NXOpen.CAM as CAM


def navigator(setup, view):
    def walk(group):
        for item in group.GetMembers() or []:
            if setup.IsOperation(item):
                yield item, group
            elif setup.IsGroup(item):
                yield from walk(item)
    return walk(setup.GetRoot(view))


def capture(part_path, target):
    session = NXOpen.Session.GetSession()
    options = session.Parts.LoadOptions
    options.UsePartialLoading = False
    options.ComponentsToLoad = NXOpen.LoadOptions.LoadComponents.All
    part, status = session.Parts.OpenBaseDisplay(str(part_path))
    try:
        if status.NumberUnloadedParts:
            raise ValueError("Part has unloaded dependencies.")
    finally:
        status.Dispose()
    if part.PartUnits != NXOpen.BasePart.Units.Millimeters:
        raise ValueError("Only metric projects are supported.")
    if not session.IsCamSessionInitialized():
        session.CreateCamSession()
    setup = part.CAMSetup
    tools = {op.Tag: tool for op, tool in navigator(setup, CAM.CAMSetup.View.MachineTool)}
    rows = []
    for op, _ in navigator(setup, CAM.CAMSetup.View.ProgramOrder):
        if (not op.AskPathExists() or op.GetStatus() != CAM.CAMObject.Status.Complete
                or op.GetToolpathCuttingLength() <= 0):
            raise ValueError("Regenerate and save this operation first: " + op.Name)
        tool = tools[op.Tag]
        builder = setup.CAMGroupCollection.CreateMillToolBuilder(tool)
        try:
            flute = builder.TlFluteLnBuilder.Value
            diameter = builder.TlDiameterBuilder.Value
            length = builder.TlHeightBuilder.Value
        finally:
            builder.Destroy()
        output = target / ("op%03d.cls" % (len(rows) + 1))
        setup.OutputClsf([op], "CLSF_STANDARD", str(output), CAM.CAMSetup.OutputUnits.Metric)
        rows.append(dict(name=op.Name, tool=tool.Name, flute_mm=flute, diameter=diameter,
                         tool_length_mm=length, length_mm=op.GetToolpathLength(), file=output.name))
    if not rows or len({op["name"] for op in rows}) != len(rows):
        raise ValueError("Expected distinct saved CAM operations.")
    return rows


if __name__ == "__main__":
    dest = Path(sys.argv[2])
    try:
        result = capture(Path(sys.argv[1]), dest)
        (dest / "capture.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    except Exception:
        (dest / "error.txt").write_text(traceback.format_exc(), encoding="utf8")
        raise
