"""Strict, side-effect-free CAMBench v0.2 submission parser."""
from __future__ import annotations

from io import BytesIO
import json
import math
import struct
import re
import stat
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as ZlibError

TASKS = tuple("CAM-%03d" % n for n in [1, 6, 9, 13, 32, 41, 42, 45, 47, 50])
EXTENDED = tuple(f"CAM-{i:03}" for i in range(1, 51))
VERSION = "0.3.0"
SCHEMA = "0.2"
MIB = 1024**2
ZIP_LIMIT = 80 * MIB
DECODED_LIMIT = 480 * MIB
TASK_MOVES = 100_000
TOTAL_MOVES = TASK_MOVES * len(TASKS)
TASK_FILES = {"tools.json", "motion.jsonl"}
ALLOWED = {"meta.json"} | {f"{tid}/{name}" for tid in EXTENDED for name in TASK_FILES | {""}}


class Invalid(ValueError):
    """An error fit for display to a submitter."""


def check(condition, message):
    if not condition:
        raise Invalid(message)


def _unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), "Duplicate JSON field.")
    return result


def _bad_number(_):
    raise Invalid("Non-finite JSON number.")


def decode(data: bytes):
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique, parse_constant=_bad_number)
    except Invalid:
        raise
    except (RecursionError, ValueError, UnicodeError) as exc:
        raise Invalid("Invalid UTF-8 JSON.") from exc


def _number(value, lo, hi):
    return type(value) in (float, int) and lo <= value <= hi


def _vector(v):
    return isinstance(v, list) and len(v) == 3 and all(_number(x, -2500, 2500) for x in v)


def _label(value):
    return isinstance(value, str) and 1 <= len(value) <= 64 and value == value.strip() and all(
        c.isalnum() or c in " .:/_+-()" for c in value
    )


def suite(meta):
    return EXTENDED if meta.get("suite") == "extended" else TASKS


def _metadata(meta):
    if isinstance(meta, dict) and "suite" in meta:
        check(meta["suite"] in ("core", "extended"), "Invalid task suite.")

    check(isinstance(meta, dict) and set(meta) - {"suite"} == {"version", "agent", "backend", "human_in_loop"},
          "meta.json requires version, agent, backend and human_in_loop.")
    check(meta["version"] in (SCHEMA, "0.2.1", VERSION), 'Expected submission format "0.2" or compatible 0.2.1 / 0.3.0 metadata.')
    check(all(_label(meta[k]) for k in ("agent", "backend")), "Invalid agent or backend label.")
    check(type(meta["human_in_loop"]) is bool, "human_in_loop must be a boolean.")
    return meta


def _tools(tools):
    check(isinstance(tools, list) and 1 <= len(tools) <= 64, "Expected 1 to 64 tools.")
    ids = set()
    for tool in tools:
        fields = {"id", "kind", "diameter_mm", "flute_mm", "stickout_mm", "holder_diameter_mm"}
        check(isinstance(tool, dict) and fields <= set(tool) <= fields | {"tip_angle_deg"}, "Wrong tool fields.")
        name = tool["id"]
        check(isinstance(name, str) and re.fullmatch(r"[\w.-]{1,32}", name, re.ASCII) and name not in ids,
              "Invalid or duplicate tool id.")
        ids.add(name)
        typ = tool["kind"]
        check(typ in ("flat", "ball", "drill"), "Only flat, ball and drill are supported.")
        d = tool["diameter_mm"]
        check(_number(d, .05, 150) and _number(tool["holder_diameter_mm"], d, 250), "Invalid diameters.")
        check(_number(tool["flute_mm"], .01, 500) and _number(tool["stickout_mm"], tool["flute_mm"], 500),
              "Invalid flute or stickout.")
        if typ == "ball":
            check(tool["flute_mm"] >= d / 2, "Ball flute must include the full radius.")
        if typ in ("flat", "ball"):
            check(tool.setdefault("tip_angle_deg", 180) == 180, "Mill tip_angle_deg must equal 180.")
        else:
            check(_number(tool.get("tip_angle_deg"), 60, 180), "Invalid drill tip angle.")
    return ids


def _moves(stream, ids, remaining):
    output = []
    starts, orientations = 0, set()
    while line := stream.readline(1025):
        try:
            check(len(line) <= 1024, "Motion line too long.")
            check(len(output) < TASK_MOVES, f"Task exceeds {TASK_MOVES:,} motion records.")
            check(len(output) < remaining, f"Archive exceeds the motion limit.")
            move = decode(line)
            check(isinstance(move, dict) and set(move) == {"tool", "mode", "xyz", "axis"}, "Wrong move fields.")
            check(isinstance(move["tool"], str) and move["tool"] in ids, "Unknown tool id.")
            check(_vector(move["xyz"]) and _vector(move["axis"]), "Invalid xyz or axis.")
            axis = move["axis"]
            check(abs(math.hypot(*axis) - 1) <= 1e-5, "Tool axis must be a unit vector.")
            if move["mode"] == "start":
                check(not output or output[-1]["mode"] != "start", "Empty operation.")
                starts += 1
                orientations.add(tuple(axis))
                check(starts <= 512 and len(orientations) <= 32, "Too many starts or orientations.")
            else:
                check(move["mode"] in ("rapid", "cut") and output, "Expected start, then cut or rapid.")
                check(output[-1]["axis"] == axis and output[-1]["tool"] == move["tool"],
                      "Changing tool or axis requires start.")
            output.append(move)
        except Invalid as exc:
            raise Invalid(f"Line {len(output)+1}: {exc}") from exc
    check(output and output[-1]["mode"] != "start", "Expected at least one nonempty operation.")
    return output


def iter_submission(data: bytes, *, header_only=False):
    """Read ZIP members in memory without extracting files or trusting submitted paths."""
    check(0 < len(data) <= ZIP_LIMIT, "ZIP must contain data and be at most 80 MiB.")
    # Bound directory parsing before ZipFile allocates one Python object per entry.
    check(data[:4] == b"PK\x03\x04" and data.count(b"PK\x01\x02") <= 180, "Invalid or oversized ZIP directory.")
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            check(len(members) <= len(ALLOWED), "Too many ZIP entries.")
            names = set()
            for item in members:
                name = item.orig_filename
                check(name in ALLOWED and name not in names, "Unexpected or duplicate ZIP path.")
                names.add(name)
                check(item.compress_type in (ZIP_STORED, ZIP_DEFLATED) and not item.flag_bits & 1,
                      "Only unencrypted stored or deflated entries are accepted.")
                filetype = stat.S_IFMT(item.external_attr >> 16)
                check(filetype in (0, stat.S_IFDIR if item.is_dir() else stat.S_IFREG), "Invalid ZIP member type.")
                if item.is_dir():
                    check(item.file_size == 0, "Unexpected directory content.")
                if name.endswith("tools.json"):
                    check(item.file_size <= 65536, "tools.json too large.")
            check(sum(item.file_size for item in members) <= DECODED_LIMIT, "Expanded data exceeds 480 MiB.")
            check("meta.json" in names and archive.getinfo("meta.json").file_size <= 4096, "Missing or invalid meta.json.")
            with archive.open("meta.json") as stream:
                meta = _metadata(decode(stream.read(4097)))
            tasks = suite(meta)
            if tasks is TASKS:
                check(len(data) <= 24 * MIB and sum(item.file_size for item in members) <= 96 * MIB,
                      "Core limit is 24 MiB compressed and 96 MiB expanded.")
                check(all(n == "meta.json" or n.split("/")[0] in TASKS for n in names),
                      "Select suite extended for tasks outside the Core 10.")
            yield meta
            found, remaining = False, TOTAL_MOVES if tasks is TASKS else len(tasks) * TASK_MOVES
            for tid in tasks:
                if not any(name.startswith(tid + "/") for name in names):
                    continue
                check(all(f"{tid}/{x}" in names for x in TASK_FILES), f"{tid} needs tools.json and motion.jsonl.")
                found = True
                if header_only:
                    yield tid, None
                    continue
                try:
                    with archive.open(tid + "/tools.json") as stream:
                        tools = decode(stream.read(65537))
                    ids = _tools(tools)
                    with archive.open(tid + "/motion.jsonl") as stream:
                        moves = _moves(stream, ids, remaining)
                    remaining -= len(moves)
                    yield tid, (tools, moves)
                    del tools, moves
                except Invalid as exc:
                    raise Invalid(f"{tid}: {exc}") from exc
            check(found, "Submit at least one task.")
    except Invalid:
        raise
    except (BadZipFile, struct.error, ZlibError, OSError, RuntimeError, ValueError, EOFError, OverflowError) as exc:
        raise Invalid("Invalid ZIP data.") from exc


def parse(data: bytes, *, header_only=False):
    """Materialize all records for callers that need them together."""
    records = iter_submission(data, header_only=header_only)
    return next(records), dict(records)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Validate a CAMBench ZIP locally without replay.")
    parser.add_argument("archive", type=argparse.FileType("rb"))
    args = parser.parse_args()
    try:
        with args.archive:
            stream = iter_submission(args.archive.read(ZIP_LIMIT + 1))
            tasks = suite(next(stream))
            total = 0
            for task, (tools, moves) in stream:
                total += len(moves)
                print(f"{task}  {len(tools)} tools  {len(moves):,} moves")
                del moves
    except Invalid as error:
        parser.error(str(error))
    print(f"Total: {total:,} / {len(tasks)*TASK_MOVES:,} moves")
