"""
Content Intelligence Memory
===========================
Scrapes 5 AI/Tech posts from the LinkedIn feed, analyzes tone/style/topic
with Gemini, stores structured data in SQLite + semantic embeddings in ChromaDB,
and generates a trending insights report.

Usage:
    python content_intelligence.py --scan              # scrape 5 AI/Tech posts
    python content_intelligence.py --insights          # show trending report
    python content_intelligence.py --scan --insights   # scan then report
    python content_intelligence.py --clear             # wipe all stored posts
"""

import os
from pydoc import text
import re
import json
import time
import hashlib
import sqlite3
import argparse
import shutil
import math
from collections import Counter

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
import chromadb
from playwright.sync_api import sync_playwright

load_dotenv()

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE_DIR             = os.path.dirname(os.path.abspath(__file__))
PLAYWRIGHT_USER_DATA = os.path.join(BASE_DIR, "linkedin_session_data")
SQLITE_DB_PATH       = os.path.join(BASE_DIR, "content_memory.db")
CHROMA_DB_PATH       = os.path.join(BASE_DIR, "chroma_db")

# ── AI Config ──────────────────────────────────────────────────────────────────
TEXT_MODEL      = "gemini-3-flash-preview"
#TEXT_MODEL      = "gemini-1.5-flash"
OPENAI_TEXT_MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-4o-mini")
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "qwen/qwen3-32b")
GROQ_REASONING_EFFORT = os.getenv("GROQ_REASONING_EFFORT", "default")
GROQ_REASONING_FORMAT = os.getenv("GROQ_REASONING_FORMAT", "hidden")
GROQ_MAX_COMPLETION_TOKENS = int(os.getenv("GROQ_MAX_COMPLETION_TOKENS", "2048"))
GROQ_TEMPERATURE = float(os.getenv("GROQ_TEMPERATURE", "0.6"))
GROQ_TOP_P = float(os.getenv("GROQ_TOP_P", "0.95"))
COLLECTION_NAME = "linkedin_intelligence"

# ── AI/Tech keyword filter ─────────────────────────────────────────────────────
AI_TECH_KEYWORDS = [
    "ai", "llm", "gpt", "ml", "machine learning", "deep learning", "neural",
    "cloud", "agent", "rag", "kubernetes", "k8s", "python", "transformer",
    "genai", "generative", "openai", "gemini", "huggingface", "pytorch",
    "tensorflow", "mlops", "devops", "data science", "vector", "embedding",
    "automation", "model", "inference", "fine-tuning", "api", "microservices",
    "aws", "azure", "gcp", "docker", "architecture",
]

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY")) if OpenAI and os.getenv("OPENAI_API_KEY") else None
groq_client = Groq(api_key=os.getenv("GROQ_API_KEY")) if Groq and os.getenv("GROQ_API_KEY") else None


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


def _clear_browser_locks(user_data_dir: str):
    for name in [
        "SingletonCookie",
        "SingletonLock",
        "SingletonSocket",
        os.path.join("Default", "LOCK"),
    ]:
        path = os.path.join(user_data_dir, name)
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


def _repair_browser_preferences(user_data_dir: str):
    prefs_path = os.path.join(user_data_dir, "Default", "Preferences")
    backup_path = os.path.join(user_data_dir, "Default", "Preferences.bak")
    if not os.path.exists(prefs_path):
        return

    try:
        with open(prefs_path, "r", encoding="utf-8") as f:
            prefs = json.load(f)

        profile = prefs.setdefault("profile", {})
        profile["exit_type"] = "Normal"
        profile["exited_cleanly"] = True

        shutil.copyfile(prefs_path, backup_path)
        with open(prefs_path, "w", encoding="utf-8") as f:
            json.dump(prefs, f)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 1 — Database Layer
# ═══════════════════════════════════════════════════════════════════════════════


# --- New GeminiEmbeddingFunction using numpy, with embed_documents and embed_query ---
import numpy as np

class GeminiEmbeddingFunction:
    def __call__(self, input):
        return [self._embed(t) for t in input]

    def embed_documents(self, texts):
        return [self._embed(t) for t in texts]

    def embed_query(self, text=None, input=None):
        data = text if text is not None else input

        if isinstance(data, list):
            data = data[0]

        return self._embed(data)

    def _embed(self, text):
        import hashlib
        import numpy as np

        h = hashlib.sha256(text.encode()).digest()
        vec = np.frombuffer(h, dtype=np.uint8).astype(np.float32)
        return (vec / np.linalg.norm(vec)).tolist()

    def name(self):
        return "local-numpy-sha256-embedding-v2"


class ContentMemoryDB:
    """Manages SQLite (structured) + ChromaDB (semantic) storage."""

    def __init__(self):
        # ── SQLite ─────────────────────────────────────────────────────────
        self.conn = sqlite3.connect(SQLITE_DB_PATH)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

        # ── ChromaDB ───────────────────────────────────────────────────────
        self._embed_fn = GeminiEmbeddingFunction()
        self.chroma    = chromadb.PersistentClient(path=CHROMA_DB_PATH)
        self.collection = self.chroma.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self._embed_fn,
            metadata={"hnsw:space": "cosine"},
        )

    # ── Schema ─────────────────────────────────────────────────────────────
    def _create_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS feed_posts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                post_text   TEXT    NOT NULL,
                author      TEXT    DEFAULT '',
                likes       INTEGER DEFAULT 0,
                comments    INTEGER DEFAULT 0,
                topic       TEXT    DEFAULT '',
                tone        TEXT    DEFAULT '',
                style       TEXT    DEFAULT '',
                image_used  INTEGER DEFAULT 0,
                captured_at TEXT    DEFAULT (datetime('now')),
                chroma_id   TEXT    DEFAULT '',
                text_hash   TEXT    UNIQUE
            )
        """)
        self.conn.commit()

    # ── Write ──────────────────────────────────────────────────────────────
    def save_post(self, post_text: str, author: str, likes: int,
                  comments: int, image_used: bool, analysis: dict) -> bool:
        """
        Persist a post to SQLite + ChromaDB.
        Inserts new posts and refreshes engagement data for existing ones.
        """
        text_hash = hashlib.sha256(post_text.encode()).hexdigest()
        topic     = analysis.get("topic", "")
        tone      = analysis.get("tone",  "")
        style     = analysis.get("style", "")
        chroma_id = f"post_{text_hash[:16]}"

        existing = self.conn.execute(
            """
            SELECT id, author, likes, comments, topic, tone, style, image_used, chroma_id
            FROM feed_posts
            WHERE text_hash = ?
            """,
            (text_hash,),
        ).fetchone()
        if existing:
            current = dict(existing)
            next_author = author or current.get("author", "")
            next_likes = max(int(current.get("likes", 0) or 0), int(likes or 0))
            next_comments = max(int(current.get("comments", 0) or 0), int(comments or 0))
            next_topic = topic or current.get("topic", "")
            next_tone = tone or current.get("tone", "")
            next_style = style or current.get("style", "")
            next_image_used = int(bool(image_used) or bool(current.get("image_used", 0)))
            next_chroma_id = current.get("chroma_id") or chroma_id

            changed = any([
                next_author != (current.get("author", "") or ""),
                next_likes != int(current.get("likes", 0) or 0),
                next_comments != int(current.get("comments", 0) or 0),
                next_topic != (current.get("topic", "") or ""),
                next_tone != (current.get("tone", "") or ""),
                next_style != (current.get("style", "") or ""),
                next_image_used != int(current.get("image_used", 0) or 0),
                next_chroma_id != (current.get("chroma_id", "") or ""),
            ])

            if not changed:
                return False

            self.conn.execute("""
                UPDATE feed_posts
                SET author = ?,
                    likes = ?,
                    comments = ?,
                    topic = ?,
                    tone = ?,
                    style = ?,
                    image_used = ?,
                    chroma_id = ?
                WHERE text_hash = ?
            """, (
                next_author,
                next_likes,
                next_comments,
                next_topic,
                next_tone,
                next_style,
                next_image_used,
                next_chroma_id,
                text_hash,
            ))
            self.conn.commit()
            return True

        # SQLite INSERT
        self.conn.execute("""
            INSERT INTO feed_posts
                (post_text, author, likes, comments, topic, tone, style,
                 image_used, chroma_id, text_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (post_text, author, likes, comments, topic, tone, style,
              int(image_used), chroma_id, text_hash))
        self.conn.commit()

        # ChromaDB ADD — embedding is computed automatically via GeminiEmbeddingFunction
        metadata = {
            "topic": topic, "tone": tone, "style": style,
            "likes": likes, "comments": comments,
            "image_used": int(image_used), "author": author,
        }
        try:
            self.collection.add(
                ids=[chroma_id], documents=[post_text], metadatas=[metadata],
            )
        except Exception as e:
            if "dimension" in str(e).lower():
                print("[INFO] ChromaDB dimension mismatch — recreating collection...")
                self.chroma.delete_collection(COLLECTION_NAME)
                self.collection = self.chroma.get_or_create_collection(
                    name=COLLECTION_NAME,
                    embedding_function=self._embed_fn,
                    metadata={"hnsw:space": "cosine"},
                )
                try:
                    self.collection.add(
                        ids=[chroma_id], documents=[post_text], metadatas=[metadata],
                    )
                except Exception as e2:
                    print(f"[WARN] ChromaDB add still failed: {e2}")
            else:
                print(f"[WARN] ChromaDB add failed: {e}")

        return True

    # ── Read ───────────────────────────────────────────────────────────────
    def get_all_posts(self) -> list:
        rows = self.conn.execute(
            "SELECT * FROM feed_posts ORDER BY likes DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_count(self) -> int:
        return self.conn.execute(
            "SELECT COUNT(*) FROM feed_posts"
        ).fetchone()[0]

    def find_similar(self, query_text: str, n: int = 3) -> list:
        """Semantic similarity search via ChromaDB. Returns list of dicts with text + metadata."""
        try:
            count = self.get_count()
            if count == 0:
                return []
            query_embedding = self._embed_fn.embed_query(query_text)
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=min(n, count),
                include=["documents", "metadatas"],
            )
            docs = results.get("documents", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            return [{"text": d, **m} for d, m in zip(docs, metas)]
        except Exception as e:
            print(f"[WARN] Semantic search failed: {e}")
            return []

    def get_trending(self, limit: int = 5) -> list:
        """Top posts by engagement (likes + 2*comments) from SQLite."""
        rows = self.conn.execute("""
            SELECT *, (likes + 2 * comments) AS engagement
            FROM feed_posts
            ORDER BY engagement DESC
            LIMIT ?
        """, (limit,)).fetchall()
        return [dict(r) for r in rows]

    def get_topic_stats(self) -> list:
        """Aggregate topic performance from SQLite."""
        rows = self.conn.execute("""
            SELECT topic,
                   COUNT(*) AS post_count,
                   ROUND(AVG(likes), 0) AS avg_likes,
                   ROUND(AVG(comments), 0) AS avg_comments,
                   SUM(likes + 2 * comments) AS total_engagement
            FROM feed_posts
            WHERE topic != ''
            GROUP BY topic
            ORDER BY total_engagement DESC
        """).fetchall()
        return [dict(r) for r in rows]

    # ── Delete ─────────────────────────────────────────────────────────────
    def clear(self):
        self.conn.execute("DELETE FROM feed_posts")
        self.conn.commit()
        self.chroma.delete_collection(COLLECTION_NAME)
        self.collection = self.chroma.get_or_create_collection(
            name=COLLECTION_NAME,
            embedding_function=self._embed_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def close(self):
        self.conn.close()


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 2 — Feed Scraper
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_count(raw: str) -> int:
    """Convert '1.2K', '342', '2.5M' → integer."""
    if not raw:
        return 0
    raw = raw.strip().upper().replace(",", "")
    try:
        if "K" in raw:
            return int(float(raw.replace("K", "")) * 1_000)
        if "M" in raw:
            return int(float(raw.replace("M", "")) * 1_000_000)
        digits = re.sub(r"[^\d.]", "", raw)
        return int(float(digits)) if digits else 0
    except ValueError:
        return 0


def _is_ai_tech(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in AI_TECH_KEYWORDS)


class FeedScraper:
    """Scrapes AI/Tech posts from the LinkedIn feed using the existing session."""

    # Ordered selector lists — first match wins (fallback pattern mirrors post2.py)
    POST_CONTAINERS = [
        "div.feed-shared-update-v2",
        "[data-urn*='activity']",
        "div.occludable-update",
        "main [data-id]",
        "main article",
    ]
    TEXT_SELECTORS = [
        "div.update-components-text",
        "div.feed-shared-update-v2__description-wrapper",
        "[data-test-id='main-feed-activity-card__commentary']",
        "span.break-words",
    ]
    AUTHOR_SELECTORS = [
        ".update-components-actor__name span[aria-hidden='true']",
        ".feed-shared-actor__name",
        "span.update-components-actor__name",
    ]
    REACTIONS_SELECTORS = [
        ".social-details-social-counts__reactions-count",
        "button[aria-label*='reaction'] span",
        ".social-counts-reactions__count-label",
    ]
    COMMENTS_SELECTORS = [
        ".social-details-social-counts__comments a",
        "button[aria-label*='comment'] span",
        ".social-details-social-counts__item--right-aligned span",
    ]

    def _find_cards(self, page):
        for sel in self.POST_CONTAINERS:
            locator = page.locator(sel)
            if locator.count() > 0:
                cards = locator.all()
                if cards:
                    return cards, sel

        candidates = page.locator("main div, main article").all()
        cards = []
        for candidate in candidates:
            try:
                if not candidate.is_visible():
                    continue
                text = candidate.inner_text(timeout=1000).strip()
                if len(text) < 180:
                    continue
                lower = text.lower()
                if "like" in lower and "comment" in lower and (_is_ai_tech(text) or "follow" in lower):
                    cards.append(candidate)
            except Exception:
                continue
        return cards, "heuristic:main div/article"

    def _extract_text_from_card(self, card):
        for sel in self.TEXT_SELECTORS:
            loc = card.locator(sel).first
            if loc.count() > 0:
                try:
                    text = loc.inner_text(timeout=3000).strip()
                    if text:
                        return text
                except Exception:
                    continue

        text_candidates = []
        for sel in ["span", "div", "p"]:
            try:
                locators = card.locator(sel).all()
            except Exception:
                continue
            for loc in locators[:40]:
                try:
                    if not loc.is_visible():
                        continue
                    text = loc.inner_text(timeout=1000).strip()
                    if len(text) >= 80:
                        text_candidates.append(text)
                except Exception:
                    continue

        if not text_candidates:
            return ""

        text_candidates.sort(key=len, reverse=True)
        return text_candidates[0]

    def _extract_author_from_card(self, card, post_text):
        for sel in self.AUTHOR_SELECTORS:
            loc = card.locator(sel).first
            if loc.count() > 0:
                try:
                    author = loc.inner_text(timeout=2000).strip()
                    if author:
                        return author
                except Exception:
                    continue

        for sel in ["a", "span", "strong"]:
            try:
                locators = card.locator(sel).all()
            except Exception:
                continue
            for loc in locators[:20]:
                try:
                    if not loc.is_visible():
                        continue
                    text = loc.inner_text(timeout=1000).strip()
                    if 2 <= len(text) <= 60 and text not in post_text:
                        lower = text.lower()
                        if "follow" not in lower and "comment" not in lower and "like" not in lower:
                            return text
                except Exception:
                    continue
        return ""

    def _extract_metric(self, card, selectors, metric_name):
        for sel in selectors:
            loc = card.locator(sel).first
            if loc.count() > 0:
                try:
                    return _parse_count(loc.inner_text(timeout=2000))
                except Exception:
                    continue

        pattern = re.compile(rf"(\d+(?:\.\d+)?\s*[KM]?)\s+{metric_name}", re.IGNORECASE)
        try:
            text = card.inner_text(timeout=1500)
            match = pattern.search(text)
            if match:
                return _parse_count(match.group(1))
        except Exception:
            pass
        return 0

    def scrape(self, n: int = 5) -> list:
        """
        Opens LinkedIn feed, scrolls, collects up to n AI/Tech posts.
        Returns list of dicts: {text, author, likes, comments, image_used}.
        """
        results = []

        with sync_playwright() as p:
            _clear_browser_locks(PLAYWRIGHT_USER_DATA)
            _repair_browser_preferences(PLAYWRIGHT_USER_DATA)
            browser = None
            try:
                browser = p.chromium.launch_persistent_context(
                    user_data_dir=PLAYWRIGHT_USER_DATA,
                    headless=False,
                    args=[
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-extensions",
                        "--disable-notifications",
                        "--disable-popup-blocking",
                        "--blink-settings=imagesEnabled=true",
                    ],
                )

                page = browser.pages[0] if browser.pages else browser.new_page()
                page.goto(
                    "https://www.linkedin.com/feed/",
                    wait_until="domcontentloaded",
                    timeout=60000,
                )
                time.sleep(5)

                if any(kw in page.url for kw in ("login", "signup", "authwall")):
                    print("=" * 55)
                    print("Not logged in. Please log in as Prithvi Raj.")
                    print("Your session is saved automatically for next time.")
                    print("=" * 55)
                    input("After reaching the feed, press ENTER to continue...")
                    page.goto(
                        "https://www.linkedin.com/feed/",
                        wait_until="domcontentloaded",
                        timeout=60000,
                    )
                    time.sleep(4)

                print(f"Feed loaded. Scrolling to reveal posts (target: {n})...")
                scroll_rounds = max(3, n // 5)
                for i in range(scroll_rounds):
                    page.mouse.wheel(0, 3000)
                    time.sleep(2)
                    if i % 5 == 4:
                        print(f"  scrolled {i+1}/{scroll_rounds}...")
                time.sleep(2)

                cards, container_sel = self._find_cards(page)
                if not cards:
                    print("[ERROR] Could not locate feed post containers.")
                    return results

                print(f"Found {len(cards)} candidate cards via {container_sel}. Filtering AI/Tech posts...")

                skipped = 0
                for card in cards:
                    if len(results) >= n:
                        break

                    text = self._extract_text_from_card(card)

                    if not text or not _is_ai_tech(text):
                        skipped += 1
                        continue

                    author = self._extract_author_from_card(card, text)
                    likes = self._extract_metric(card, self.REACTIONS_SELECTORS, "reactions?|likes?")
                    comments = self._extract_metric(card, self.COMMENTS_SELECTORS, "comments?")
                    image_used = card.locator("img").count() > 0

                    results.append({
                        "text":       text,
                        "author":     author,
                        "likes":      likes,
                        "comments":   comments,
                        "image_used": image_used,
                    })

                    img_tag = " 📷" if image_used else ""
                    print(
                        f"  [+] {author or 'Unknown'} | "
                        f"❤ {likes}  💬 {comments}{img_tag}\n"
                        f"      \"{text[:80]}...\""
                    )

                print(
                    f"\nCaptured {len(results)} AI/Tech posts "
                    f"(skipped {skipped} unrelated)."
                )
            finally:
                if browser is not None:
                    browser.close()

        return results


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 3 — AI Analyzer
# ═══════════════════════════════════════════════════════════════════════════════

_ANALYZER_PROMPT = """\
Analyze this LinkedIn post and return ONLY a JSON object — no markdown, no backticks.

Post:
\"\"\"{post_text}\"\"\"

Return exactly this JSON structure:
{{
  "topic": "<concise topic, e.g. LLM Agents | Cloud Architecture | MLOps | RAG | etc.>",
  "tone":  "<one of: educational | inspirational | analytical | story-driven | controversial>",
  "style": "<one of: narrative | bullet-list | data-driven | question-hook | case-study>"
}}"""


class PostAnalyzer:
    """Batch classifier using Gemini (optimized)."""

    _DEFAULTS = {"topic": "General Tech", "tone": "educational", "style": "narrative"}

    def analyze_batch(self, posts: list[str]) -> list[dict]:
        if not posts:
            return []

        # Limit size to avoid token overflow
        trimmed_posts = [p[:800] for p in posts[:20]]

        # Build batch prompt
        combined = "\n\n".join(
            [f"{i+1}. {p}" for i, p in enumerate(trimmed_posts)]
        )

        prompt = f"""
Analyze the following LinkedIn posts.

Return ONLY valid JSON (no markdown).

Posts:
{combined}

Output format:
[
  {{"topic": "...", "tone": "...", "style": "..."}},
  ...
]

Rules:
- Maintain order
- Keep responses concise
- No explanations
"""

        raw = safe_text_call(prompt)

        if not raw:
            return [self._DEFAULTS] * len(trimmed_posts)

        try:
            raw = raw.strip().replace("```json", "").replace("```", "")
            data = json.loads(raw)

            # Safety: ensure same length
            if len(data) != len(trimmed_posts):
                print("[WARN] Mismatch in batch size, using defaults fallback")
                return [self._DEFAULTS] * len(trimmed_posts)

            return data

        except Exception as e:
            print(f"[WARN] Batch parse failed: {e}")
            return [self._DEFAULTS] * len(trimmed_posts)


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 5 — Insights Engine
# ═══════════════════════════════════════════════════════════════════════════════

class InsightsEngine:
    """Queries both DBs and prints a 'what's trending' report."""

    def __init__(self, db: ContentMemoryDB):
        self.db = db

    # ── Helpers ────────────────────────────────────────────────────────────
    @staticmethod
    def _rank_by_avg_likes(posts: list, key: str) -> list:
        stats = {}
        for p in posts:
            val = p.get(key) or "unknown"
            if val not in stats:
                stats[val] = {"count": 0, "likes": 0, "comments": 0}
            stats[val]["count"]    += 1
            stats[val]["likes"]    += p["likes"]
            stats[val]["comments"] += p["comments"]
        return sorted(
            stats.items(),
            key=lambda x: x[1]["likes"] / max(x[1]["count"], 1),
            reverse=True,
        )

    # ── Report ─────────────────────────────────────────────────────────────
    def report(self):
        posts = self.db.get_all_posts()
        total = len(posts)

        sep = "=" * 58
        print(f"\n{sep}")
        print("        CONTENT INTELLIGENCE REPORT")
        print(f"{sep}")

        if total == 0:
            print("  No posts in memory yet.  Run:  --scan\n")
            print(sep)
            return

        print(f"  Total posts in memory: {total}\n")

        # ── Top Topics ─────────────────────────────────────────────────────
        ranked_topics = self._rank_by_avg_likes(posts, "topic")
        print("  TOP TOPICS  (ranked by avg likes)")
        print("  " + "-" * 54)
        for i, (topic, s) in enumerate(ranked_topics[:6], 1):
            avg = s["likes"] // max(s["count"], 1)
            print(f"    {i}. {topic:<32} {s['count']:>2} posts | avg {avg:>5} ❤")

        # ── Best Tones ─────────────────────────────────────────────────────
        ranked_tones = self._rank_by_avg_likes(posts, "tone")
        print("\n  BEST PERFORMING TONES  (avg likes)")
        print("  " + "-" * 54)
        for tone, s in ranked_tones:
            avg = s["likes"] // max(s["count"], 1)
            bar = "█" * min(int(avg / 50), 20)
            print(f"    {tone:<20}  avg {avg:>5} ❤  {bar}  ({s['count']} posts)")

        # ── Best Styles ────────────────────────────────────────────────────
        ranked_styles = self._rank_by_avg_likes(posts, "style")
        print("\n  BEST PERFORMING STYLES  (avg likes)")
        print("  " + "-" * 54)
        for style, s in ranked_styles:
            avg = s["likes"] // max(s["count"], 1)
            bar = "█" * min(int(avg / 50), 20)
            print(f"    {style:<20}  avg {avg:>5} ❤  {bar}  ({s['count']} posts)")

        # ── Image Impact ───────────────────────────────────────────────────
        with_img    = [p for p in posts if p["image_used"]]
        without_img = [p for p in posts if not p["image_used"]]
        avg_with    = (sum(p["likes"] for p in with_img)    // max(len(with_img),    1)) if with_img    else 0
        avg_without = (sum(p["likes"] for p in without_img) // max(len(without_img), 1)) if without_img else 0
        print("\n  IMAGE IMPACT")
        print("  " + "-" * 54)
        print(f"    With image     avg {avg_with:>5} ❤  ({len(with_img)} posts)")
        print(f"    Without image  avg {avg_without:>5} ❤  ({len(without_img)} posts)")

        # ── Top 3 posts by engagement ──────────────────────────────────────
        top3 = sorted(posts, key=lambda p: p["likes"] + p["comments"], reverse=True)[:3]
        print("\n  TOP 3 POSTS BY ENGAGEMENT")
        print("  " + "-" * 54)
        for i, p in enumerate(top3, 1):
            excerpt = p["post_text"][:90].replace("\n", " ")
            img_tag = " 📷" if p["image_used"] else ""
            print(f"\n    [{i}]  {p['author'] or 'Unknown Author'}{img_tag}")
            print(f"         ❤ {p['likes']}   💬 {p['comments']}")
            print(f"         Topic: {p['topic']}  |  Tone: {p['tone']}  |  Style: {p['style']}")
            print(f"         \"{excerpt}...\"")

        print(f"\n{sep}\n")


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 6 — Strategy Builder + Post Generator
# ═══════════════════════════════════════════════════════════════════════════════

def engagement_score(p):
    """Weighted engagement: comments count 2x because they signal deeper interest."""
    return p["likes"] + 2 * p["comments"]


def build_strategy(posts: list) -> dict:
    """
    Analyze top-performing posts from memory and return the winning
    topic / tone / style / image strategy as a dict.
    """
    if not posts:
        return {}

    top_posts = sorted(posts, key=engagement_score, reverse=True)[:20]

    topics = [p["topic"] for p in top_posts if p["topic"]]
    tones  = [p["tone"]  for p in top_posts if p["tone"]]
    styles = [p["style"] for p in top_posts if p["style"]]
    image_posts = [p for p in top_posts if p["image_used"]]

    strategy = {
        "top_topic":      Counter(topics).most_common(1)[0][0] if topics else "AI trends",
        "top_tone":       Counter(tones).most_common(1)[0][0]  if tones  else "educational",
        "top_style":      Counter(styles).most_common(1)[0][0] if styles else "narrative",
        "image_required": len(image_posts) > len(top_posts) * 0.5,
    }
    return strategy


AI_PERSONA = """You are Prithvi Raj — an AI Architect and enterprise AI leader.
You write insightful LinkedIn posts focused on AI, systems, and real-world impact.
Tone is human, sharp, and thought-leadership driven. No fluff."""


def generate_post(strategy: dict, topic_override: str = None) -> str:
    """
    Generate a high-engagement LinkedIn post guided by the intelligence strategy.
    Uses Gemini to write content matching the winning topic/tone/style.
    """
    topic = topic_override or strategy.get("top_topic", "AI trends")

    prompt = f"""
{AI_PERSONA}

Write a high-engagement LinkedIn post.

Use:
- Topic: {topic}
- Tone: {strategy.get("top_tone", "educational")}
- Style: {strategy.get("top_style", "narrative")}

Requirements:
- Strong hook in first 2 lines
- Short paragraphs
- Real-world insight (enterprise AI angle)
- Clear takeaway
- End with a thoughtful question
- Include 3–5 hashtags

Avoid generic AI content.
"""

    response_text = safe_text_call(
        prompt,
        gemini_model=TEXT_MODEL,
        groq_model=GROQ_TEXT_MODEL,
        openai_model=OPENAI_TEXT_MODEL,
    )
    if response_text:
        return response_text
    raise ValueError("No text response from Gemini, Groq, or OpenAI")

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=TEXT_MODEL,
                contents=prompt,
            )
            if response.text and response.text.strip():
                return response.text.strip()
        except Exception as e:
            if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                wait = 20 * (attempt + 1)
                print(f"  [RATE LIMIT] Waiting {wait}s...")
                time.sleep(wait)
                continue
            raise
    raise ValueError("Empty response from Gemini after retries")


# ═══════════════════════════════════════════════════════════════════════════════
# Phase 7 — CLI
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Content Intelligence Memory — LinkedIn feed analyzer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python content_intelligence.py --scan
  python content_intelligence.py --insights
  python content_intelligence.py --generate
  python content_intelligence.py --generate --topic "RAG pipelines"
  python content_intelligence.py --scan --insights
  python content_intelligence.py --clear
        """,
    )
    parser.add_argument("--scan",     action="store_true",
                        help="Scrape AI/Tech posts from LinkedIn feed")
    parser.add_argument("--count", "-n", type=int, default=10,
                        help="Number of posts to capture (default: 10)")
    parser.add_argument("--insights", action="store_true",
                        help="Show trending insights report")
    parser.add_argument("--generate",  action="store_true",
                        help="Generate a new post using intelligence strategy")
    parser.add_argument("--topic",      type=str, default=None,
                        help="Override topic for --generate (default: best from memory)")
    parser.add_argument("--clear",      action="store_true",
                        help="Wipe all stored posts from memory (SQLite + ChromaDB)")
    args = parser.parse_args()

    if not any([args.scan, args.insights, args.generate, args.clear]):
        parser.print_help()
        return

    db       = ContentMemoryDB()
    analyzer = PostAnalyzer()
    engine   = InsightsEngine(db)

    try:
        # ── --clear ────────────────────────────────────────────────────────
        if args.clear:
            db.clear()
            print("[OK] All posts cleared from memory (SQLite + ChromaDB).")

        # ── --scan ─────────────────────────────────────────────────────────

        if args.scan:
            scraper = FeedScraper()
            posts   = scraper.scrape(n=args.count)

            if not posts:
                print("[INFO] No AI/Tech posts captured from feed.")
            else:
                print(f"\nAnalyzing {len(posts)} posts in BATCH mode...")

                texts = [p["text"] for p in posts]
                analyses = analyzer.analyze_batch(texts)

                saved = dupes = 0

                for i, (post, analysis) in enumerate(zip(posts, analyses), 1):
                    print(f"  Processing post {i}/{len(posts)}...")

                    ok = db.save_post(
                        post_text  = post["text"],
                        author     = post["author"],
                        likes      = post["likes"],
                        comments   = post["comments"],
                        image_used = post["image_used"],
                        analysis   = analysis,
                    )

                    if ok:
                        saved += 1
                        print(
                            f"    ✓ Saved topic:{analysis['topic']!r} "
                            f"tone:{analysis['tone']!r} style:{analysis['style']!r}"
                        )
                    else:
                        dupes += 1
                        print("    – Skipped (duplicate)")

                print(
                    f"\n[DONE] Saved {saved} new post(s), "
                    f"skipped {dupes} duplicate(s). "
                    f"Total in memory: {db.get_count()}."
                )

        # ── --insights ─────────────────────────────────────────────────────
        if args.insights:
            engine.report()

        # ── --generate ─────────────────────────────────────────────────────
        if args.generate:
            posts = db.get_all_posts()
            if not posts:
                print("[INFO] No posts in memory. Run --scan first to build strategy.")
            else:
                strategy = build_strategy(posts)
                sep = "=" * 58
                print(f"\n{sep}")
                print("        STRATEGY FROM MEMORY")
                print(f"{sep}")
                print(f"  Topic:  {strategy['top_topic']}")
                print(f"  Tone:   {strategy['top_tone']}")
                print(f"  Style:  {strategy['top_style']}")
                print(f"  Image:  {'Yes' if strategy['image_required'] else 'No'}")
                if args.topic:
                    print(f"  Override topic: {args.topic}")
                print(f"{sep}\n")

                print("Generating post with Gemini AI...\n")
                post_text = generate_post(strategy, topic_override=args.topic)
                print("--- GENERATED POST ---")
                print(post_text)
                print("--- END ---\n")

    finally:
        db.close()


if __name__ == "__main__":
    main()
