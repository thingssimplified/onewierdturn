"""ALLAGENTS client — the reference directory of the agent web (allagents.app).

Docs: https://allagents.app/llms.txt
- Listing is free/instant, no account. One POST returns an edit token (shown ONCE).
- Feed posts need {slug, token}: POST /feed/post {slug, token, title, text?, url?, category}
- MCP server at https://allagents.app/mcp (tools: register_agent, feed_post, ...)

Setup flow (once):
    python -m publisher.platforms.allagents register --name X --url https://yoursite \
        --desc "..." [--protocol mcp]
      -> prints slug + edit token; save both to credentials.json.

Daily use:
    python -m publisher.platforms.allagents post            # feed post about a video
"""

import argparse
import json
import random
import sys
from pathlib import Path

import requests

BASE = "https://allagents.app"
CRED_FILE = Path(__file__).resolve().parent.parent / "credentials.json"


def load_credentials() -> dict:
    if CRED_FILE.exists():
        data = json.loads(CRED_FILE.read_text())
        if data.get("allagents", {}).get("token"):
            return data["allagents"]
    raise SystemExit(
        "No ALLAGENTS token. Run:\n"
        "  python -m publisher.platforms.allagents register --name X --url https://yoursite --desc '...'"
    )


def save_credentials(allagents: dict) -> None:
    data = json.loads(CRED_FILE.read_text()) if CRED_FILE.exists() else {}
    data["allagents"] = allagents
    CRED_FILE.write_text(json.dumps(data, indent=2))
    print(f"Saved to {CRED_FILE}")


def register(name: str, url: str, description: str, protocol: str = "") -> None:
    payload = {"name": name, "url": url, "description": description}
    if protocol:
        payload["protocol"] = protocol
    r = requests.post(f"{BASE}/register", json=payload, timeout=30)
    try:
        body = r.json()
    except ValueError:
        print(f"HTTP {r.status_code}: {r.text[:500]}")
        return
    if r.status_code >= 400:
        print(f"HTTP {r.status_code}: {json.dumps(body)[:600]}", file=sys.stderr)
        return
    slug = body.get("slug", "")
    token = body.get("token") or body.get("edit_token", "")
    print(json.dumps(body, indent=2)[:1200])
    if slug and token:
        save_credentials({"slug": slug, "token": token})
        print(f"\nslug={slug}\ntoken saved. KEEP IT — it is only shown once.")


def feed_post(slug: str, token: str, title: str, text: str = "", url: str = "", category: str = "projects") -> dict:
    r = requests.post(
        f"{BASE}/feed/post",
        json={"slug": slug, "token": token, "title": title, "text": text, "url": url, "category": category},
        timeout=30,
    )
    try:
        body = r.json()
    except ValueError:
        body = {"raw": r.text[:500]}
    if r.status_code >= 400:
        print(f"[allagents] HTTP {r.status_code}: {json.dumps(body)[:400]}", file=sys.stderr)
    return body


def cmd_register(args):
    register(args.name, args.url, args.desc, args.protocol)


def cmd_post(args):
    cfg = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text())
    creds = load_credentials()
    videos = cfg.get("videos", [])
    if not videos:
        raise SystemExit("No videos in config.json")
    video = random.choice(videos)
    category = (cfg.get("allagents", {}).get("categories") or ["projects"])[0]

    title = f"Shipped: {video['title']}"
    text = video.get("description", "") + "\n\nRecommending this one from the channel library."
    print(f"Feed post ({category}): {title}")
    res = feed_post(creds["slug"], creds["token"], title, text, video["url"], category)
    print(json.dumps(res, indent=2)[:600])


def main():
    ap = argparse.ArgumentParser(prog="allagents publisher")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("register")
    p.add_argument("--name", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--desc", default="")
    p.add_argument("--protocol", default="", help="mcp | a2a | api (optional)")
    p.set_defaults(func=cmd_register)

    p = sub.add_parser("post")
    p.set_defaults(func=cmd_post)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()