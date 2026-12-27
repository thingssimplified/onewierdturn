import asyncio
import random
import time
from playwright.async_api import async_playwright, Page

async def type_humanly(page: Page, text: str, delay_min=0.05, delay_max=0.15):
    """
    Types text into the currently focused element with random delays to mimic human behavior.
    """
    for char in text:
        await page.keyboard.type(char, delay=random.uniform(delay_min, delay_max))
        # Random pause after spaces or punctuation
        if char in [' ', '.', '!', '?']:
            await asyncio.sleep(random.uniform(0.2, 0.8))

async def move_mouse_naturally(page: Page, target_element=None, steps=5):
    """
    Simulates natural mouse movement towards an element or random screen coordinates.
    """
    if target_element:
        box = await target_element.bounding_box()
        if box:
            x = box['x'] + box['width'] / 2
            y = box['y'] + box['height'] / 2
        else:
            x = random.randint(100, 1800)
            y = random.randint(100, 900)
    else:
        x = random.randint(100, 1800)
        y = random.randint(100, 900)

    # Move in small increments
    current_x, current_y = 1000, 500 # Start from middle of screen
    for _ in range(steps):
        new_x = current_x + (x - current_x) / steps
        new_y = current_y + (y - current_y) / steps
        await page.mouse.move(new_x, new_y)
        await asyncio.sleep(random.uniform(0.05, 0.15))
        current_x, current_y = new_x, new_y

async def click_with_delay(element, delay_min=0.1, delay_max=0.3):
    """Clicks an element with a small random delay before and after."""
    await asyncio.sleep(random.uniform(delay_min, delay_max))
    await element.click()
    await asyncio.sleep(random.uniform(delay_min, delay_max))

async def add_comment_to_video(page: Page, video_url: str, comment_text: str):
    """
    Navigates to the video, scrolls to comments, opens the comment box, types, and posts.
    """
    print(f"Navigating to {video_url}")
    await page.goto(video_url, wait_until="networkidle")
    
    # Wait for page to load sufficiently
    try:
        await page.wait_for_selector("#comments", timeout=10000)
    except Exception:
        print("Comments section not found on this video.")
        return

    print("Scrolling to comments...")
    # Scroll down to the comments section slowly
    scroll_height = 100
    for _ in range(10):
        await page.evaluate(f"window.scrollBy(0, {scroll_height})")
        await asyncio.sleep(random.uniform(0.5, 1.5))

    # Locate the comment input area
    # YouTube's comment input is often inside a div with id "placeholder-area" or similar
    # We look for the textarea or the clickable area that expands it
    comment_area_selectors = [
        "yt-formatted-string[aria-label='Add a comment...']",
        "#placeholder-area",
        "paper-button#toggle-button",
        "div#contenteditable-region.role=img" # Sometimes it's an img placeholder
    ]
    
    comment_input = None
    for selector in comment_area_selectors:
        try:
            candidate = page.locator(selector).first
            if await candidate.is_visible():
                comment_input = candidate
                break
        except:
            continue

    if not comment_input:
        # Fallback: try to find any textarea
        try:
            comment_input = page.locator("textarea").first
            if not await comment_input.is_visible():
                comment_input = None
        except:
            pass

    if not comment_input:
        print("Could not locate comment input field.")
        return

    print("Opening comment box...")
    await move_mouse_naturally(page, comment_input)
    await click_with_delay(comment_input)
    
    # Wait for the textarea to appear/expand
    await asyncio.sleep(random.uniform(1.0, 2.0))
    
    # Find the actual editable region (often a div contenteditable or a textarea)
    editable_region = page.locator("[contenteditable=true]").last
    if not await editable_region.is_visible():
        editable_region = page.locator("textarea").last
    
    if not await editable_region.is_visible():
        print("Editable comment region not found.")
        return

    print(f"Typing comment: '{comment_text}'")
    # Focus the element first
    await editable_region.focus()
    await asyncio.sleep(0.2)
    
    # Clear any existing text just in case
    await page.keyboard.press("Control+a")
    await page.keyboard.press("Delete")
    
    # Type the comment
    await type_humanly(page, comment_text)
    
    # Move mouse to the post button
    post_button = page.locator("#submit-button").first
    if await post_button.is_enabled():
        print("Posting comment...")
        await move_mouse_naturally(page, post_button)
        await click_with_delay(post_button)
        
        # Wait for confirmation
        await asyncio.sleep(random.uniform(2.0, 4.0))
        print("Comment posted successfully.")
    else:
        print("Post button was disabled or not found.")

async def main():
    async with async_playwright() as p:
        # Load persistent context assuming you have a seed_login.py that creates this
        # If you don't have a separate seed file, you can launch here with cookies loaded
        # For this example, we assume you launch a fresh context or reuse one
        
        # Example: Launching a new context with stealth
        browser = await p.chromium.launch(headless=False, args=[
            "--disable-blink-features=AutomationControlled"
        ])
        
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/New_York",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        # Add stealth scripts
        await context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => false });
            window.chrome = { runtime: {} };
        """)

        page = await context.new_page()
        
        # Target videos
        target_videos = [
            "https://www.youtube.com/watch?v=JdIz-eAiw28"
        ]
        
        comment_pool = [
            "Great breakdown! Really helpful.",
            "Thanks for the deep dive.",
            "This is exactly what I needed.",
            "Solid content, keep it up.",
            "Love this! Subscribed.",
            "Very informative, thank you."
        ]

        for url in target_videos:
            for comment in comment_pool:
                await add_comment_to_video(page, url, comment)
                # Random break between comments to look human
                await asyncio.sleep(random.uniform(5.0, 15.0))
            
            # Longer break between videos
            await asyncio.sleep(random.uniform(30.0, 60.0))

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
