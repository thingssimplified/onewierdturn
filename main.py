"""
YouTube engagement bot (v2)

- Persistent browser profile + cookies.json fallback login
- Correct contenteditable comment-box handling for current YouTube DOM
- state.json dedup: never post the same comment on the same video twice
- Human-ish typing / mouse movement, randomized pacing between videos

Run locally:   python main.py
Run in Docker: see Dockerfile (profile + cookies mounted as volumes)
"""

import asyncio
import hashlib
import json
import os
import random
import sys
from datetime import datetime, timezone

from playwright.async_api import async_playwright, Page

# ---------------------------------------------------------------- CONFIG ---

TARGET_VIDEOS = [
    "https://www.youtube.com/watch?v=JdIz-eAiw28",  # Replace with your targets
]

COMMENT_POOL = [
    "Great breakdown! Really helpful.",
    "Thanks for the deep dive.",
    "This is exactly what I needed.",
    "Solid content, keep it up.",
    "Love this! Subscribed.",
    "Very informative, thank you.",
]

PROFILE_DIR = os.environ.get("YT_PROFILE_DIR", "browser_profile")
COOKIES_FILE = os.environ.get("YT_COOKIES_FILE", "cookies.json")
STATE_FILE = os.environ.get("YT_STATE_FILE", "state.json")
HEADLESS = os.environ.get("YT_HEADLESS", "1") == "1"

# Per-video pacing (seconds) — keep these generous when ramping up.
MIN_PAUSE_BETWEEN_VIDEOS = 30
MAX_PAUSE_BETWEEN_VIDEOS = 90


# ----------------------------------------------------------------- STATE ---

def load_state() -> dict:
    """state.json shape: {"<video_id>": ["<sha256 of comment>", ...]}"""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            print(f"Warning: could not read {STATE_FILE}, starting fresh.")
    return {}


def save_state(state: dict) -> None:
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_FILE)  # atomic write


def video_id_from_url(url: str) -> str:
    if "v=" in url:
        return url.split("v=")[1].split("&")[0]
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def comment_hash(text: str) -> str:
    return hashlib.sha256(text.strip().lower().encode()).hexdigest()[:32]


# --------------------------------------------------------------- STEALTH ---

STEALTH_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => false });
if (!window.chrome) { window.chrome = { runtime: {} }; }
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
"""


async def launch_context(p):
    """Persistent profile first; cookies.json as a fallback for fresh profiles."""
    os.makedirs(PROFILE_DIR, exist_ok=True)

    kwargs = dict(
        user_data_dir=PROFILE_DIR,
        headless=HEADLESS,
        viewport={"width": 1920, "height": 1080},
        locale="en-US",
        timezone_id="America/New_York",
        args=[
            "--disable-blink-features=AutomationControlled",
            "--disable-features=VizDisplayCompositor",
        ],
    )

    cookies = []
    if os.path.exists(COOKIES_FILE):
        try:
            with open(COOKIES_FILE, "r") as f:
                cookies = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            print(f"Warning: could not read {COOKIES_FILE}: {e}")

    if cookies:
        # add_cookies must run before any navigation; init script via context.
        kwargs["user_agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )

    context = await p.chromium.launch_persistent_context(**kwargs)
    await context.add_init_script(STEALTH_SCRIPT)

    if cookies:
        try:
            await context.add_cookies(cookies)
            print(f"Injected {len(cookies)} cookies from {COOKIES_FILE}.")
        except Exception as e:
            # Profile may already be logged in — that's fine.
            print(f"Cookie injection skipped ({e}); relying on profile session.")

    page = context.pages[0] if context.pages else await context.new_page()
    return context, page


# ------------------------------------------------------------ HUMAN LAYER ---

async def type_humanly(page: Page, text: str):
    for char in text:
        await page.keyboard.type(char, delay=random.uniform(45, 130))
        if char in " .!?":
            await asyncio.sleep(random.uniform(0.2, 0.7))


async def move_mouse_naturally(page: Page, target_element=None):
    """Bezier-ish walk toward the element (or a random point) with jitter."""
    if target_element is not None:
        box = await target_element.bounding_box()
        if box:
            x = box["x"] + box["width"] / 2 + random.uniform(-8, 8)
            y = box["y"] + box["height"] / 2 + random.uniform(-4, 4)
        else:
            x, y = random.randint(200, 1700), random.randint(150, 900)
    else:
        x, y = random.randint(200, 1700), random.randint(150, 900)

    cx, cy = 960.0, 400.0
    steps = random.randint(8, 16)
    for i in range(steps):
        t = (i + 1) / steps
        # smoothstep easing so the motion isn't perfectly linear
        eased = t * t * (3 - 2 * t)
        nx = cx + (x - cx) * eased
        ny = cy + (y - cy) * eased + random.uniform(-6, 6)
        await page.mouse.move(nx, ny)
        await asyncio.sleep(random.uniform(0.02, 0.09))
        cx, cy = nx, ny


# --------------------------------------------------------------- ACTIONS ---

async def like_video(page: Page) -> bool:
    """Click the like toggle if present and not already liked."""
    selectors = [
        "segmented-like-dislike-button button[aria-label^='like']",
        "#top-level-buttons-computed yt-toggle-button button",
        "#top-level-buttons-computed button[aria-label*='like']",
    ]
    for sel in selectors:
        try:
            btn = page.locator(sel).first
            if not await btn.is_visible(timeout=3000):
                continue
            aria = (await btn.get_attribute("aria-pressed")) or ""
            if aria == "true":
                print("Already liked.")
                return True
            await move_mouse_naturally(page, btn)
            await asyncio.sleep(random.uniform(0.2, 0.6))
            await btn.click()
            print("Liked the video.")
            await asyncio.sleep(random.uniform(1.0, 2.5))
            return True
        except Exception:
            continue
    print("Like button not found (skipping).")
    return False


async def scroll_to_comments(page: Page):
    """Scroll down in steps until the comment section appears."""
    for _ in range(12):
        try:
            if await page.locator("#comments").first.is_visible(timeout=1500):
                break
        except Exception:
            pass
        await page.evaluate("window.scrollBy(0, window.innerHeight * 0.9)")
        await asyncio.sleep(random.uniform(0.6, 1.4))

    # Comments lazy-load; give the section a moment and scroll once more.
    try:
        await page.locator("#comments").first.wait_for(state="visible", timeout=15000)
    except Exception:
        return False
    await asyncio.sleep(random.uniform(1.0, 2.0))
    return True


async def open_comment_box(page: Page):
    """Click the placeholder to expand the contenteditable comment box."""
    # Modern YouTube: div[contenteditable] inside ytd-commentbox-renderer,
    # activated via #placeholder-area / the 'Add a comment...' string.
    triggers = [
        "ytd-commentbox-renderer #placeholder-area",
        "yt-formatted-string[aria-label*='comment' i]",
        "#placeholder-area",
    ]
    for sel in triggers:
        try:
            el = page.locator(sel).first
            if await el.is_visible(timeout=3000):
                await move_mouse_naturally(page, el)
                await asyncio.sleep(random.uniform(0.15, 0.4))
                await el.click()
                break
        except Exception:
            continue

    # The real input is a contenteditable div that appears after expanding.
    editable = page.locator("div[contenteditable='true']").last
    try:
        await editable.wait_for(state="visible", timeout=10000)
    except Exception:
        # Fallback for older DOM variants that use a textarea.
        editable = page.locator("textarea").first
        if not await editable.is_visible():
            return None

    await editable.click()
    await asyncio.sleep(random.uniform(0.3, 0.8))
    return editable


async def post_comment(page: Page, text: str) -> bool:
    """Type into the comment box and submit. Returns True on success."""
    editable = await open_comment_box(page)
    if editable is None:
        print("Could not locate comment input.")
        return False

    # Clear any leftover draft (works for both contenteditable & textarea).
    await page.keyboard.press("Control+a")
    await page.keyboard.press("Delete")
    await asyncio.sleep(random.uniform(0.2, 0.5))

    print(f"Typing: '{text}'")
    await type_humanly(page, text)
    await asyncio.sleep(random.uniform(0.5, 1.2))

    # Submit button — several DOM variants across YouTube versions.
    submit = page.locator(
        "ytd-comments-section-renderer button[aria-label='Comment'], "
        "#submit-button, "
        "button[aria-label='Comment']"
    ).last

    try:
        await submit.wait_for(state="visible", timeout=5000)
        if await submit.is_disabled():
            print("Submit disabled; waiting for it to enable...")
            await asyncio.sleep(2.5)
            if await submit.is_disabled():
                print("Submit still disabled — aborting this comment.")
                return False

        await move_mouse_naturally(page, submit)
        await asyncio.sleep(random.uniform(0.15, 0.4))
        await submit.click()
    except Exception as e:
        print(f"Submit button issue ({e}); trying Ctrl+Enter fallback...")
        await editable.focus()
        await page.keyboard.press("Control+Enter")

    # Verify: the posted text should appear in the comment list.
    needle = text[:40]
    try:
        await page.wait_for_function(
            """needle => {
                const nodes = document.querySelectorAll('#content-text, ytd-comment-thread-renderer');
                for (const n of nodes) if ((n.innerText || '').includes(needle)) return true;
                return false;
            }""",
            arg=needle,
            timeout=15000,
        )
        print("Success: comment appeared in the list.")
        return True
    except Exception:
        # Weak fallback: input cleared after submit.
        try:
            val = await editable.evaluate(
                "el => el.innerText || el.value || ''"
            )
            if not val.strip():
                print("Success (heuristic): comment box cleared.")
                return True
        except Exception:
            pass
        print("Unsure if the comment posted — check manually / screenshot.")
        try:
            await page.screenshot(path=f"debug_comment_{video_id_from_url(page.url)}.png")
        except Exception:
            pass
        return False


# ------------------------------------------------------------------ MAIN ---

async def process_video(page: Page, url: str, state: dict) -> None:
    vid = video_id_from_url(url)
    posted_hashes = set(state.get(vid, []))

    print(f"\n--- Processing {url} (id={vid}) ---")
    await page.goto(url, wait_until="domcontentloaded")
    try:
        await page.wait_for_load_state("networkidle", timeout=30000)
    except Exception:
        pass  # networkidle can hang on ad beacons; not fatal.

    await asyncio.sleep(random.uniform(2.5, 5.0))

    # Dismiss possible consent / "accept cookies" dialog (EU IPs).
    try:
        accept = page.locator("button[aria-label*='Accept' i], tp-yt-paper-button:has-text('Accept all')").first
        if await accept.is_visible(timeout=2000):
            await accept.click()
            print("Dismissed consent dialog.")
            await asyncio.sleep(random.uniform(1.0, 2.0))
    except Exception:
        pass

    # Optional like (cheap engagement signal).
    try:
        await like_video(page)
    except Exception as e:
        print(f"Like step failed (non-fatal): {e}")

    if not await scroll_to_comments(page):
        print("Comments section never appeared — skipping video.")
        return

    # Pick the first pool comment we haven't posted here yet.
    candidates = [c for c in COMMENT_POOL if comment_hash(c) not in posted_hashes]
    if not candidates:
        print(f"All {len(COMMENT_POOL)} pool comments already used on this video. Skipping.")
        return

    random.shuffle(candidates)
    # Try up to 3 distinct comments per run (in case one fails).
    for comment_text in candidates[:3]:
        try:
            ok = await post_comment(page, comment_text)
        except Exception as e:
            print(f"Error posting comment ({e}):")
            ok = False

        if ok:
            posted_hashes.add(comment_hash(comment_text))
            state[vid] = sorted(posted_hashes)
            save_state(state)  # persist immediately — crash-safe.
            break

        await asyncio.sleep(random.uniform(2.0, 4.0))


async def main():
    state = load_state()

    async with async_playwright() as p:
        context, page = await launch_context(p)

        try:
            # Sanity check the session before burning through targets.
            await page.goto("https://www.youtube.com", wait_until="domcontentloaded")
            await asyncio.sleep(3)
            signed_in = await page.evaluate(
                "() => !!document.querySelector('#avatar-btn, #avatar_btn, ytd-topbar-menu-button-renderer button')"
            )
            if not signed_in:
                print("WARNING: no avatar found — session may be logged out.")
                print("Re-run seed_login.py (or refresh cookies.json), then retry.")
                # Don't hard-fail; some layouts hide the avatar. Continue anyway.

            for i, url in enumerate(TARGET_VIDEOS):
                await process_video(page, url, state)
                if i < len(TARGET_VIDEOS) - 1:
                    pause = random.uniform(MIN_PAUSE_BETWEEN_VIDEOS, MAX_PAUSE_BETWEEN_VIDEOS)
                    print(f"Pausing {pause:.0f}s before next video...")
                    await asyncio.sleep(pause)
        finally:
            save_state(state)
            await context.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nInterrupted.")
        sys.exit(130)