"""The evidence items that the folder names in FETCH.json but does not hold, fetched and checked by SHA-256:

    python3 -I -B fetch_items.py FOLDER OUT_DIR

Each item is written under its SHA-256. Anything that is not the named bytes is an error. This is the only program of this folder
that opens a connection, and it runs before the check, not in it."""
import hashlib
import json
import os
import re
import sys
import urllib.request

HOST = "https://raw.githubusercontent.com/"


def main(folder, out):
    with open(os.path.join(folder, "FETCH.json"), encoding="utf-8") as f:
        items = json.load(f)["items"]
    os.makedirs(out, exist_ok=True)
    for sha, item in sorted(items.items()):
        size, url = item["bytes"], item["urls"][0]
        if not re.fullmatch(r"[0-9a-f]{64}", sha) or type(size) is not int or not 0 < size < 10 ** 7 or not url.startswith(HOST):
            sys.exit("FETCH.json names something else than an item of this kind: %s" % sha[:80])
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
            sys.exit("these are not the named bytes: " + sha)
        with open(os.path.join(out, sha), "wb") as f:
            f.write(data)
        print("held", sha, size)
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
