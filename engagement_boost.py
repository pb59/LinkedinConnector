"""
Engagement Boost Engine
========================
Analyzes your top 10 most-engaging posts and generates similar content
to drive higher interaction and network growth.

Features:
- Load your historical 30+ posts (from LinkedIn profile, CSV, or database)
- Identify top 10 performers by engagement score (likes + 2*comments)
- Extract winning patterns (tone, style, topic, hooks, length)
- Generate 3-5 similar high-engagement posts per top performer
- Batch generate variations to test different angles

Usage:
    python engagement_boost.py --analyze
    python engagement_boost.py --analyze --source csv:my_posts.csv
    python engagement_boost.py --generate --count 5
    python engagement_boost.py --generate --count 10 --posts-source database
    python engagement_boost.py --interactive
"""

import os
import re
import json
import csv
import time
import hashlib
import argparse
from collections import Counter
from typing import List, Dict, Tuple

from dotenv import load_dotenv
from google import genai

# Import from content_intelligence for reuse
from content_intelligence import (
    safe_text_call,
    ContentMemoryDB,
    PostAnalyzer,
    engagement_score,
    TEXT_MODEL,
    GROQ_TEXT_MODEL,
    OPENAI_TEXT_MODEL,
)

from playwright.sync_api import sync_playwright

load_dotenv()

# ── AI Config ──────────────────────────────────────────────────────────────────
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

# ═══════════════════════════════════════════════════════════════════════════════
# Post Loader — Multiple Sources
# ═══════════════════════════════════════════════════════════════════════════════

class PostLoader:
    """Load user's historical posts from various sources."""

    @staticmethod
    def from_csv(filepath: str, text_column: str = "text", 
                  likes_column: str = "likes", comments_column: str = "comments") -> List[Dict]:
        """Load posts from CSV file."""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"CSV file not found: {filepath}")
        
        posts = []
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        post = {
                            "text": row.get(text_column, "").strip(),
                            "likes": int(row.get(likes_column, 0) or 0),
                            "comments": int(row.get(comments_column, 0) or 0),
                            "author": row.get("author", "You"),
                            "source": "csv",
                        }
                        if post["text"]:  # Only include non-empty posts
                            posts.append(post)
                    except (ValueError, KeyError) as e:
                        print(f"[WARN] Skipping malformed CSV row: {e}")
                        continue
        except Exception as e:
            raise ValueError(f"Failed to read CSV: {e}")
        
        print(f"[OK] Loaded {len(posts)} posts from CSV: {filepath}")
        return posts

    @staticmethod
    def from_json(filepath: str) -> List[Dict]:
        """Load posts from JSON file (array of post objects)."""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"JSON file not found: {filepath}")
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            raise ValueError(f"Failed to read JSON: {e}")
        
        if not isinstance(data, list):
            raise ValueError("JSON must be array of posts")
        
        posts = []
        for item in data:
            if isinstance(item, dict) and item.get("text"):
                posts.append({
                    "text": item["text"],
                    "likes": int(item.get("likes", 0) or 0),
                    "comments": int(item.get("comments", 0) or 0),
                    "author": item.get("author", "You"),
                    "source": "json",
                })
        
        print(f"[OK] Loaded {len(posts)} posts from JSON: {filepath}")
        return posts

    @staticmethod
    def from_database(limit: int = 30) -> List[Dict]:
        """Load posts from content_intelligence database."""
        db = ContentMemoryDB()
        try:
            rows = db.get_all_posts()
            posts = [
                {
                    "text": r["post_text"],
                    "likes": r["likes"],
                    "comments": r["comments"],
                    "author": r["author"] or "You",
                    "topic": r.get("topic", ""),
                    "tone": r.get("tone", ""),
                    "style": r.get("style", ""),
                    "source": "database",
                }
                for r in rows[:limit]
            ]
            print(f"[OK] Loaded {len(posts)} posts from database")
            return posts
        finally:
            db.close()

    @staticmethod
    def from_profile(profile_url: str = None, max_posts: int = 30) -> List[Dict]:
        """
        Scrape user's own LinkedIn profile to get historical posts.
        Opens profile page and scrolls to collect posts.
        """
        BASE_DIR = os.path.dirname(os.path.abspath(__file__))
        USER_DATA = os.path.join(BASE_DIR, "linkedin_session_data")
        
        # Use provided URL or default to Prithvi's profile
        if not profile_url:
            profile_url = "https://www.linkedin.com/in/prithviraj999/recent-activity/all/"
            print("\n" + "="*60)
            print("  SCRAPE YOUR POSTS")
            print("="*60)
            print("\n  Opening: https://www.linkedin.com/in/prithviraj999/recent-activity/all/")
            print("  Scrolling to collect your recent posts...\n")
            print()
        
        posts = []
        try:
            from content_intelligence import _clear_browser_locks, _repair_browser_preferences, _is_ai_tech, _parse_count
            
            _clear_browser_locks(USER_DATA)
            _repair_browser_preferences(USER_DATA)
            
            with sync_playwright() as p:
                browser = p.chromium.launch_persistent_context(
                    user_data_dir=USER_DATA,
                    headless=False,
                    args=[
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-extensions",
                        "--disable-notifications",
                        "--disable-popup-blocking",
                    ],
                )
                
                try:
                    page = browser.pages[0] if browser.pages else browser.new_page()
                    page.goto(profile_url, wait_until="domcontentloaded", timeout=60000)
                    time.sleep(3)
                    
                    print(f"Scrolling your profile to collect ~{max_posts} posts...")
                    
                    # Scroll to load posts
                    for i in range(max_posts // 3):
                        page.mouse.wheel(0, 3000)
                        time.sleep(1.5)
                        if i % 5 == 0:
                            print(f"  Scrolled {i+1} rounds...")
                    
                    time.sleep(2)
                    
                    # Extract posts from profile
                    cards = page.locator("div.feed-shared-update-v2, [data-urn*='activity']").all()
                    print(f"Found {len(cards)} candidate posts. Extracting...\n")
                    
                    for card in cards:
                        if len(posts) >= max_posts:
                            break
                        
                        try:
                            # Get text
                            text_elem = card.locator("div.update-components-text, span.break-words").first
                            if text_elem.count() == 0:
                                continue
                            text = text_elem.inner_text(timeout=1000).strip()
                            if len(text) < 50:
                                continue
                            
                            # Get likes
                            likes_elem = card.locator(".social-details-social-counts__reactions-count, button[aria-label*='reaction'] span").first
                            likes_text = likes_elem.inner_text(timeout=500) if likes_elem.count() > 0 else "0"
                            likes = _parse_count(likes_text)
                            
                            # Get comments
                            comments_elem = card.locator(".social-details-social-counts__comments a, button[aria-label*='comment'] span").first
                            comments_text = comments_elem.inner_text(timeout=500) if comments_elem.count() > 0 else "0"
                            comments = _parse_count(comments_text)
                            
                            posts.append({
                                "text": text,
                                "likes": likes,
                                "comments": comments,
                                "author": "You",
                                "source": "profile",
                            })
                            
                            print(f"  [+] ❤ {likes:>4}  💬 {comments:>2}  \"{text[:60]}...\"")
                        
                        except Exception as e:
                            continue
                
                finally:
                    browser.close()
        
        except Exception as e:
            print(f"[ERROR] Profile scraping failed: {e}")
            return []
        
        print(f"\n[OK] Scraped {len(posts)} posts from profile")
        return posts


# ═══════════════════════════════════════════════════════════════════════════════
# Top Performer Analysis
# ═══════════════════════════════════════════════════════════════════════════════

class TopPerformerAnalyzer:
    """Extract patterns from top-performing posts."""
    
    def __init__(self):
        self.analyzer = PostAnalyzer()
    
    def rank_posts(self, posts: List[Dict], top_n: int = 10) -> List[Dict]:
        """
        Rank posts by engagement score.
        Returns top N with analysis (topic, tone, style, hooks, etc).
        """
        if not posts:
            return []
        
        # Score posts
        scored = [
            {**p, "engagement_score": engagement_score(p)}
            for p in posts
        ]
        
        # Sort by engagement
        ranked = sorted(scored, key=lambda x: x["engagement_score"], reverse=True)[:top_n]
        
        # Analyze each top post
        texts = [p["text"] for p in ranked]
        analyses = self.analyzer.analyze_batch(texts)
        
        # Merge analysis
        for post, analysis in zip(ranked, analyses):
            post.update(analysis)
            post["hooks"] = self._extract_hooks(post["text"])
            post["length"] = len(post["text"].split())
            post["has_question"] = "?" in post["text"]
        
        return ranked
    
    def _extract_hooks(self, text: str) -> List[str]:
        """Extract first 1-2 sentences as hooks (usually the attention-grabber)."""
        # Split by periods/question marks
        sentences = re.split(r'[.!?]+', text)
        hooks = [s.strip() for s in sentences[:2] if s.strip() and len(s.strip()) > 10]
        return hooks
    
    def extract_patterns(self, top_posts: List[Dict]) -> Dict:
        """
        Analyze top posts and extract winning patterns.
        Returns dict with themes, common phrases, structure patterns, etc.
        """
        if not top_posts:
            return {}
        
        patterns = {
            "avg_engagement": sum(p["engagement_score"] for p in top_posts) / len(top_posts),
            "avg_length": sum(p.get("length", 0) for p in top_posts) / len(top_posts),
            "topics": Counter([p.get("topic", "General") for p in top_posts]),
            "tones": Counter([p.get("tone", "educational") for p in top_posts]),
            "styles": Counter([p.get("style", "narrative") for p in top_posts]),
            "questions_ratio": sum(1 for p in top_posts if p.get("has_question")) / len(top_posts),
            "common_keywords": self._extract_keywords(top_posts),
            "top_hooks": self._aggregate_hooks(top_posts),
        }
        
        return patterns
    
    def _extract_keywords(self, posts: List[Dict], top_k: int = 15) -> List[Tuple]:
        """Extract most common keywords from top posts."""
        all_text = " ".join([p["text"].lower() for p in posts])
        
        # Remove common words
        stopwords = {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
            "of", "with", "by", "is", "are", "was", "be", "you", "i", "we", "they",
            "this", "that", "it", "as", "from", "if", "have", "has", "do", "does",
        }
        
        # Extract words (minimal regex)
        words = re.findall(r'\b[a-z]{3,}\b', all_text)
        filtered = [w for w in words if w not in stopwords and len(w) > 3]
        
        return Counter(filtered).most_common(top_k)
    
    def _aggregate_hooks(self, posts: List[Dict], top_k: int = 5) -> List[str]:
        """Get most impactful opening hooks."""
        all_hooks = []
        for p in posts:
            all_hooks.extend(p.get("hooks", []))
        
        # Return unique top hooks by frequency
        return [h for h, _ in Counter(all_hooks).most_common(top_k)]


# ═══════════════════════════════════════════════════════════════════════════════
# Similar Post Generator
# ═══════════════════════════════════════════════════════════════════════════════

PERSONA = """You are Prithvi Raj — an AI Architect writing about enterprise AI, systems thinking, and real-world impact.
Your writing is sharp, insightful, and cuts through the hype.
You write for CTOs, tech leaders, and architects who appreciate nuance.
No fluff. Real value."""

VARIATION_PROMPT = """\
{persona}

A recent high-engagement post of yours got significant traction:

ORIGINAL POST:
"{original_post}"

Engagement: {engagement} interactions (likes + comments)

ANALYSIS OF WINNING ELEMENTS:
- Topic: {topic}
- Tone: {tone}
- Style: {style}
- Opening Hook: "{hook}"
- Word Count: ~{length} words
- Opens with Question: {has_question}

Your task: Generate a SIMILAR but FRESH post that:
1. Targets the same topic: {topic}
2. Uses the same tone: {tone}
3. Uses the same style: {style}
4. {hook_variation}
5. Stays around {length} words
6. Addresses a related but different angle or challenge
7. Maintains your unique voice and insights

Requirements:
- New insight (don't copy the original)
- Could be a follow-up angle, deeper dive, or related challenge
- Same level of engagement potential
- Includes a thought-provoking question or call-to-thought
- Natural 2-3 hashtags at end

GENERATE THE POST (no intro/explanation):
"""

class SimilarPostGenerator:
    """Generate variations of top-performing posts."""
    
    def __init__(self, patterns: Dict = None):
        self.patterns = patterns or {}
    
    def generate_similar(self, original_post: Dict, 
                        angle: str = None, 
                        count: int = 1) -> List[str]:
        """
        Generate similar posts based on a top performer.
        
        Args:
            original_post: Dict with text, topic, tone, style, hooks, engagement_score, etc
            angle: Optional override for variation angle
            count: Number of variations to generate
        
        Returns:
            List of generated post texts
        """
        generated = []
        
        for i in range(count):
            # Vary the hook approach
            variations = [
                "Start with a contrarian statement",
                "Start with a surprising statistic or insight",
                "Start with a question that challenges assumptions",
                "Start with a provocative question",
                "Start with a bold claim followed by explanation",
            ]
            hook_var = variations[i % len(variations)]
            
            prompt = VARIATION_PROMPT.format(
                persona=PERSONA,
                original_post=original_post["text"],
                engagement=original_post["engagement_score"],
                topic=original_post.get("topic", "AI/Tech"),
                tone=original_post.get("tone", "educational"),
                style=original_post.get("style", "narrative"),
                hook=original_post.get("hooks", [""])[0],
                hook_variation=hook_var,
                length=original_post.get("length", 150),
                has_question=original_post.get("has_question", False),
            )
            
            response = safe_text_call(
                prompt,
                gemini_model=TEXT_MODEL,
                groq_model=GROQ_TEXT_MODEL,
                openai_model=OPENAI_TEXT_MODEL,
            )
            
            if response:
                generated.append(response.strip())
            else:
                print(f"[WARN] Failed to generate variation {i+1}")
        
        return generated


# ═══════════════════════════════════════════════════════════════════════════════
# Main Workflow
# ═══════════════════════════════════════════════════════════════════════════════

def load_posts(source: str = "database", max_posts: int = 30) -> List[Dict]:
    """
    Load posts from specified source.
    
    Supported formats:
    - "database" — from content_intelligence SQLite
    - "csv:path/to/file.csv" — from CSV
    - "json:path/to/file.json" — from JSON
    - "profile" or "profile:url" — scrape from LinkedIn profile
    """
    if source.startswith("csv:"):
        filepath = source[4:].strip()
        return PostLoader.from_csv(filepath)
    elif source.startswith("json:"):
        filepath = source[5:].strip()
        return PostLoader.from_json(filepath)
    elif source == "profile" or source.startswith("profile:"):
        url = source.split(":", 1)[1].strip() if ":" in source else None
        return PostLoader.from_profile(url, max_posts)
    else:  # default: database
        return PostLoader.from_database(limit=max_posts)


def run_analysis(source: str = "database", max_posts: int = 30):
    """Analyze top posts and show winning patterns."""
    sep = "=" * 70
    
    print(f"\n{sep}")
    print("   ENGAGEMENT ANALYSIS — Top 10 Post Patterns")
    print(f"{sep}\n")
    
    # Load posts
    print(f"Loading up to {max_posts} posts from {source}...")
    posts = load_posts(source, max_posts)
    
    if not posts:
        print("[ERROR] No posts loaded. Check your source.")
        return
    
    print(f"[OK] Loaded {len(posts)} posts\n")
    
    # Analyze top performers
    analyzer = TopPerformerAnalyzer()
    top_posts = analyzer.rank_posts(posts, top_n=10)
    
    print(f"{'#':<3} {'Engagement':<15} {'Topic':<20} {'Tone':<15} {'Style':<15}")
    print("-" * 70)
    for i, post in enumerate(top_posts, 1):
        print(f"{i:<3} {post['engagement_score']:<15.0f} "
              f"{post.get('topic', 'Unknown'):<20} "
              f"{post.get('tone', 'Unknown'):<15} "
              f"{post.get('style', 'Unknown'):<15}")
    
    # Extract patterns
    print(f"\n{sep}")
    print("   WINNING PATTERNS (from top 10)")
    print(f"{sep}\n")
    
    patterns = analyzer.extract_patterns(top_posts)
    
    print(f"  Average Engagement:        {patterns['avg_engagement']:.0f} interactions")
    print(f"  Average Post Length:       {patterns['avg_length']:.0f} words")
    print(f"  % Posts with Questions:    {patterns['questions_ratio']*100:.0f}%")
    
    print(f"\n  Most Common Topics:")
    for topic, count in patterns["topics"].most_common(3):
        print(f"    - {topic:<30} {count}/10 posts")
    
    print(f"\n  Best Performing Tones:")
    for tone, count in patterns["tones"].most_common(3):
        print(f"    - {tone:<30} {count}/10 posts")
    
    print(f"\n  Best Performing Styles:")
    for style, count in patterns["styles"].most_common(3):
        print(f"    - {style:<30} {count}/10 posts")
    
    print(f"\n  Top Keywords:")
    for kw, count in patterns["common_keywords"][:8]:
        print(f"    - {kw:<20} (appears {count}x)")
    
    print(f"\n  Strong Opening Hooks:")
    for i, hook in enumerate(patterns["top_hooks"], 1):
        print(f"    {i}. {hook[:70]}...")
    
    print(f"\n{sep}\n")


def run_generation(source: str = "database", count: int = 5, max_posts: int = 30,
                   interactive: bool = False):
    """Generate similar posts based on top performers."""
    sep = "=" * 70
    
    print(f"\n{sep}")
    print("   SIMILAR POST GENERATION")
    print(f"{sep}\n")
    
    # Load and analyze
    print(f"Loading posts from {source}...")
    posts = load_posts(source, max_posts)
    
    if not posts:
        print("[ERROR] No posts loaded.")
        return
    
    analyzer = TopPerformerAnalyzer()
    top_posts = analyzer.rank_posts(posts, top_n=10)
    
    print(f"[OK] Analyzing {len(top_posts)} top performers\n")
    
    patterns = analyzer.extract_patterns(top_posts)
    generator = SimilarPostGenerator(patterns)
    
    # Generate variations
    generated_posts = []
    
    for i, top_post in enumerate(top_posts[:count], 1):
        print(f"\n{'-'*70}")
        print(f"Generating variations for Top Post #{i}")
        print(f"{'-'*70}")
        print(f"Original: {top_post['text'][:100]}...")
        print(f"Engagement: {top_post['engagement_score']:.0f}  |  "
              f"Topic: {top_post.get('topic', 'Unknown')}  |  "
              f"Tone: {top_post.get('tone', 'Unknown')}")
        print()
        
        # Generate 2 variations per top post by default, 1 if interactive
        variations_count = 1 if interactive else 2
        
        print(f"Generating {variations_count} variation(s)...")
        variations = generator.generate_similar(top_post, count=variations_count)
        
        for j, variant in enumerate(variations, 1):
            generated_posts.append({
                "original_rank": i,
                "variation": j,
                "text": variant,
                "based_on_topic": top_post.get("topic", "Unknown"),
            })
            
            print(f"\n  VARIATION {j}:")
            print(f"  {variant[:200]}...")
            
            if interactive:
                print()
                response = input("  Save this post? (y/n): ").strip().lower()
                if response != 'y':
                    generated_posts.pop()
        
        time.sleep(1)  # Rate limit
    
    # Save results
    print(f"\n{sep}")
    print(f"Generated {len(generated_posts)} similar posts")
    print(f"{sep}\n")
    
    # Offer to save
    if generated_posts:
        save = input("Save generated posts to file? (y/n): ").strip().lower()
        if save == 'y':
            output_file = "generated_posts.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(generated_posts, f, indent=2, ensure_ascii=False)
            print(f"[OK] Saved to {output_file}")
    
    return generated_posts


# ═══════════════════════════════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Engagement Boost — Analyze & generate high-engagement posts",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python engagement_boost.py --analyze
  python engagement_boost.py --analyze --source database
  python engagement_boost.py --analyze --source csv:my_posts.csv
  python engagement_boost.py --analyze --source profile
  python engagement_boost.py --generate --count 5
  python engagement_boost.py --generate --count 10 --source csv:posts.csv
  python engagement_boost.py --interactive --source profile
        """,
    )
    parser.add_argument(
        "--analyze", action="store_true",
        help="Analyze your posts and extract winning patterns"
    )
    parser.add_argument(
        "--generate", action="store_true",
        help="Generate similar posts based on top performers"
    )
    parser.add_argument(
        "--interactive", action="store_true",
        help="Interactive mode: generate and manually approve each post"
    )
    parser.add_argument(
        "--source", type=str, default="database",
        help="Post source: database | csv:path | json:path | profile (default: database)"
    )
    parser.add_argument(
        "--count", "-n", type=int, default=5,
        help="Number of posts to generate (default: 5)"
    )
    parser.add_argument(
        "--max-posts", type=int, default=30,
        help="Max posts to load from source (default: 30)"
    )
    
    args = parser.parse_args()
    
    if not any([args.analyze, args.generate, args.interactive]):
        parser.print_help()
        return
    
    try:
        if args.analyze:
            run_analysis(source=args.source, max_posts=args.max_posts)
        
        if args.generate or args.interactive:
            run_generation(
                source=args.source,
                count=args.count,
                max_posts=args.max_posts,
                interactive=args.interactive
            )
    
    except Exception as e:
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
