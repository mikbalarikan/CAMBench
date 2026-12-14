"""Restore the pinned Space's display assets next to the web source using Python 3.10+."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://huggingface.co/spaces/mikbalarikan/cambench-open/resolve/"
RELEASE = "49c107332393322b526344ee442ca4adb2db8ce2"


def fetch(entry):
    name, checksum = entry
    location = ROOT / "space" / name
    if location.exists():
        if sha256(location.read_bytes()).hexdigest() == checksum:
            return
        raise ValueError(f"Refusing to overwrite changed file {location}")
    with urlopen(BASE + RELEASE + "/" + name, timeout=90) as response:
        content = response.read()
    if sha256(content).hexdigest() != checksum:
        raise ValueError(f"Unexpected content for {name}")
    location.parent.mkdir(parents=True, exist_ok=True)
    location.write_bytes(content)
    print(name)


if __name__ == "__main__":
    manifest = json.loads((ROOT / "tools" / "assets.json").read_text(encoding="utf8"))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, manifest.items()))
