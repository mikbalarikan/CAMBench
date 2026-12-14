"""Make a deterministic CAMBench ZIP from saved NX projects or absolute motion JSON."""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluator.validation import (SCHEMA, TASKS, EXTENDED, TASK_MOVES, ZIP_LIMIT,
                                  DECODED_LIMIT, check, decode, iter_submission)
from tools.nx_clsf import operation


def capture(part, dest, runner):
    """Invoke a clean batch session. No changes to the design or saved operations."""
    executable = runner or shutil.which("run_journal.exe")
    if not executable and os.environ.get("UGII_BASE_DIR"):
        executable = Path(os.environ["UGII_BASE_DIR"]) / "NXBIN" / "run_journal.exe"
    check(executable and Path(executable).is_file(), "Pass --runner with the path to run_journal.exe.")
    part = part.resolve(strict=True)
    check(part.suffix.lower() == ".prt", "Expected a saved NX .prt file.")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for k in ("UGII_STARTUP_MACRO", "UGII_CUSTOM_DIRECTORY_FILE", "PYTHONPATH", "PYTHONHOME"):
        env.pop(k, None)
    script = Path(__file__).resolve().with_name("nx_capture.py")
    result = subprocess.run([str(Path(executable).resolve()), str(script), "-args", str(part), str(dest)],
                            cwd=dest, env=env, timeout=900, capture_output=True)
    if (dest / "error.txt").exists():
        raise ValueError((dest / "error.txt").read_text(encoding="utf8").strip())
    check(result.returncode == 0 and (dest / "capture.json").exists(),
          f"NX capture failed (exit {result.returncode}). Check NX installation and license.")


def native(folder, settings):
    data = decode((folder / "capture.json").read_bytes())
    tools = settings["tools"]
    check(set(tools) == {r["tool"] for r in data}, "Supply assembly data for exactly the tools in use.")
    ops = []
    for i, row in enumerate(data, 1):
        check(row["file"] == f"op{i:03d}.cls", "Unexpected capture file.")
        try:
            ops.append(operation(folder / row["file"], row, tools[row["tool"]], settings["chord_mm"],
                                 settings.get("relative_chord", .02)))
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"{row['name']}: {exc}") from exc
    return dict(id=settings["id"], units="mm", frame="absolute STEP XYZ", operations=ops)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf8")


def convert(data):
    check(data["id"] in EXTENDED and data["units"] == "mm" and data["frame"] == "absolute STEP XYZ",
          "Expected a CAMBench task in absolute STEP XYZ, mm.")
    ops = data["operations"]
    check(isinstance(ops, list) and 1 <= len(ops) <= 512, "Expected 1 to 512 operations.")
    check(len({op["name"] for op in ops}) == len(ops), "Duplicate operation name.")
    count = sum(len(op["points"]) for op in ops)
    check(count <= TASK_MOVES, f"{data['id']} has {count:,} records, maximum {TASK_MOVES:,}.")
    tools, ids, lines = [], {}, BytesIO()
    for op in ops:
        check(op.get("gouges", 0) == 0, "Review reported gouges before exporting.")
        tool = dict(kind=op["type"], diameter_mm=op["diameter"], flute_mm=op["flute_mm"],
                    stickout_mm=op["stickout_mm"], holder_diameter_mm=op["holder_diameter_mm"])
        if tool["kind"] == "drill":
            tool["tip_angle_deg"] = op["point_angle"]
        key = encode(tool)
        if key not in ids:
            ids[key] = f"T{len(ids)+1:02d}"
            tools.append(dict(id=ids[key], **tool))
        check(len(op["points"]) >= 2, "Empty operation.")
        for i, (x, y, z, rapid) in enumerate(op["points"]):
            check(type(rapid) is bool, "Expected a Boolean rapid flag.")
            mode = "start" if not i else ("rapid" if rapid else "cut")
            line = encode(dict(tool=ids[key], mode=mode, xyz=[x, y, z], axis=op["axis"]))
            check(len(line) < 1024, "Motion line too long.")
            lines.write(line + b"\n")
    return encode(tools), lines.getvalue(), count


def build(inputs, agent, backend, assisted, complete=False, extended=False):
    expected = EXTENDED if extended else TASKS
    output = BytesIO()
    total = expanded = 0
    tasks = {}

    def add(name, content):
        nonlocal expanded
        expanded += len(content)
        check(expanded <= DECODED_LIMIT, "Expanded submission too large.")
        archive.writestr(ZipInfo(name), content, compress_type=ZIP_DEFLATED)
        check(output.tell() <= ZIP_LIMIT, "ZIP too large.")

    with ZipFile(output, "w") as archive:
        add("meta.json", encode(dict(version=SCHEMA, agent=agent, backend=backend, human_in_loop=assisted,
                                     **({"suite": "extended"} if extended else {}))))
        for data in inputs:
            task = data["id"]
            check(task in expected, "Use --extended for the 50-task set.")
            check(task not in tasks, f"Duplicate task: {task}")
            tools, motion, count = convert(data)
            total += count
            check(total <= len(expected) * TASK_MOVES, "Total move limit exceeded.")
            add(task + "/tools.json", tools)
            add(task + "/motion.jsonl", motion)
            tasks[task] = dict(moves=count, operations=len(data["operations"]),
                               sha256_motion=sha256(motion).hexdigest())
            del data, tools, motion
    if complete:
        check(set(tasks) == set(expected), "Missing tasks: " + ", ".join(sorted(set(expected)-set(tasks))))
    data = output.getvalue()
    for record in iter_submission(data):
        del record  # Release one task before parsing the next.
    return data, dict(moves=total, expanded_bytes=expanded, zip_bytes=len(data),
                      sha256=sha256(data).hexdigest(), tasks=tasks)


def sources(args):
    for source in args.inputs:
        path = source / "motion.json" if source.is_dir() else source
        if path.suffix.lower() == ".prt":
            settings = decode(path.with_name("assembly.json").read_bytes())
            with TemporaryDirectory(dir=args.output.resolve().parent) as temp:
                folder = Path(temp)
                capture(path, folder, args.runner)
                yield native(folder, settings)
        elif path.name == "capture.json":
            yield native(path.parent, decode(path.with_name("assembly.json").read_bytes()))
        else:
            yield decode(path.read_bytes())


def prepare(part, runner, dest):
    """Export CLSF once, then let the operator supply the actual mounting dimensions."""
    dest = dest.resolve()
    dest.mkdir()
    capture(part, dest, runner)
    rows = decode((dest / "capture.json").read_bytes())
    template = {row["tool"]: {"stickout_mm": None, "holder_diameter_mm": None} for row in rows}
    candidate = part.resolve().parent.name
    settings = dict(id=candidate if candidate in EXTENDED else None, chord_mm=.004, tools=template)
    (dest / "assembly.json").write_text(json.dumps(settings, indent=2), encoding="utf8")
    print(f"Check ID and fill the tool dimensions in {dest / 'assembly.json'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="cam.prt, motion.json, capture.json or task directory")
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("-o", "--output", type=Path, help="New ZIP path")
    output.add_argument("--prepare", type=Path, help="Create a new CLSF folder and assembly template")
    parser.add_argument("--agent")
    parser.add_argument("--backend")
    parser.add_argument("--mode", choices=["assisted", "autonomous"])
    parser.add_argument("--runner", type=Path)
    parser.add_argument("--extended", action="store_true", help="Score against all 50 tasks")
    parser.add_argument("--complete", action="store_true", help="Require all IDs in the chosen suite")
    args = parser.parse_args()
    try:
        if args.prepare:
            check(len(args.inputs) == 1 and not args.complete, "Prepare one project at a time.")
            prepare(args.inputs[0], args.runner, args.prepare)
            return
        check(args.agent and args.backend and args.mode, "Set --agent, --backend and --mode.")
        check(args.output.suffix.lower() == ".zip" and not args.output.exists(), "Choose a new .zip path.")
        data, report = build(sources(args), args.agent, args.backend, args.mode == "assisted", args.complete, args.extended)
        with args.output.open("xb") as out:
            out.write(data)
        print(json.dumps(report, indent=2))
    except (KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
