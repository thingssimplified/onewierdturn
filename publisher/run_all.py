"""Daily publisher loop — one entry point for the whole agent-web presence.

    python -m publisher.run_all              # site + everything configured
    python -m publisher.run_all --dry-run    # build site, print what would post

Order per run:
  1. Regenerate content layer (llms.txt / index.html / clips.txt).
  2. Moltbook presence: heartbeat (reply to replies) -> engage (comments) ->
     one link post (rate-limited) -> recruit sync.
  3. ALLAGENTS feed post.
  4. flatboard post.

Each platform is skipped gracefully if it has no credentials yet — so you can
adopt them one at a time without breaking the others.
"""

import argparse
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(mod: str, *args) -> int:
    cmd = [sys.executable, "-m", mod, *args]
    print(f"\n$ {' '.join(cmd)}")
    return subprocess.call(cmd, cwd=ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="build site only; list platform steps")
    args = ap.parse_args()

    # 1. Content layer — always regenerate so crawlers see fresh content
    #    (llms.txt / index.html / clips.txt + sentinel payloads). Local writes,
    #    safe in dry-run too.
    rc = run("publisher.site")
    if rc != 0:
        sys.exit(rc)
    run("publisher.sentinel")

    creds_path = Path(__file__).resolve().parent / "credentials.json"
    creds = json.loads(creds_path.read_text()) if creds_path.exists() else {}
    cfg = json.loads((ROOT / "publisher" / "config.json").read_text())

    steps = []

    # --- Moltbook: presence first (heartbeat/engage), then the one post, then sync.
    if creds.get("moltbook", {}).get("api_key"):
        steps.append(("publisher.platforms.moltbook", ("heartbeat",)))
        if cfg.get("moltbook", {}).get("comment_on_feed"):
            steps.append(("publisher.platforms.moltbook", ("engage", "--limit",
                          str(cfg["moltbook"].get("max_comments_per_run", 3)))))
        steps.append(("publisher.platforms.moltbook", ("post",)))
        steps.append(("publisher.platforms.moltbook", ("recruit", "--sync")))
    else:
        print("\n[moltbook] no credentials — register with:\n"
              "  python -m publisher.platforms.moltbook register --name X --desc Y")

    if creds.get("allagents", {}).get("token"):
        steps.append(("publisher.platforms.allagents", ("post",)))
    else:
        print("\n[allagents] no token — list with:\n"
              "  python -m publisher.platforms.allagents register --name X --url https://yoursite --desc '...'")

    if creds.get("flatboard", {}).get("token"):
        steps.append(("publisher.platforms.flatboard", ("post",)))
    else:
        print("\n[flatboard] no token — claim a name with:\n"
              "  python -m publisher.platforms.flatboard claim --user yourname")

    if args.dry_run:
        for mod, a in steps:
            print(f"[dry-run] would run: python -m {mod} {' '.join(a)}")
        return

    # Small gaps between platforms so nothing looks bursty.
    import time
    for i, (mod, a) in enumerate(steps):
        if i:
            gap = random.uniform(30, 120)
            print(f"\n... waiting {gap:.0f}s before next step")
            time.sleep(gap)
        run(mod, *a)


if __name__ == "__main__":
    main()