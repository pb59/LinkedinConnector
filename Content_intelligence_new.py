# ============================================================
# LINKEDIN CONTENT INTELLIGENCE SYSTEM (FULL VERSION - FIXED)
# ============================================================

import os
import re
import json
import time
import hashlib
import sqlite3
import argparse
import numpy as np
from collections import Counter

from dotenv import load_dotenv
from google import genai
import chromadb
from playwright.sync_api import sync_playwright

# ---------------- ENV ----------------
load_dotenv()

TEXT_MODEL = "gemini-3-flash-preview"
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def safe_gemini_call(prompt, model=TEXT_MODEL, max_retries=5):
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
            if any(x in err for x in ["503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"]):
                wait = (2 ** attempt) * 5
                print(f"[RETRY] Gemini busy -> waiting {wait}s...")
                time.sleep(wait)
                continue
            raise

    print("[FALLBACK] Gemini failed after retries")
    return None

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_DB_PATH = os.path.join(BASE_DIR, "content_memory.db")
CHROMA_DB_PATH = os.path.join(BASE_DIR, "chroma_db")
PLAYWRIGHT_USER_DATA = os.path.join(BASE_DIR, "linkedin_session_data")

# ============================================================
# 🧠 EMBEDDING FUNCTION (NEW CHROMA COMPATIBLE)
# ============================================================
class GeminiEmbeddingFunction:
    def __call__(self, input):
        embeddings = []
        for text in input:
            if not text:
                text = "empty"

            h = hashlib.sha256(text.encode()).digest()
            vec = np.frombuffer(h, dtype=np.uint8).astype(np.float32)

            norm = np.linalg.norm(vec)
            if norm == 0:
                norm = 1.0

            embeddings.append((vec / norm).tolist())

        return embeddings

    def name(self):
        return "sha256-embedding-v2"

# ============================================================
# 🧹 CLEAN TEXT
# ============================================================
def clean_text(text):
    if not text:
        return ""
    return text.replace("\n", " ").strip()[:1000]

# ============================================================
# 🗄️ DATABASE
# ============================================================
class ContentDB:
    def __init__(self):
        self.conn = sqlite3.connect(SQLITE_DB_PATH)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

        self.chroma = chromadb.PersistentClient(path=CHROMA_DB_PATH)
        self.collection = self.chroma.get_or_create_collection(
            name="linkedin_posts",
            embedding_function=GeminiEmbeddingFunction()
        )

    def _create_tables(self):
        self.conn.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT,
            author TEXT,
            likes INTEGER,
            comments INTEGER DEFAULT 0,
            topic TEXT,
            tone TEXT,
            style TEXT,
            image_used INTEGER,
            text_hash TEXT UNIQUE
        )
        """)
        self.conn.commit()

    def insert_post(self, post, analysis):
        text = clean_text(post["text"])
        text_hash = hashlib.sha256(text.encode()).hexdigest()

        exists = self.conn.execute(
            "SELECT 1 FROM posts WHERE text_hash=?",
            (text_hash,)
        ).fetchone()

        if exists:
            return False

        self.conn.execute("""
        INSERT INTO posts (text, author, likes, comments, topic, tone, style, image_used, text_hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            text,
            post["author"],
            post["likes"],
            post["comments"],
            analysis["topic"],
            analysis["tone"],
            analysis["style"],
            int(post["image_used"]),
            text_hash
        ))
        self.conn.commit()

        self.collection.add(
            documents=[text],
            ids=[text_hash]
        )

        return True

    def get_all_posts(self):
        rows = self.conn.execute("SELECT * FROM posts").fetchall()
        return [dict(r) for r in rows]

    def find_similar(self, query, n=3):
        try:
            res = self.collection.query(query_texts=[query], n_results=n)
            return res["documents"][0]
        except Exception as e:
            print("[WARN] Semantic search failed:", e)
            return []

# ============================================================
# 🤖 ANALYZER
# ============================================================
class Analyzer:
    DEFAULT = {"topic": "General Tech", "tone": "educational", "style": "narrative"}

    def analyze(self, text):
        text = clean_text(text)

        prompt = f"""
Analyze this LinkedIn post:

{text}

Return JSON:
{{
 "topic": "...",
 "tone": "...",
 "style": "..."
}}
"""

        try:
            raw = safe_gemini_call(prompt, model=TEXT_MODEL)
            if not raw:
                return self.DEFAULT
            raw = re.sub(r"```json|```", "", raw).strip()

            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                return json.loads(match.group())

            res = client.models.generate_content(
                model=TEXT_MODEL,
                contents=prompt
            )

            raw = res.text.strip()
            raw = re.sub(r"```json|```", "", raw).strip()

            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if match:
                return json.loads(match.group())

        except Exception as e:
            print("[WARN] Analyzer failed:", e)

        return self.DEFAULT

# ============================================================
# 🔍 SCRAPER
# ============================================================
def scrape_linkedin(limit=5):
    posts = []

    with sync_playwright() as p:
        browser = p.chromium.launch_persistent_context(
            user_data_dir=PLAYWRIGHT_USER_DATA,
            headless=False
        )

        page = browser.pages[0] if browser.pages else browser.new_page()

        page.goto("https://www.linkedin.com/feed/", timeout=60000)
        

        print("Waiting for feed to load...")
        #page.wait_for_load_state("networkidle")
        page.wait_for_selector("body", timeout=60000)

        # Scroll to load posts
        for _ in range(3):
            page.mouse.wheel(0, 2000)
            time.sleep(8)

        print("Extracting posts...")

        # Updated selectors (LinkedIn 2026 safer)
        """cards = page.locator("div[data-id]").all()"""
        cards = page.locator("div.update-components-text").all()

        for c in cards[:limit]:
            try:
                text = c.inner_text()
                text = clean_text(text)

                if len(text) < 50:
                    continue

                posts.append({
                    "text": text,
                    "author": "unknown",
                    "likes": 0,
                    "comments": 0,
                    "image_used": c.locator("img").count() > 0
                })

            except:
                continue

        #browser.close()
        print(f"Scraped {len(posts)} posts")

        input("Press ENTER to close browser...")  # 👈 ADD THIS


    return posts
# ============================================================
# 🧠 STRATEGY
# ============================================================
def engagement_score(p):
    return p["likes"] + 2 * p["comments"]

def build_strategy(posts):
    if not posts:
        return {}

    top = sorted(posts, key=engagement_score, reverse=True)[:20]

    return {
        "topic": Counter([p["topic"] for p in top]).most_common(1)[0][0],
        "tone": Counter([p["tone"] for p in top]).most_common(1)[0][0],
        "style": Counter([p["style"] for p in top]).most_common(1)[0][0],
        "image_required": sum(p["image_used"] for p in top) > len(top)/2
    }

# ============================================================
# ✍️ GENERATOR (RAG ENABLED)
# ============================================================
AI_PERSONA = "You are an AI Architect writing insightful LinkedIn posts."

def generate_post(strategy, db):
    topic = strategy.get("topic", "AI trends")

    similar = db.find_similar(topic)
    context = "\n\n".join(similar)

    prompt = f"""
{AI_PERSONA}

Topic: {topic}
Tone: {strategy.get('tone')}
Style: {strategy.get('style')}

Use inspiration:
{context}

Write:
- strong hook
- short paragraphs
- real-world insight
- CTA
"""

    response_text = safe_gemini_call(prompt, model=TEXT_MODEL)
    if response_text:
        return response_text
    raise ValueError("Empty response from Gemini after retries")

    res = client.models.generate_content(
        model=TEXT_MODEL,
        contents=prompt
    )

    return res.text.strip()

# ============================================================
# 🚀 MAIN
# ============================================================
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--clear", action="store_true")
    args = parser.parse_args()

    db = ContentDB()
    analyzer = Analyzer()

    if args.clear:
        print("Clearing DB...")
        db.conn.execute("DELETE FROM posts")
        db.conn.commit()
        db.chroma.delete_collection("linkedin_posts")
        return

    if args.scan:
        posts = scrape_linkedin()
        print(f"Scraped {len(posts)} posts")

        for p in posts:
            analysis = analyzer.analyze(p["text"])
            db.insert_post(p, analysis)

        print("Stored posts.")

    if args.generate:
        posts = db.get_all_posts()
        print(f"Loaded {len(posts)} posts")

        strategy = build_strategy(posts)
        print("Strategy:", strategy)

        post = generate_post(strategy, db)

        print("\n--- GENERATED POST ---\n")
        print(post)


if __name__ == "__main__":
    main()
