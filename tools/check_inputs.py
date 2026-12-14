"""Verify CAMBench Core 10 or Extended 50 archive integrity and task structure without extracting files."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import zipfile

EXPECTED = "2d641031d0095ed063a0a0e43fb30217e4ed0dd5fab0c90cd96cd051fe59c157"
IDS = (1, 6, 9, 13, 32, 41, 42, 45, 47, 50)


def require(test, message):
    if not test:
        raise ValueError(message)


def check(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1048576), b""):
            digest.update(chunk)
    extended = digest.hexdigest() == "089442ec52921b9ac0d20599100fa428ae161790c9171d2970c30dadafd37288"
    require(extended or digest.hexdigest() == EXPECTED, "Checksum mismatch. Use an original input archive.")
    ids = range(1, 51) if extended else IDS
    with zipfile.ZipFile(path) as archive:
        require(archive.testzip() is None, "CRC failure.")
        tasks = json.loads(archive.read("tasks.json"))
        require([t["id"] for t in tasks] == [f"CAM-{n:03}" for n in ids], "Unexpected tasks.")
        levels = Counter(t["difficulty"] for t in tasks)
        require(levels == ({"easy": 10, "medium": 22, "hard": 18} if extended else {"easy": 3, "medium": 4, "hard": 3}), "Unexpected difficulty counts.")
        for row in tasks:
            task = json.loads(archive.read(row["task"]))
            identity = row["id"]
            require(task["id"] == identity and task["units"] == "mm", identity)
            frame = task["setup_1"]
            require(frame["x"][-1] != frame["z"][-1], f"{identity} collinear setup axes")
            for name in ("part.step", "stock.step", "drawing.pdf", "preview.png"):
                raw = archive.read(f"{identity}/{name}")
                require(hashlib.sha256(raw).hexdigest() == task["sha256"][name], name)
            for lang in ("en", "tr"):
                prompt = archive.read(f"{identity}/prompt.{lang}.txt").decode("utf8")
                require(prompt.splitlines() == task["prompt_" + lang].splitlines(), f"{identity} {lang} prompt mismatch")
            print(f"OK  {identity}  {task['title']}")
    print(f"{len(ids)} tasks checked. This verifies the input release only.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    try:
        check(cli.parse_args().archive)
    except (OSError, ValueError, zipfile.BadZipFile, KeyError) as exc:
        cli.error(str(exc))
