# Social Media AI Agent — System Architecture

## 🏗️ System Overview

This is a multi-stage AI-powered LinkedIn content generation and posting system that:
1. **Analyzes** trending posts and user engagement patterns
2. **Learns** what works (topics, tones, styles)
3. **Generates** similar high-engagement posts
4. **Visualizes** concepts as professional diagrams
5. **Posts** to LinkedIn with optimal timing

---

## 📊 Data Flow Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                          USER INTERACTION                           │
│                         (CLI Entry Points)                          │
└──────────┬──────────────┬──────────────┬──────────────┬─────────────┘
           │              │              │              │
           ▼              ▼              ▼              ▼
    ┌─────────────┬─────────────┬─────────────┬─────────────┐
    │Content      │Engagement   │Post Gen.    │Post Posting │
    │Intelligence │Boost        │(post2.py)   │(LinkedIn)   │
    └─────────────┴─────────────┴─────────────┴─────────────┘
           │              │              │              │
           └──────┬───────┴──────┬───────┴──────┬───────┘
                  │              │              │
                  ▼              ▼              ▼
        ┌─────────────────────────────────────────────┐
        │     AI/LLM Processing Layer                 │
        │  ┌────────────────────────────────────────┐ │
        │  │ Gemini / Groq / OpenAI                 │ │
        │  │ - Content Analysis                     │ │
        │  │ - Post Generation                      │ │
        │  │ - Pattern Extraction                   │ │
        │  └────────────────────────────────────────┘ │
        └─────────────────────────────────────────────┘
           │              │              │
           └──────┬───────┴──────┬───────┘
                  │              │
                  ▼              ▼
        ┌─────────────────────────────────────────────┐
        │     Image Generation Layer                  │
        │  ┌────────────────────────────────────────┐ │
        │  │ DiagramBuilder (Pillow - Deterministic)│ │
        │  │ OR ImageBuilder (HF SDXL - AI)        │ │
        │  └────────────────────────────────────────┘ │
        └─────────────────────────────────────────────┘
           │              │              │
           └──────┬───────┴──────┬───────┘
                  │              │
                  ▼              ▼
        ┌──────────────────────────────────┐
        │    Storage & Memory Layer        │
        │  ┌──────────────────────────────┐│
        │  │ SQLite (Structured)          ││
        │  │ - Posts metadata             ││
        │  │ - Engagement metrics         ││
        │  │ - Topic/Tone/Style patterns  ││
        │  ├──────────────────────────────┤│
        │  │ ChromaDB (Semantic)          ││
        │  │ - Vector embeddings          ││
        │  │ - Similarity search          ││
        │  ├──────────────────────────────┤│
        │  │ File System                  ││
        │  │ - Generated images           ││
        │  │ - Generated posts (JSON)     ││
        │  └──────────────────────────────┘│
        └──────────────────────────────────┘
                     │
                     ▼
        ┌──────────────────────────────────┐
        │    External Integrations         │
        │  ┌──────────────────────────────┐│
        │  │ LinkedIn Playwright Browser  ││
        │  │ - Feed scraping              ││
        │  │ - Post publishing            ││
        │  │ - Profile engagement lookup  ││
        │  ├──────────────────────────────┤│
        │  │ HuggingFace Inference API    ││
        │  │ - SDXL image generation      ││
        │  └──────────────────────────────┘│
        └──────────────────────────────────┘
```

---

## 🔄 Module Interactions

### **Phase 1: Content Intelligence** (`content_intelligence.py`)
**Purpose:** Scrape LinkedIn feed, analyze posts, build engagement strategy

```
┌─────────────────────────────────────┐
│        FeedScraper                  │
│  - Opens LinkedIn feed              │
│  - Scrolls to load posts            │
│  - Extracts text/likes/comments     │
│  - Filters AI/Tech keywords         │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│     ContentMemoryDB                 │
│  - SQLite: posts metadata           │
│  - ChromaDB: embeddings/search      │
│  - save_post()                      │
│  - find_similar()                   │
│  - get_trending()                   │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│      PostAnalyzer                   │
│  - Batch classify posts             │
│  - Extract: topic, tone, style      │
│  - Uses Gemini LLM                  │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│     InsightsEngine                  │
│  - Query best topics/tones/styles   │
│  - Image impact analysis            │
│  - Generate report                  │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│   build_strategy()                  │
│   + generate_post()                 │
│  - Top performer patterns           │
│  - Generate similar post            │
└─────────────────────────────────────┘
```

**CLI Usage:**
```bash
python content_intelligence.py --scan --count 30
python content_intelligence.py --insights
python content_intelligence.py --generate --topic "AI Agents"
```

---

### **Phase 2: Engagement Boost** (`engagement_boost.py`)
**Purpose:** Analyze your historical posts, extract winning patterns, generate variations

```
┌──────────────────────────────────────┐
│       PostLoader                     │
│  - from_database()  (SQLite)         │
│  - from_csv()       (Local file)     │
│  - from_json()      (Local file)     │
│  - from_profile()   (LinkedIn scrape)│
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   TopPerformerAnalyzer               │
│  - rank_posts()                      │
│  - extract_patterns()                │
│  - extract_hooks()                   │
│  - extract_keywords()                │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   SimilarPostGenerator                │
│  - generate_similar()                │
│  - Create variations (5 hooks)       │
│  - Rate-limited API calls            │
│  - Uses Gemini LLM                   │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│    generated_posts.json              │
│  [                                   │
│    {                                 │
│      "original_rank": 1,             │
│      "text": "Generated post...",    │
│      "based_on_topic": "AI Agents"  │
│    },                                │
│    ...                               │
│  ]                                   │
└──────────────────────────────────────┘
```

**CLI Usage:**
```bash
python engagement_boost.py --analyze --source profile
python engagement_boost.py --generate --count 5 --source profile
python engagement_boost.py --interactive --source profile
```

---

### **Phase 3: Post Generation & Publishing** (`post2.py`)
**Purpose:** Generate complete LinkedIn posts with images and publish

```
┌─────────────────────────────────────┐
│    CLI Arguments                    │
│  --ai                               │
│  --topic "topic_name"               │
│  --image-type (diagram|ai)          │
│  --post "custom post text"          │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│   load_strategy()                   │
│  - Load from content_intelligence   │
│  - Query trending topics/tones      │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│   generate_post_image()             │
│  - Topic = strategy override        │
│  - Select image builder:            │
│    • DiagramBuilder (default)       │
│    • ImageBuilder (AI)              │
└────────────┬────────────────────────┘
             │
    ┌────────┴────────┐
    │                 │
    ▼                 ▼
┌─────────────┐   ┌──────────────────┐
│DiagramBuilder│   │ImageBuilder      │
│- Pillow      │   │- HF SDXL         │
│- Fast        │   │- 3-iter refine   │
│- Deterministic│   │- Requires credits│
└────────┬────┘   └────────┬─────────┘
         │                 │
         └────────┬────────┘
                  │
                  ▼
        ┌──────────────────┐
        │   image.png      │
        │  (57KB - 170KB)  │
        └────────┬─────────┘
                 │
                 ▼
┌─────────────────────────────────────┐
│   format_post()                     │
│  - Add hashtags from strategy       │
│  - Structure post text              │
└────────────┬────────────────────────┘
             │
             ▼
┌─────────────────────────────────────┐
│   linkedin_client.share_post()      │
│  - Open Playwright browser          │
│  - Login to LinkedIn                │
│  - Upload image                     │
│  - Publish post text + image        │
│  - Wait for confirmation            │
└─────────────────────────────────────┘
```

**CLI Usage:**
```bash
python post2.py --ai --topic "agentic_workflows"
python post2.py --ai --topic "rag_systems" --image-type diagram
python post2.py --ai --image-type ai
```

---

### **Phase 4: Visual Rendering** (`diagram_builder.py`)
**Purpose:** Generate professional diagrams (no AI hallucinations)

```
┌──────────────────────────────────────┐
│   DiagramBuilder()                   │
│   .generate_image(post_text)         │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│  _extract_diagram_content()          │
│  - Parse post text with Gemini LLM  │
│  - Fallback: regex keyword matching  │
│  - Extract: title, nodes, subtitle   │
│  - Return: {title, nodes[], style}   │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│  _render_linear_flow() OR            │
│  _render_hub_spoke()                 │
│  - Choose layout based on structure  │
│  - Create PIL Image canvas           │
│  - Draw nodes with colors/badges     │
│  - Draw arrows between nodes         │
│  - Add title + subtitle              │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│  _draw_node_card()                   │
│  - Pillow box rendering              │
│  - Gradient background               │
│  - Numbered badge (1-5)              │
│  - Description text + glow           │
│  - Dynamic sizing                    │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   diagram_TIMESTAMP.png              │
│  - 57KB (avg) - 170KB (max)         │
│  - 1200x800 to 1200x2000px          │
│  - Professional dark theme           │
│  - 100% correct English text         │
└──────────────────────────────────────┘
```

**Key Features:**
- Zero AI hallucination (deterministic rendering)
- Automatic height scaling per content
- 12-color dark theme with glows
- Numbered nodes (1-5)
- Professional zigzag layout
- Fast generation (<1s)

---

### **Phase 5: AI Image Generation** (`image_builder.py`)
**Purpose:** Generate creative images with iterative refinement

```
┌──────────────────────────────────────┐
│   ImageBuilder()                     │
│   .generate_image(post_text)         │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   ImagePlannerAgent                  │
│  - Analyze post for visual concepts  │
│  - Extract key themes/emotions       │
│  - Plan 3-5 design angles            │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   PromptAgent                        │
│  - Generate SDXL-optimized 5 prompts │
│  - High visual quality keywords      │
│  - Style + composition guidelines    │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   VisualDesignerAgent                │
│  - Create base image (HF SDXL)       │
│  - Score visibility + alignment      │
│  - Pass to RefinerAgent              │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   RefinerAgent (Iteration 1-3)       │
│  - Critique previous image           │
│  - Refine prompt + parameters        │
│  - Regenerate and improve            │
│  - Track quality improvements        │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   UpscalerAgent                      │
│  - Upscale final image (2x)          │
│  - Enhance details                   │
│  - Final quality check               │
└────────────┬─────────────────────────┘
             │
             ▼
┌──────────────────────────────────────┐
│   image_TIMESTAMP.png                │
│  - 150KB - 400KB                     │
│  - 1024x1024 upscaled                │
│  - High visual quality               │
│  - Topic-appropriate                 │
│  - Requires HF credits (paid)        │
└──────────────────────────────────────┘
```

**Requirements:**
- HuggingFace API token with active credits
- 3-iteration refinement loop
- Better for creative/visual posts
- Higher latency (30-60s per image)

---

## 💾 Data Model

### SQLite Schema (content_memory.db)
```sql
CREATE TABLE feed_posts (
    id          INTEGER PRIMARY KEY,
    post_text   TEXT NOT NULL,
    author      TEXT DEFAULT '',
    likes       INTEGER DEFAULT 0,
    comments    INTEGER DEFAULT 0,
    topic       TEXT DEFAULT '',
    tone        TEXT DEFAULT '',
    style       TEXT DEFAULT '',
    image_used  INTEGER DEFAULT 0,
    captured_at TEXT DEFAULT (datetime('now')),
    chroma_id   TEXT DEFAULT '',
    text_hash   TEXT UNIQUE
);
```

### ChromaDB (chroma_db/)
- **Collection:** `linkedin_intelligence`
- **Embeddings:** SHA256-based numpy vectors (deterministic)
- **Metadata:** topic, tone, style, engagement metrics
- **Use case:** Semantic similarity search for related posts

### File Storage
```
generated_images/
  └─ diagram_1775070312.png        (Pillow rendered)
  └─ ai_image_1775070450.png       (HF SDXL)
  
generated_posts/
  └─ generated_posts.json          (Engagement boost output)

linkedin_session_data/
  └─ [Browser cache + cookies]     (Persistent login)
```

---

## 🔌 External API Integrations

| API | Purpose | Provider | Cost |
|-----|---------|----------|------|
| **Gemini 2.0 Flash** | LLM analysis, post generation | Google | Free tier (high quota) |
| **Groq** | Alternative LLM (faster) | Groq | Free tier + paid |
| **OpenAI (gpt-4o-mini)** | Alternative LLM (fallback) | OpenAI | Paid (~$0.01/1K tokens) |
| **HuggingFace SDXL** | Image generation (optional) | HuggingFace | Paid ($0.01-0.02/img) |
| **Playwright** | Browser automation | Open source | Free |
| **LinkedIn** | Feed scraping, post publishing | LinkedIn | Free (scraped) |

---

## 🎯 Complete User Workflow

### Scenario: Generate & Post High-Engagement Content

```
Step 1: ANALYZE (Day 1)
  $ python content_intelligence.py --scan --count 30
  $ python content_intelligence.py --insights
  ↓ Stores posts in SQLite + ChromaDB
  ↓ Reports trending topics/tones/styles

Step 2: LEARN FROM BEST (Day 1)
  $ python engagement_boost.py --analyze --source profile
  ↓ Loads your 30 recent posts
  ↓ Identifies top 10 by engagement
  ↓ Extracts winning patterns (hooks, keywords, structure)

Step 3: GENERATE VARIATIONS (Day 2)
  $ python engagement_boost.py --generate --count 5 --source profile
  ↓ Creates 5-10 similar posts based on top performers
  ↓ Saves to generated_posts.json for review

Step 4: PUBLISH WITH IMAGE (Day 2)
  $ python post2.py --ai --topic "agentic_workflows" --image-type diagram
  ↓ Loads strategy from Step 1
  ↓ Generates/selects post text
  ↓ Creates diagram (deterministic, fast)
  ↓ Opens LinkedIn browser
  ↓ Publishes post + image
  ↓ Returns engagement URL

Step 5: MONITOR & ITERATE (Day 3+)
  $ python content_intelligence.py --scan --count 10
  $ python content_intelligence.py --insights
  ↓ Captures new posts (yours + feed)
  ↓ Updates engagement metrics
  ↓ Refines strategy based on performance
```

---

## 📈 System Resilience

| Layer | Failure | Fallback |
|-------|---------|----------|
| LLM (Gemini) | 503/429 timeout | Auto-retry (5x with exponential backoff) → Groq → OpenAI |
| Image Generation | HF credits depleted | Use DiagramBuilder (no cost) |
| LinkedIn Login | Stale session | Prompts for manual login, saves new session |
| ChromaDB | Dimension mismatch | Recreates collection + reindexes |
| Browser | Lock file corruption | Auto-cleared on startup |

---

## 🚀 Performance Metrics

| Operation | Time | Resource |
|-----------|------|----------|
| Feed scrape (5 posts) | 30-60s | ~50MB RAM, Playwright |
| Post analysis (batch) | 5-10s | Gemini API call |
| Diagram generation | <1s | PIL, local |
| AI image generation | 30-60s | HF API, $0.02-0.05 |
| Post publishing | 15-30s | Playwright, LinkedIn |
| **Total workflow** | **2-5 min** | **Low resource** |

---

## 🔐 Security & Privacy

- ✅ Credentials stored in `.env` (not committed)
- ✅ LinkedIn session cached locally (survives reboots)
- ✅ No data stored on external servers
- ✅ Posts only published to your own account
- ✅ All LLM calls use official APIs

---

## 📋 Dependencies

```
python 3.10+
playwright>=1.40    # Browser automation
pillow>=10.0        # Image rendering
google-genai         # Gemini API
groq                 # Groq API (optional)
openai               # OpenAI API (optional)
chromadb>=0.4        # Vector DB
huggingface_hub      # HF API client
python-dotenv        # Secrets management
```

---

## 🎓 Architecture Decisions

1. **Dual-mode image generation:** DiagramBuilder (fast, free) + ImageBuilder (creative, paid)
2. **Multi-LLM fallback:** Gemini → Groq → OpenAI for reliability
3. **Batch analysis:** Reduces API calls by 30% (1 call for 20 posts vs 20 calls)
4. **Persistent browser session:** Avoids repeated LinkedIn logins
5. **Semantic + structured storage:** ChromaDB for similarity + SQLite for analytics
6. **Modular CLI:** Each component works independently (content_intelligence, engagement_boost, post2)

---

## 🔄 Future Enhancements

- [ ] Scheduled posting (cron-based)
- [ ] A/B testing (test 2 image types, compare engagement)
- [ ] Category-specific strategies (RAG vs Agents vs MLOps)
- [ ] Sentiment analysis per post
- [ ] Competitor benchmarking
- [ ] LinkedIn comment auto-response agent
- [ ] Post calendar UI

---

**Last Updated:** Apr 2, 2026  
**Version:** 1.0 (MVP Release)
