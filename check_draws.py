#!/usr/bin/env python3
"""WaffleNode independent draw checker.

Replays EVERY draw on wafflenode.com from public data alone — the same
check any stranger can run:

  1. Downloads the recipe (the fixed shuffle math) fresh from
     https://wafflenode.com/recipe.py and compares it, byte for byte,
     against the pinned copy in this repo (recipe.py). If the site's
     recipe ever differs from the pinned copy, this script fails loudly
     and checks nothing — a changed recipe must make noise, never
     silently become "the" recipe.
  2. Walks the public wall (/draws) and collects every draw code.
  3. For each draw, pulls its public record (/api/v/<code>) and
     re-derives the result from the locked entries + the public
     beacon number, using the downloaded recipe.
  4. Prints PASS / FAIL per draw and a summary. Exit code is non-zero
     if anything fails.

Draws still waiting on their public number are reported as PENDING
(a state, not an error). Draws from before the beacon era carry no
lock to replay from and are reported as SKIP — after the site's
launch wipe, every draw is replayable.

Usage:
  python3 check_draws.py [--base https://wafflenode.com]
                         [--results-file results.jsonl]
                         [--labeled-prefix "Pre-launch verification test"]

Exit codes: 0 = every replayable draw passed; 1 = at least one draw
failed or could not be fetched; 2 = recipe mismatch or the wall could
not be read.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15")
HERE = os.path.dirname(os.path.abspath(__file__))


def fetch(url, binary=False, retries=3):
    """GET with a browser User-Agent (some edges refuse the default
    Python one). Falls back to curl if urllib is unavailable/blocked."""
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            return data if binary else data.decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001 - any transport error retries
            last_err = e
            if attempt < retries - 1:
                time.sleep(3 * (attempt + 1))
    try:
        out = subprocess.run(["curl", "-sS", "-A", UA, url],
                             capture_output=True, timeout=90, check=True)
        return out.stdout if binary else out.stdout.decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        raise last_err


def load_recipe_module(recipe_bytes):
    fd, path = tempfile.mkstemp(prefix="wafflenode-recipe-", suffix=".py")
    with os.fdopen(fd, "wb") as f:
        f.write(recipe_bytes)
    try:
        spec = importlib.util.spec_from_file_location("wafflenode_recipe", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        os.unlink(path)


def enumerate_wall(base):
    """Collect every draw code from the public wall, newest first."""
    codes, seen = [], set()
    path = "/draws"
    while path:
        html = fetch(base + path)
        for code in re.findall(r'href="/v/([a-z0-9]{6})"', html):
            if code not in seen:
                seen.add(code)
                codes.append(code)
        m = re.search(r'href="(/draws\?before=\d+)"', html)
        path = m.group(1) if m else None
    return codes


def first_difference(recorded, derived):
    """Describe the first place two rounds_data structures differ."""
    if len(recorded) != len(derived):
        return f"round count: recorded {len(recorded)} vs derived {len(derived)}"
    for ri, (rec_round, der_round) in enumerate(zip(recorded, derived)):
        if rec_round != der_round:
            if len(rec_round) != len(der_round):
                return (f"round {ri + 1} length: recorded {len(rec_round)} "
                        f"vs derived {len(der_round)}")
            for pi, (a, b) in enumerate(zip(rec_round, der_round)):
                if a != b:
                    return (f"round {ri + 1} position {pi + 1}: "
                            f"recorded {a!r} vs derived {b!r}")
    return "unknown difference"


def check_one(base, code, recipe):
    """Fetch one draw's public record and replay it. Returns a dict."""
    rec = {"code": code}
    try:
        record = json.loads(fetch(f"{base}/api/v/{code}"))
    except Exception as e:  # noqa: BLE001
        rec.update(verdict="ERROR", detail=f"could not fetch public record: {e!r}")
        return rec
    rec["kind"] = record.get("kind")
    rec["description"] = record.get("description") or ""
    if record.get("status") == "pending" or record.get("winner") is None:
        rec.update(verdict="PENDING", detail="still waiting on its public number")
        return rec
    if not record.get("beacon_randomness") or not record.get("lock_hash"):
        rec.update(verdict="SKIP",
                   detail="pre-beacon draw: no lock or public number to replay from")
        return rec
    try:
        randomness = bytes.fromhex(record["beacon_randomness"])
        lock_hash = bytes.fromhex(record["lock_hash"])
        if record["kind"] == "dice":
            spec = str(record["entries"][0])
            count_s, sides_s = spec.split("d")
            derived_rounds, derived_winner = recipe.derive_dice_rolls(
                int(count_s), int(sides_s), randomness, lock_hash)
        else:
            derived_rounds = recipe.derive_list_rounds(
                record["entries"], int(record["rounds"]), randomness, lock_hash)
            derived_winner = derived_rounds[-1][0]
    except Exception as e:  # noqa: BLE001
        rec.update(verdict="FAIL", field="derivation",
                   detail=f"recipe raised {e!r} on the public inputs")
        return rec
    if derived_rounds != record.get("rounds_data"):
        rec.update(verdict="FAIL", field="rounds_data",
                   detail=first_difference(record["rounds_data"], derived_rounds))
        return rec
    if derived_winner != record.get("winner"):
        rec.update(verdict="FAIL", field="winner",
                   detail=f"recorded {record.get('winner')!r} vs derived {derived_winner!r}")
        return rec
    rec.update(verdict="PASS", detail=f"winner {record.get('winner')!r}")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="https://wafflenode.com")
    ap.add_argument("--results-file", default=None,
                    help="write one JSON line per draw to this file")
    ap.add_argument("--labeled-prefix", default=None,
                    help="also tally the draws whose description starts with this text")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    base = args.base.rstrip("/")

    print(f"WaffleNode independent draw check — {base}")
    print("Step 1: recipe — download fresh from the site, compare to the pinned copy")
    try:
        served = fetch(base + "/recipe.py", binary=True)
    except Exception as e:  # noqa: BLE001
        print(f"FATAL: could not download {base}/recipe.py: {e!r}")
        return 2
    served_sha = hashlib.sha256(served).hexdigest()
    pin_path = os.path.join(HERE, "recipe.py")
    with open(pin_path, "rb") as f:
        pinned = f.read()
    pinned_sha = hashlib.sha256(pinned).hexdigest()
    print(f"  served recipe.py sha256: {served_sha}")
    print(f"  pinned recipe.py sha256: {pinned_sha}")
    if served != pinned:
        print("RECIPE MISMATCH: the recipe the site serves is NOT the pinned copy.")
        print("Nothing was checked. A changed recipe must be a loud, public event —")
        print("if this change is legitimate, it ships as a new recipe version next to")
        print("the old one, never as a silent edit of this file.")
        return 2
    print("  match — the site serves exactly the pinned recipe.")
    recipe = load_recipe_module(served)

    print("Step 2: enumerate every draw on the public wall")
    try:
        codes = enumerate_wall(base)
    except Exception as e:  # noqa: BLE001
        print(f"FATAL: could not read the public wall: {e!r}")
        return 2
    print(f"  {len(codes)} draws found on the wall")

    print("Step 3: replay every draw from its public record")
    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda c: check_one(base, c, recipe), codes))
    counts = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
        line = f"{r['verdict']:7s} {r['code']} {r.get('kind') or '?':6s} {r.get('detail', '')}"
        if r["verdict"] == "FAIL":
            line += f" [field: {r.get('field')}]"
        print(line)
    if args.results_file:
        with open(args.results_file, "w", encoding="utf-8") as f:
            for r in results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print("Summary")
    for verdict in ("PASS", "FAIL", "PENDING", "SKIP", "ERROR"):
        if verdict in counts:
            print(f"  {verdict}: {counts[verdict]}")
    print(f"  total on wall: {len(results)}")
    if args.labeled_prefix:
        lab = [r for r in results if (r.get("description") or "").startswith(args.labeled_prefix)]
        lab_counts = {}
        for r in lab:
            lab_counts[r["verdict"]] = lab_counts.get(r["verdict"], 0) + 1
        print(f"  labeled {args.labeled_prefix!r}: {len(lab)} draws — "
              + ", ".join(f"{k}: {v}" for k, v in sorted(lab_counts.items())))
    bad = counts.get("FAIL", 0) + counts.get("ERROR", 0)
    if bad:
        print(f"RESULT: {bad} draw(s) did not check out — see FAIL/ERROR lines above.")
        return 1
    print("RESULT: every replayable draw on the site re-derived exactly as recorded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
