from playwright.sync_api import sync_playwright
from google import genai
import google.generativeai as genai_legacy
from dotenv import load_dotenv
from PIL import Image
import time
import os
import argparse
import schedule
import base64

load_dotenv()

# Config
GEMINI_MODEL = "gemini-3-flash-preview"
PLAYWRIGHT_USER_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_session_data")
IMAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generated_images")

# Gemini client
gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def safe_gemini_call(prompt, model=GEMINI_MODEL, max_retries=5):
    for attempt in range(max_retries):
        try:
            response = gemini_client.models.generate_content(
                model=model,
                contents=prompt,
            )
            if response.text:
                return response.text.strip()
        except Exception as e:
            err = str(e)
            if any(x in err for x in ["503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"]):
                wait = (2 ** attempt) * 5
                print(f"[RETRY] Gemini busy -> waiting {wait}s...")
                time.sleep(wait)
                continue
            raise

    print("[FALLBACK] Gemini failed after retries")
    return None

# AI Persona
AI_PERSONA = """You are Prithvi Raj — an AI Architect & AI Generalist who posts on LinkedIn.
Your tone is professional yet approachable, insightful, and forward-thinking.
You share knowledge about AI/ML, system design, cloud architecture, GenAI, LLMs, and tech trends.
Your posts are engaging, use relevant emojis sparingly, include hashtags at the end,
and are optimized for LinkedIn engagement (likes, comments, shares).
Posts should be 150-300 words, with a hook in the first line."""


def generate_post_text(topic=None):
    """Use Gemini to generate a LinkedIn post as an AI Architect."""
    if topic:
        prompt = f"""{AI_PERSONA}

Write a LinkedIn post about: {topic}

Format: Start with a bold hook line, then the body, end with 3-5 relevant hashtags.
Do NOT use markdown formatting like ** or ##. Use plain text only."""
    else:
        prompt = f"""{AI_PERSONA}

Write a LinkedIn post about a trending topic in AI/ML, GenAI, or cloud architecture.
Pick something timely and interesting. Surprise me with the topic choice.

Format: Start with a bold hook line, then the body, end with 3-5 relevant hashtags.
Do NOT use markdown formatting like ** or ##. Use plain text only."""

    print("Generating post content with Gemini AI...")
    text = safe_gemini_call(prompt, model=GEMINI_MODEL)
    if not text:
        raise ValueError("Empty response from Gemini after retries")
    print(f"Generated post ({len(text)} chars)")
    return text


def generate_post_image(post_text):
    """Use Gemini to generate an image for the post."""
    os.makedirs(IMAGES_DIR, exist_ok=True)

    prompt = f"""Create a professional, clean, visually appealing LinkedIn post image.
The image should be a modern tech/AI themed graphic that complements this post:

{post_text[:300]}

Style: Professional, minimal, modern tech aesthetic. Use blue/purple/dark tones.
NO text in the image. Abstract tech visualization or relevant concept art."""

    print("Generating post image with Gemini AI...")
    try:
        genai_legacy.configure(api_key=os.getenv("GEMINI_API_KEY"))
        model = genai_legacy.GenerativeModel("gemini-2.5-flash-image")
        response = model.generate_content(prompt)

        # Extract and save image using base64 decode
        for part in response.candidates[0].content.parts:
            if part.inline_data:
                image_path = os.path.join(IMAGES_DIR, f"post_{int(time.time())}.png")
                with open(image_path, "wb") as f:
                    f.write(base64.b64decode(part.inline_data.data))
                print(f"Image saved: {image_path}")
                return image_path

        print("No image generated in response.")
        return None
    except Exception as e:
        print(f"Image generation failed: {e}")
        print("Posting without image.")
        return None


def post_on_linkedin(text, image_path=None):
    """Post to LinkedIn with optional image attachment."""
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=PLAYWRIGHT_USER_DATA,
            headless=False,
            args=[
                "--no-first-run",
                "--no-default-browser-check",
            ]
        )

        page = browser.pages[0] if browser.pages else browser.new_page()
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
        time.sleep(5)

        # Check if login is needed
        if "login" in page.url or "signup" in page.url or "authwall" in page.url:
            print("=" * 50)
            print("First time: Please log in as Prithvi Raj")
            print("(prithviraj999@gmail.com)")
            print("Your session will be saved for next time.")
            print("=" * 50)
            input("After logging in and reaching the feed, press ENTER...")
            page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded")
            time.sleep(3)

        print(f"LinkedIn loaded. URL: {page.url}")
        print("Creating post...")

        # Click "Start a post"
        click_start_post(page)
        time.sleep(2)

        # Attach image if provided
        if image_path and os.path.exists(image_path):
            attach_image(page, image_path)

        # Type the post content
        editor = page.locator("[role='textbox'][contenteditable='true']").first
        if editor.count() == 0:
            editor = page.locator("div.ql-editor[contenteditable='true']").first
        if editor.count() == 0:
            editor = page.locator("[contenteditable='true']").first
        editor.click()
        # Use JS to set text for long posts (avoids typing timeout)
        editor.evaluate("(el, txt) => { el.innerText = txt; el.dispatchEvent(new Event('input', {bubbles: true})); }", text)
        time.sleep(2)

        # Wait for image upload to finish (if any)
        if image_path and os.path.exists(image_path):
            print("Waiting for image upload...")
            time.sleep(5)

        # Click Post button
        post_btn = page.get_by_role("button", name="Post", exact=True).first
        if post_btn.count() == 0:
            post_btn = page.locator("button.share-actions__primary-action").first
        post_btn.click()

        print("Posted successfully!")
        time.sleep(3)
        browser.close()


def click_start_post(page):
    """Try multiple selectors for the Start a post button."""
    selectors = [
        "button.share-box-feed-entry__trigger",
        "[data-control-name='create_post']",
    ]
    for sel in selectors:
        loc = page.locator(sel).first
        if loc.count() > 0:
            loc.click()
            return
    page.get_by_role("button", name="Start a post").first.click()


def attach_image(page, image_path):
    """Attach an image to the post."""
    abs_path = os.path.abspath(image_path)
    print(f"Attaching image: {abs_path}")

    media_btn = page.locator("button[aria-label='Add media']").first
    if media_btn.count() == 0:
        media_btn = page.locator("button.image-sharing-detour-button").first
    if media_btn.count() == 0:
        media_btn = page.get_by_role("button", name="Add media").first

    with page.expect_file_chooser() as fc_info:
        media_btn.click()
    file_chooser = fc_info.value
    file_chooser.set_files(abs_path)
    print("Image attached.")
    time.sleep(3)


def ai_mode(topic=None, with_image=True):
    """Full AI mode: generate content + image + post to LinkedIn."""
    print("=" * 50)
    print("  AI LinkedIn Agent (Prithvi Raj)")
    print("  AI Architect | AI Generalist")
    print("=" * 50)
    print()

    # Generate post text
    post_text = generate_post_text(topic)
    print("\n--- Generated Post ---")
    print(post_text)
    print("--- End ---\n")

    # Generate image
    image_path = None
    if with_image:
        image_path = generate_post_image(post_text)

    # Confirm before posting
    confirm = input("Post this to LinkedIn? (y/n): ").strip().lower()
    if confirm != 'y':
        print("Cancelled.")
        return

    post_on_linkedin(post_text, image_path)


def interactive_mode():
    """Interactive mode with AI options."""
    print("=" * 50)
    print("  LinkedIn Auto-Poster (Prithvi Raj)")
    print("=" * 50)
    print()
    print("1. AI generates everything (topic + image)")
    print("2. AI generates post from your topic")
    print("3. Write your own post")
    print("q. Quit")
    print()
    choice = input("Choose mode: ").strip()

    if choice == 'q':
        return
    elif choice == '1':
        ai_mode()
    elif choice == '2':
        topic = input("Enter topic: ").strip()
        ai_mode(topic=topic)
    elif choice == '3':
        text = input("Enter your post text:\n> ")
        if not text.strip():
            return
        image = input("Image path (press ENTER to skip): ").strip()
        image_path = image if image and os.path.exists(image) else None
        post_on_linkedin(text, image_path)
    else:
        print("Invalid choice.")


def schedule_post(topic, post_time, with_image=True):
    """Schedule an AI-generated post for a specific time."""
    print(f"AI post scheduled for {post_time}")
    if topic:
        print(f"Topic: {topic}")
    print("Waiting... (keep this running)")

    def job():
        print(f"\nIt's {post_time}! Generating and posting...")
        ai_mode(topic=topic, with_image=with_image)
        return schedule.CancelJob

    schedule.every().day.at(post_time).do(job)

    while schedule.get_jobs():
        schedule.run_pending()
        time.sleep(30)

    print("Scheduled post completed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI LinkedIn Agent - Prithvi Raj")
    parser.add_argument("--ai", action="store_true", help="AI generates everything")
    parser.add_argument("--topic", type=str, help="Topic for AI to write about")
    parser.add_argument("--text", "-t", type=str, help="Manual post text")
    parser.add_argument("--image", "-i", type=str, help="Path to image file")
    parser.add_argument("--no-image", action="store_true", help="Skip image generation")
    parser.add_argument("--schedule", "-s", type=str, help="Schedule at HH:MM (24h)")
    args = parser.parse_args()

    if args.schedule:
        schedule_post(args.topic, args.schedule, with_image=not args.no_image)
    elif args.ai or args.topic:
        ai_mode(topic=args.topic, with_image=not args.no_image)
    elif args.text:
        post_on_linkedin(args.text, args.image)
    else:
        interactive_mode()
