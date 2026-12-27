import os
import json
from playwright.sync_api import sync_playwright

PROFILE_DIR = "browser_profile"
COOKIES_FILE = "cookies.json"

def save_cookies_to_file():
    """
    Launches a persistent browser context, waits for manual login via cookies,
    and saves the resulting cookies to a JSON file.
    """
    # Ensure profile directory exists
    os.makedirs(PROFILE_DIR, exist_ok=True)
    
    with sync_playwright() as p:
        # Launch persistent context (keeps local storage, cookies, etc.)
        context = p.chromium.launch_persistent_context(
            user_data_dir=PROFILE_DIR,
            headless=False,  # Keep False so you can manually log in if needed
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-features=VizDisplayCompositor",
                "--start-maximized"
            ],
            viewport={"width": 1920, "height": 1080},
            locale="en-US",
            timezone_id="America/New_York",
            # Use a realistic, full User-Agent string
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        
        page = context.pages[0] if context.pages else context.new_page()
        
        print("Navigating to YouTube...")
        page.goto("https://www.youtube.com")
        
        # Wait for the page to load significantly
        page.wait_for_load_state("networkidle")
        
        print("Please log in to YouTube manually in this browser window.")
        print("Press Enter once you have successfully logged in and see the homepage...")
        input()
        
        # Get cookies from the context
        cookies = context.cookies()
        
        # Save cookies to a separate file for easy loading in async scripts
        with open(COOKIES_FILE, "w") as f:
            json.dump(cookies, f)
            
        print(f"Cookies saved to {COOKIES_FILE}")
        
        # Also save the persistent profile data
        print(f"Persistent profile saved in {PROFILE_DIR}")
        
        context.close()

if __name__ == "__main__":
    save_cookies_to_file()
