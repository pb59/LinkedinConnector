# -*- coding: utf-8 -*-
import os
import time
import requests
import argparse
import schedule
from dotenv import load_dotenv
from google import genai
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None
try:
    from groq import Groq
except ImportError:
    Groq = None
from playwright.sync_api import sync_playwright
from content_intelligence import (
    ContentMemoryDB, build_strategy, engagement_score, FeedScraper
)

load_dotenv()

# Modern Config (2026 SDK)
TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.0-flash")
OPENAI_TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-4o-mini")
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "qwen/qwen3-32b")
GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT", "default")
GROQ_REASONING_FORMAT = os.getenv("GROQ_REASONING_FORMAT", "hidden")
GROQ_MAX_COMPLETION_TOKENS = int(os.getenv("GROQ_MAX_COMPLETION_TOKENS", "2048"))
GROQ_TEMPERATURE = float(os.getenv("GROQ_TEMPERATURE", "0.6"))
GROQ_TOP_P = float(os.getenv("GROQ_TOP_P", "0.95"))
IMAGES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generated_images")
PLAYWRIGHT_USER_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "linkedin_session_data")

# Initialize the NEW Client
gemini_api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=gemini_api_key) if gemini_api_key else None
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY")) if OpenAI and os.getenv("OPENAI_API_KEY") else None
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY")) if Groq and os.getenv("GROQ_API_KEY") else None


def safe_gemini_call(prompt, model=TEXT_MODEL, max_retries=5):
    if not client:
        print("[FALLBACK] GEMINI_API_KEY missing; skipping Gemini.")
        return None

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
            )
            if response.text:
                return response.text.strip()
        except Exception as e:
            err = str(e)
            quota_or_auth_error = any(
                x in err for x in ["429", "RESOURCE_EXHAUSTED", "API key", "invalid", "PERMISSION_DENIED", "401", "403"]
            )
            transient_error = any(x in err for x in ["503", "UNAVAILABLE", "500", "502", "504"])

            if quota_or_auth_error:
                print("[FALLBACK] Gemini unavailable due to quota/auth issue; switching providers.")
                return None

            if transient_error:
                wait = (2 ** attempt) * 5
                print(f"[RETRY] Gemini busy -> waiting {wait}s...")
                time.sleep(wait)
                continue
            raise

    print("[FALLBACK] Gemini failed after retries")
    return None


def safe_openai_call(prompt, model=OPENAI_TEXT_MODEL):
    if not openai_client:
        return None

    try:
        response = openai_client.responses.create(
            model=model,
            input=prompt,
        )
        text = getattr(response, "output_text", None)
        if text:
            return text.strip()
    except Exception as e:
        print(f"[WARN] OpenAI fallback failed: {e}")

    return None


def safe_groq_call(
    prompt,
    model=GROQ_TEXT_MODEL,
    reasoning_effort=GROQ_REASONING_EFFORT,
    reasoning_format=GROQ_REASONING_FORMAT,
    max_completion_tokens=GROQ_MAX_COMPLETION_TOKENS,
    temperature=GROQ_TEMPERATURE,
    top_p=GROQ_TOP_P,
):
    if not groq_client:
        return None

    try:
        completion = groq_client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            temperature=temperature,
            max_completion_tokens=max_completion_tokens,
            top_p=top_p,
            reasoning_effort=reasoning_effort,
            reasoning_format=reasoning_format,
            stream=False,
            stop=None,
        )
        message = completion.choices[0].message
        text = getattr(message, "content", None)
        if text:
            return text.strip()
    except Exception as e:
        print(f"[WARN] Groq fallback failed: {e}")

    return None


def safe_text_call(
    prompt,
    gemini_model=TEXT_MODEL,
    groq_model=GROQ_TEXT_MODEL,
    openai_model=OPENAI_TEXT_MODEL,
):
    try:
        response_text = safe_gemini_call(prompt, model=gemini_model)
        if response_text:
            return response_text
    except Exception as e:
        print(f"[WARN] Gemini call failed: {e}")

    if groq_client:
        print(f"[FALLBACK] Switching to Groq ({groq_model})...")
        response_text = safe_groq_call(prompt, model=groq_model)
        if response_text:
            return response_text

    if openai_client:
        print(f"[FALLBACK] Switching to OpenAI ({openai_model})...")
        response_text = safe_openai_call(prompt, model=openai_model)
        if response_text:
            return response_text

    return None

AI_PERSONA = """You are Prithvi Raj — an AI Architect & AI Generalist who posts on LinkedIn.
You are a GEN AI Manager at Accenture, with deep expertise in
Cloud Architecture, GenAI, LLMs, Agentic AI, and enterprise-scale systems.
Your LinkedIn brand stands for: practical AI insights, real-world system design,
and forward-thinking thought leadership that sparks conversations.
Tone: Professional yet human, sharp, insightful. no markdown."""


def _load_intelligence(topic=None):
    """Load strategy + trending data + similar posts from Content Intelligence Memory."""
    try:
        db = ContentMemoryDB()
        posts = db.get_all_posts()
        if not posts:
            db.close()
            return None, {}

        strategy = build_strategy(posts)

        # SQLite: top trending posts by engagement
        trending = db.get_trending(limit=5)

        # SQLite: topic-level stats
        topic_stats = db.get_topic_stats()

        # ChromaDB: semantically similar posts to the chosen topic
        search_query = topic or strategy.get("top_topic", "AI")
        similar = db.find_similar(search_query, n=5)

        db.close()

        intel = {
            "strategy": strategy,
            "trending": trending,
            "topic_stats": topic_stats,
            "similar": similar,
            "total_posts": len(posts),
        }
        return strategy, intel
    except Exception as e:
        print(f"[INFO] Intelligence memory not available: {e}")
        return None, {}


def generate_post_text(topic=None):
    """Generate a LinkedIn post guided by intelligence memory if available."""
    strategy, intel = _load_intelligence(topic)

    if strategy and intel:
        trending = intel.get("trending", [])
        topic_stats = intel.get("topic_stats", [])
        similar = intel.get("similar", [])

        # ── Build trending leaderboard for the prompt ──────────────────
        trending_block = ""
        if trending:
            trending_block = "\nTRENDING POSTS (highest engagement in your feed):\n"
            for i, p in enumerate(trending[:3], 1):
                excerpt = p["post_text"][:180].replace("\n", " ")
                eng = p.get("engagement", p["likes"] + 2 * p["comments"])
                trending_block += (
                    f"  #{i} engagement:{eng} likes:{p['likes']} comments:{p['comments']} "
                    f"topic:{p['topic']} tone:{p['tone']} style:{p['style']}\n"
                    f"     \"{excerpt}...\"\n"
                )

        # ── Build topic stats for the prompt ───────────────────────────
        stats_block = ""
        if topic_stats:
            stats_block = "\nTOPIC PERFORMANCE RANKING (from SQLite analytics):\n"
            for ts in topic_stats[:6]:
                stats_block += (
                    f"  - {ts['topic']}: {ts['post_count']} posts, "
                    f"avg {int(ts['avg_likes'])} likes, avg {int(ts['avg_comments'])} comments, "
                    f"total engagement {int(ts['total_engagement'])}\n"
                )

        # ── Build similar posts block from ChromaDB vector search ──────
        similar_block = ""
        if similar:
            similar_block = "\nSEMANTICALLY SIMILAR POSTS (from Vector DB - closest to your topic):\n"
            for i, s in enumerate(similar[:3], 1):
                text = (s.get("text") or "")[:180].replace("\n", " ")
                similar_block += (
                    f"  Vec{i} tone:{s.get('tone','')} style:{s.get('style','')} "
                    f"likes:{s.get('likes',0)} comments:{s.get('comments',0)}\n"
                    f"     \"{text}...\"\n"
                )

        winning_topic = topic or strategy["top_topic"]
        winning_tone = strategy["top_tone"]
        winning_style = strategy["top_style"]

        prompt = f"""{AI_PERSONA}

You have deep intelligence from {intel.get('total_posts', 0)} analyzed LinkedIn posts.

WINNING STRATEGY (from feed analysis):
- Best topic: {winning_topic}
- Best tone: {winning_tone}
- Best style: {winning_style}
- Image posts perform {'better' if strategy.get('image_required') else 'about the same'}
{stats_block}
{trending_block}
{similar_block}
Now write a NEW LinkedIn post about: {winning_topic}

RULES:
- Study the TRENDING and SIMILAR posts above — notice what hooks, structures, and patterns get the most likes and comments
- Open with a scroll-stopping hook (first 2 lines must grab attention)
- Use {winning_tone} tone and {winning_style} style
- Include a personal insight or contrarian take that positions Prithvi Raj as a thought leader
- Add a clear, actionable takeaway readers can apply today
- End with a thought-provoking question that invites comments (boosts algorithm reach)
- 3–5 relevant hashtags at the end
- Write to BUILD NETWORK: encourage follows, saves, and shares
- Keep it 150–250 words (LinkedIn sweet spot for engagement)
- DO NOT copy any reference posts — be original, just learn from their winning patterns
"""
        print(f"Generating SMART post...")
        print(f"  Intelligence: {intel.get('total_posts', 0)} posts analyzed")
        print(f"  Strategy: topic={winning_topic}, tone={winning_tone}, style={winning_style}")
        if trending:
            top = trending[0]
            print(f"  Top trending: \"{top['post_text'][:60]}...\" ({top['likes']} likes, {top['comments']} comments)")
        if similar:
            print(f"  Vector search: {len(similar)} similar posts found for \"{winning_topic}\"")
    else:
        prompt = f"{AI_PERSONA}\n\nWrite a LinkedIn post about: {topic or 'trending AI/Cloud architecture topic'}.\n\nOpen with a hook. Keep it 150-250 words. End with a question. Include 3-5 hashtags."
        print("Generating post content with Gemini AI...")
        if not strategy:
            print("[TIP] Run 'python content_intelligence.py --scan' first for smarter posts!")

    response_text = safe_text_call(
        prompt,
        gemini_model=TEXT_MODEL,
        groq_model=GROQ_TEXT_MODEL,
        openai_model=OPENAI_TEXT_MODEL,
    )
    if response_text:
        return response_text
    raise ValueError("No text response from Gemini, Groq, or OpenAI")

from diagram_builder import DiagramBuilder
from image_builder import ImageBuilder

IMAGE_TYPES = {
    "diagram": "Programmatic flow diagram (Pillow, no API cost)",
    "ai": "AI-generated image (HuggingFace Stable Diffusion)",
}

def generate_post_image(post_text, strategy=None, intel=None, image_type="diagram"):
    """Generates an image using the selected builder type.
    
    image_type: 'diagram' for programmatic flowcharts, 'ai' for diffusion model images.
    """
    if image_type == "ai":
        print(f"[Image] Using AI image generation (HuggingFace SDXL)")
        builder = ImageBuilder()
    else:
        print(f"[Image] Using programmatic diagram builder (Pillow)")
        builder = DiagramBuilder()
    return builder.generate_image(post_text, strategy=strategy, intel=intel)


def post_on_linkedin(text, image_path=None):
    """Post to LinkedIn with optional image attachment."""
    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=PLAYWRIGHT_USER_DATA,
            headless=False,
            args=[
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-translate",
                "--disable-notifications",
                "--disable-popup-blocking",
                "--blink-settings=imagesEnabled=true",
            ],
        )

        page = browser.pages[0] if browser.pages else browser.new_page()
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=60000)
        time.sleep(5)

        if "login" in page.url or "signup" in page.url or "authwall" in page.url:
            print("=" * 50)
            print("First time: Please log in as Prithvi Raj")
            print("(prithviraj999@gmail.com)")
            print("Your session will be saved for next time.")
            print("=" * 50)
            input("After logging in and reaching the feed, press ENTER...")
            page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(3)

        print(f"LinkedIn loaded. URL: {page.url}")
        print("Creating post...")

        click_start_post(page)
        ensure_feed_post_composer(page)

        # 1. Type text FIRST — wait for editor to appear in the post dialog
        editor = find_editor(page)
        editor.click()
        editor.evaluate(
            "(el, txt) => { el.innerText = txt; el.dispatchEvent(new Event('input', {bubbles: true})); }",
            text,
        )
        time.sleep(1)

        # 2. Attach image AFTER text (avoids UI state change hiding the editor)
        if image_path and os.path.exists(image_path):
            try:
                attach_image(page, image_path)
                print("Waiting for image upload to complete...")
                # Wait until the image thumbnail is visible or a reasonable timeout
                page.wait_for_timeout(5000)

                # Click "Next" button after image upload to return to post composer
                click_next_button(page)
            except Exception as img_err:
                print(f"[WARN] Image attachment failed: {img_err}")
                print("Continuing to post without image...")

        # 3. Click Post
        click_post_button(page)

        print("Posted successfully!")
        print("Browser left open. Close it manually when done.")
        input("Press ENTER to close the browser...")


def click_start_post(page):
    """Click the 'Start a post' trigger on the LinkedIn feed."""
    # LinkedIn 2026: the trigger is a div[role='button'], not a <button>
    selectors = [
        "div[role='button']:has-text('Start a post')",
        "div[aria-label='Start a post']",
        "button.share-box-feed-entry__trigger",
        "button:has-text('Start a post')",
    ]
    for sel in selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            loc.click()
            print("Clicked 'Start a post'.")
            return
    # Last fallback: get_by_role with name
    page.get_by_role("button", name="Start a post").first.click()
    print("Clicked 'Start a post' (fallback).")


def ensure_feed_post_composer(page, timeout=60000):
    """Recover if LinkedIn redirects to article drafts instead of the feed post composer."""
    deadline = time.time() + (timeout / 1000)
    editor_selectors = [
        "div.ql-editor[contenteditable='true']",
        "[role='textbox'][contenteditable='true']",
        "div[data-placeholder][contenteditable='true']",
        ".share-creation-state__text-editor [contenteditable='true']",
        "[contenteditable='true']",
    ]

    while time.time() < deadline:
        current_url = page.url
        if "linkedin.com/article/" in current_url or "article/manage/drafts" in current_url:
            print(f"[INFO] Redirected to article drafts: {current_url}")
            page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            click_feed_post_trigger(page)
            page.wait_for_timeout(2000)
            continue

        for sel in editor_selectors:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                return

        page.wait_for_timeout(1000)

    raise RuntimeError("Feed post composer did not open")


def click_feed_post_trigger(page):
    """Prefer the feed share-box trigger and avoid article-related detours."""
    selectors = [
        "div.share-box-feed-entry__trigger[role='button']",
        "div.share-box-feed-entry__top-bar div[role='button']",
        "div[role='button'][aria-label='Start a post']",
        "button.share-box-feed-entry__trigger",
    ]
    for sel in selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            loc.click()
            print("Clicked feed post trigger.")
            return

    raise RuntimeError("Could not find feed post trigger")


def find_editor(page, timeout=60000):
    """Find the post text editor with multiple selector strategies."""
    editor_selectors = [
        "div.ql-editor[contenteditable='true']",
        "[role='textbox'][contenteditable='true']",
        "div[data-placeholder][contenteditable='true']",
        ".share-creation-state__text-editor [contenteditable='true']",
        "[contenteditable='true']",
    ]
    # Wait for any editor to appear
    combined = ", ".join(editor_selectors)
    page.wait_for_selector(combined, state="visible", timeout=timeout)
    # Now find the best match
    for sel in editor_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            return loc
    # Shouldn't reach here since wait_for_selector succeeded
    return page.locator("[contenteditable='true']").first


def click_next_button(page):
    """Click the 'Next' button after image upload to return to the post composer."""
    print("Looking for 'Next' button...")
    next_selectors = [
        "button:has-text('Next')",
        "button[aria-label='Next']",
        "button.share-box-footer__primary-btn:has-text('Next')",
    ]
    for sel in next_selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            loc.click()
            print("Clicked 'Next' button.")
            time.sleep(2)
            return

    # Fallback: get_by_role
    next_btn = page.get_by_role("button", name="Next").first
    if next_btn.count() > 0 and next_btn.is_visible():
        next_btn.click()
        print("Clicked 'Next' button (fallback).")
        time.sleep(2)
        return

    print("[INFO] No 'Next' button found — may not be needed for this flow.")


def click_post_button(page, timeout=60000):
    """Wait for the final publish button to become enabled and click it."""
    print("Looking for final 'Post' button...")
    deadline = time.time() + (timeout / 1000)
    selectors = [
        "button.share-actions__primary-action",
        "button.artdeco-button--primary:has-text('Post')",
        "button:has-text('Post')",
    ]

    while time.time() < deadline:
        for sel in selectors:
            loc = page.locator(sel).first
            if loc.count() == 0 or not loc.is_visible():
                continue

            disabled_attr = loc.get_attribute("disabled")
            aria_disabled = loc.get_attribute("aria-disabled")
            if disabled_attr is not None or aria_disabled == "true":
                page.wait_for_timeout(1500)
                break

            try:
                loc.scroll_into_view_if_needed()
                loc.click(timeout=5000)
                print("Clicked final 'Post' button.")
                return
            except Exception:
                try:
                    loc.click(force=True, timeout=5000)
                    print("Clicked final 'Post' button (forced).")
                    return
                except Exception:
                    try:
                        loc.evaluate("(el) => el.click()")
                        print("Clicked final 'Post' button (JS fallback).")
                        return
                    except Exception:
                        page.wait_for_timeout(1500)
                        break
        else:
            role_btn = page.get_by_role("button", name="Post", exact=True).first
            if role_btn.count() > 0 and role_btn.is_visible():
                try:
                    disabled_attr = role_btn.get_attribute("disabled")
                    aria_disabled = role_btn.get_attribute("aria-disabled")
                    if disabled_attr is None and aria_disabled != "true":
                        role_btn.click(timeout=5000)
                        print("Clicked final 'Post' button (role fallback).")
                        return
                except Exception:
                    pass
            page.wait_for_timeout(1500)

    raise RuntimeError("Final 'Post' button was not clickable before timeout")


def attach_image(page, image_path):
    abs_path = os.path.abspath(image_path)
    print(f"Attaching image: {abs_path}")

    # Try multiple selectors for the media/image button (LinkedIn changes these often)
    media_btn = None
    selectors = [
        "button[aria-label='Add media']",
        "button[aria-label='Add a photo']",
        "button[aria-label='Add an image']",
        "button.image-sharing-detour-button",
        "button.share-creation-state__detour-btn",
    ]
    for sel in selectors:
        loc = page.locator(sel).first
        if loc.count() > 0 and loc.is_visible():
            media_btn = loc
            break

    if media_btn is None:
        media_btn = page.get_by_role("button", name="Add media").first
        if media_btn.count() == 0:
            media_btn = page.get_by_role("button", name="Add a photo").first

    media_btn.wait_for(state="visible", timeout=60000)

    # Click media button and handle the file chooser
    with page.expect_file_chooser(timeout=60000) as fc_info:
        media_btn.click()
    file_chooser = fc_info.value
    file_chooser.set_files(abs_path)
    print("Image attached, waiting for upload...")

    # Wait for the image to process (look for thumbnail or upload completion)
    time.sleep(5)


def ai_mode(topic=None, with_image=True, image_type=None):
    print("=" * 50)
    print("  AI LinkedIn Agent (Prithvi Raj)")
    print("  AI Architect | AI Generalist")
    print("  Powered by Content Intelligence Memory")
    print("=" * 50)
    print()

    # Load intelligence for both post and image generation
    strategy, intel = _load_intelligence(topic)
    
    post_text = generate_post_text(topic)
    print("\n--- Generated Post ---")
    try:
        print(post_text)
    except UnicodeEncodeError:
        # Handle emoji on Windows
        print(post_text.encode('utf-8', 'replace').decode('utf-8'))
    print("--- End ---\n")

    image_path = None
    if with_image:
        # Let user choose image type if not specified via CLI
        img_type = image_type
        if not img_type:
            print("Select image type:")
            print("  [1] Diagram — clean flowchart (no API cost)")
            print("  [2] AI — generated image (HuggingFace SDXL)")
            choice = input("Choice (1/2) [default: 1]: ").strip()
            img_type = "ai" if choice == "2" else "diagram"
        image_path = generate_post_image(post_text, strategy=strategy, intel=intel, image_type=img_type)

    confirm = input("Post this to LinkedIn? (y/n): ").strip().lower()
    if confirm != "y":
        print("Cancelled.")
        return

    post_on_linkedin(post_text, image_path)


def interactive_mode():
    print("=" * 50)
    print("  LinkedIn Auto-Poster (Prithvi Raj)")
    print("=" * 50)
    print()
    print("1. SMART AI post (uses Content Intelligence Memory)")
    print("2. AI generates post from your topic (intelligence-guided)")
    print("3. Write your own post")
    print("q. Quit")
    print()
    choice = input("Choose mode: ").strip()

    if choice == "q":
        return
    elif choice == "1":
        ai_mode()
    elif choice == "2":
        topic = input("Enter topic: ").strip()
        ai_mode(topic=topic)
    elif choice == "3":
        text = input("Enter your post text:\n> ")
        if not text.strip():
            return
        image = input("Image path (press ENTER to skip): ").strip()
        image_path = image if image and os.path.exists(image) else None
        post_on_linkedin(text, image_path)
    else:
        print("Invalid choice.")


def schedule_post(topic, post_time, with_image=True):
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
    parser.add_argument("--image-type", choices=["diagram", "ai"], default="diagram",
                        help="Image type: 'diagram' (Pillow flowchart) or 'ai' (HuggingFace SDXL)")
    parser.add_argument("--schedule", "-s", type=str, help="Schedule at HH:MM (24h)")
    parser.add_argument("--scrape", action="store_true", help="Scrape posts using FeedScraper (debug)")
    parser.add_argument("--count", type=int, default=5, help="Number of posts to scrape (with --scrape)")
    args = parser.parse_args()

    if args.scrape:
        scraper = FeedScraper()
        posts = scraper.scrape(n=args.count)
        print(f"\n[SCRAPE RESULT] {len(posts)} posts scraped:")
        for i, post in enumerate(posts, 1):
            print(f"\n--- Post {i} ---\nAuthor: {post['author']}\nLikes: {post['likes']}\nComments: {post['comments']}\nImage: {post['image_used']}\nText: {post['text'][:200]}...")
        exit(0)
    if args.schedule:
        schedule_post(args.topic, args.schedule, with_image=not args.no_image)
    elif args.ai or args.topic:
        ai_mode(topic=args.topic, with_image=not args.no_image, image_type=args.image_type)
    elif args.text:
        post_on_linkedin(args.text, args.image)
    else:
        interactive_mode()
