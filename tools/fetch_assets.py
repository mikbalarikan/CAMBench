"""Restore the pinned dataset's display assets next to the web source using Python 3.10+."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://huggingface.co/datasets/mikbalarikan/cambench-inputs/resolve/"
RELEASE = "a71b2450addb8c2dda0062b2255d2196fd16fa3c"


def fetch(entry):
    name, checksum = entry
    location = ROOT / "space" / name
    if location.exists():
        if sha256(location.read_bytes()).hexdigest() == checksum:
            return
        raise ValueError(f"Refusing to overwrite changed file {location}")
    source = "display/" + name.split("/")[-1] if name.startswith("assets/") or name == "catalog.js" else name
    for attempt in range(4):
        try:
            with urlopen(BASE + RELEASE + "/" + source, timeout=90) as response:
                content = response.read()
            break
        except OSError:
            if attempt == 3:
                raise
            import time
            time.sleep(2 ** attempt)
    if sha256(content).hexdigest() != checksum:
        raise ValueError(f"Unexpected content for {name}")
    location.parent.mkdir(parents=True, exist_ok=True)
    location.write_bytes(content)
    print(name)


if __name__ == "__main__":
    manifest = json.loads((ROOT / "tools" / "assets.json").read_text(encoding="utf8"))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, manifest.items()))
