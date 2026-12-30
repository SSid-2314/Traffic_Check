"""Send a changing CSV snapshot to the local monitor. No third-party packages."""

import argparse
from pathlib import Path
import time
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError
import json


def send(file, settings):
    req = Request(
        "http://127.0.0.1:8000/api/live/upload?" + urlencode(settings),
        data=file.read_bytes(),
        headers={"Content-Type": "text/csv"},
    )
    with urlopen(req, timeout=45) as response:
        return json.load(response)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("road")
    p.add_argument("--free", type=float)
    p.add_argument("--capacity", type=int)
    args = p.parse_args()
    q = {"road": args.road}
    if args.free is not None:
        q["free_flow_kmh"] = args.free
    if args.capacity is not None:
        q["capacity"] = args.capacity
    previous = None
    print("Watching", args.file.resolve(), "every 5 seconds. Ctrl+C stops.")
    try:
        while True:
            try:
                stat = args.file.stat()
                current = (stat.st_size, stat.st_mtime_ns)
                if current != previous:
                    if stat.st_size > 10 * 1024 * 1024:
                        raise ValueError("File exceeds 10 MiB")
                    print(send(args.file, q), flush=True)
                    previous = current
            except HTTPError as e:
                print(e.read().decode("utf8", "replace")[:500], flush=True)
            except (OSError, ValueError) as e:
                print("Waiting:", e, flush=True)
            time.sleep(5)
    except KeyboardInterrupt:
        print("Stopped.")
