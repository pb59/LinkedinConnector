# 🔌 System Component Dependencies & API Integration Map

## Component Interaction Matrix

```
                          ┌─────────────────────────────────────────────────┐
                          │        content_intelligence.py                  │
                          │                                                 │
            ┌─────────────┤  FeedScraper → DB → Analyzer → Insights → Gen  │
            │             │                                                 │
            │             └─────────────────────────────────────────────────┘
            │                          │
            │                          ├─────→ SQLite (content_memory.db)
            │                          │
            │                          ├─────→ ChromaDB (chroma_db/)
            │                          │
            │                          └─────→ Gemini LLM API
            │
            │             ┌─────────────────────────────────────────────────┐
            │             │          engagement_boost.py                    │
            ├────────────→│                                                 │
            │             │  PostLoader → Analyzer → Generator (Gemini)    │
            │             │                                                 │
            │             └─────────────────────────────────────────────────┘
            │                          │
            │                          ├─────→ generated_posts.json
            │                          │
            │                          └─────→ LinkedIn Profile Scanner
            │
            │             ┌─────────────────────────────────────────────────┐
            │             │            post2.py                             │
            ├────────────→│                                                 │
            │             │  Main orchestrator for post generation & pub    │
            │             │                                                 │
            │             │  1. Load strategy (content_intelligence)       │
            │             │  2. Generate post (Gemini)                      │
            │             │  3. Generate image (DiagramBuilder OR AI)      │
            │             │  4. Publish to LinkedIn (Playwright)           │
            │             │                                                 │
            │             └─────────────────────────────────────────────────┘
            │                    │
            │                    ├─────→ diagram_builder.py
            │                    │
            │                    ├─────→ image_builder.py
            │                    │
            │                    └─────→ LinkedIn Playwright Client
            │
            │             ┌─────────────────────────────────────────────────┐
            │             │          diagram_builder.py                     │
            ├────────────→│                                                 │
            │             │  DiagramBuilder class:                         │
            │             │  - Extract concepts (Gemini LLM)               │
            │             │  - Render flowchart (Pillow)                   │
            │             │  - Output PNG (57-170 KB)                      │
            │             │                                                 │
            │             └─────────────────────────────────────────────────┘
            │                          │
            │                          └─────→ PNG file (generated_images/)
            │
            │             ┌─────────────────────────────────────────────────┐
            │             │           image_builder.py                      │
            └────────────→│                                                 │
                          │  ReAct Multi-Agent System:                      │
                          │  - Planner → Prompt → Visual → Refine → Upscale│
                          │  - Uses HuggingFace SDXL API                    │
                          │  - 3-iteration improvement loop                 │
                          │                                                 │
                          └─────────────────────────────────────────────────┘
                                       │
                                       └─────→ PNG file (generated_images/)
```

---

## Detailed API Dependency Graph

### **Primary Flows** (Bold = Required)

```
┌─────────────────────────────────────────────────────────────────┐
│                      GEMINI 2.0 FLASH API                       │
│                                                                 │
│  Used by: content_intelligence.py                              │
│           engagement_boost.py                                  │
│           post2.py                                             │
│           diagram_builder.py                                  │
│                                                                 │
│  Functions:                                                    │
│  • PostAnalyzer.analyze_batch() — Classify posts             │
│  • generate_post() — Create post text                         │
│  • DiagramBuilder._extract_diagram_content() — Parse concepts │
│  • SimilarPostGenerator.generate_similar() — Variations       │
│                                                                 │
│  Quota: Free tier (high limits)                               │
│  Fallback: Groq → OpenAI                                      │
│  Error Handling: Auto-retry 5x with exponential backoff       │
│  Latency: 2-5 seconds per call                                │
└─────────────────────────────────────────────────────────────────┘
       │
       ├─────────────────────────────────────────────────────────┐
       │                                                         │
       ▼                                                         ▼
   ┌────────────────────┐                          ┌──────────────────────┐
   │   Groq API         │                          │   OpenAI API         │
   │ (Fallback #1)      │                          │  (Fallback #2)       │
   │                    │                          │                      │
   │ qwen/qwen3-32b     │                          │  gpt-4o-mini         │
   │ free tier          │                          │  Paid tier           │
   │ Faster inference   │                          │  $0.01/1K tokens     │
   └────────────────────┘                          └──────────────────────┘
```

### **Secondary Flows** (Optional)

```
┌─────────────────────────────────────────────────────────────────┐
│              HUGGINGFACE INFERENCE API (OPTIONAL)               │
│                                                                 │
│  Used by: engagement_boost.py → ImageBuilder                  │
│           post2.py (when --image-type ai)                     │
│                                                                 │
│  Model: stabilityai/stable-diffusion-xl-base-1.0              │
│                                                                 │
│  Features:                                                     │
│  • Generate base image (512x512 or 1024x1024)                 │
│  • Refine with 3-iteration loop                               │
│  • Upscale 2x (PixArt upscaler)                               │
│                                                                 │
│  Cost: $0.02-0.05 per image                                   │
│  Latency: 30-60 seconds per image                             │
│  Requires: Active HuggingFace billing account                 │
│  Fallback: Use DiagramBuilder (free, fast)                    │
└─────────────────────────────────────────────────────────────────┘
```

### **Local/System APIs**

```
┌─────────────────────────────────────────────────────────────────┐
│              PLAYWRIGHT BROWSER AUTOMATION                      │
│                                                                 │
│  Used by: content_intelligence.py → FeedScraper              │
│           engagement_boost.py → PostLoader                     │
│           post2.py → LinkedIn Publisher                        │
│                                                                 │
│  Operations:                                                   │
│  • Launch persistent browser (linkedin_session_data)          │
│  • Navigate to LinkedIn.com                                    │
│  • Extract DOM elements (posts, likes, comments)              │
│  • Fill forms & publish posts                                 │
│                                                                 │
│  Sessions: Persistent (survives reboots)                      │
│  Headless: False (visible browser window)                     │
│  Browser: Chromium (not Chrome, independent)                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Data Flow Sequence Diagrams

### **Scenario 1: content_intelligence.py --scan**

```
User
  │
  └──→ FeedScraper.scrape(n=30)
        │
        ├──→ Playwright.launch() → Browser("linkedin.com/feed")
        │
        ├──→ [Loop through feed cards]
        │    │
        │    ├──→ Extract text, author, likes, comments
        │    │
        │    ├──→ Filter: _is_ai_tech(text)
        │    │
        │    └──→ Collect 30+ posts → List[Dict]
        │
        └──→ PostAnalyzer.analyze_batch([posts])
             │
             ├──→ Batch prompt creation
             │
             ├──→ Gemini API call
             │    │ (or Groq/OpenAI fallback)
             │
             ├──→ Parse JSON response
             │    │ [{"topic": "...", "tone": "...", "style": "..."}, ...]
             │
             └──→ ContentMemoryDB.save_post() [Loop]
                  │
                  ├──→ SQLite INSERT (post_text, likes, comments, topic, tone, style)
                  │
                  └──→ ChromaDB ADD (embeddings, metadata)

Result: content_memory.db + chroma_db/ populated ✅
```

### **Scenario 2: engagement_boost.py --analyze --source profile**

```
User
  │
  └──→ PostLoader.from_profile(profile_url)
        │
        ├──→ Playwright.launch() → Browser("linkedin.com/in/prithviraj999/...")
        │
        ├──→ [Loop through your posts]
        │    │
        │    ├──→ Extract text, likes, comments
        │    │
        │    └──→ Collect ~30 posts → List[Dict]
        │
        └──→ TopPerformerAnalyzer.rank_posts(posts, top_n=10)
             │
             ├──→ Score: engagement = likes + 2*comments
             │
             ├──→ Sort descending → Top 10
             │
             ├──→ PostAnalyzer.analyze_batch([top_10_texts])
             │    │
             │    └──→ Gemini: Extract topic, tone, style
             │
             ├──→ Additional analysis:
             │    │
             │    ├──→ _extract_hooks() → First 2 sentences
             │    │
             │    ├──→ Word count
             │    │
             │    ├──→ Has question mark?
             │    │
             │    └──→ Merge all into top_posts[]
             │
             └──→ extract_patterns(top_posts)
                  │
                  ├──→ Average engagement
                  │
                  ├──→ Counter(topics, tones, styles)
                  │
                  ├──→ _extract_keywords() → Most common words
                  │
                  └──→ _aggregate_hooks() → Top 5 hooks

Result: Printed report + internal patterns dict ✅
```

### **Scenario 3: engagement_boost.py --generate**

```
User
  │
  └──→ [Load & analyze posts as in Scenario 2]
        │
        └──→ SimilarPostGenerator.generate_similar(top_posts)
             │
             ├──→ [For each top_post in top_posts:]
             │    │
             │    ├──→ Rotate through 5 hook variations
             │    │
             │    ├──→ Build VARIATION_PROMPT with:
             │    │    - Original post text
             │    │    - Engagement score
             │    │    - Topic, tone, style
             │    │    - Original hook
             │    │    - Hook variation flag
             │    │    - Target word count
             │    │
             │    ├──→ Gemini.generate_content(VARIATION_PROMPT)
             │    │    │ (or Groq/OpenAI fallback)
             │    │
             │    ├──→ Parse response
             │    │
             │    └──→ Append to generated_posts[]
             │
             └──→ Save to generated_posts.json
                  │
                  └──→ [
                        {"original_rank": 1, "text": "Generated post 1..."},
                        {"original_rank": 1, "text": "Generated post 2..."},
                        {"original_rank": 2, "text": "Generated post 3..."},
                        ...
                      ]

Result: generated_posts.json with 10-20 similar posts ✅
```

### **Scenario 4: post2.py --ai --image-type diagram**

```
User
  │
  ├──→ Load strategy from content_intelligence DB
  │    │
  │    └──→ get_trending_strategy() → {top_topic, top_tone, top_style, image_required}
  │
  ├──→ generate_post_image(post_text, image_type="diagram")
  │    │
  │    ├──→ if image_type == "diagram":
  │    │    │
  │    │    └──→ DiagramBuilder.generate_image(post_text)
  │    │         │
  │    │         ├──→ _extract_diagram_content(post_text)
  │    │         │    │
  │    │         │    ├──→ Try Gemini: "Extract 5 concepts from this post"
  │    │         │    │    │
  │    │         │    │    └──→ Parse JSON: {title, nodes, subtitle}
  │    │         │    │
  │    │         │    ├──→ Fallback: Regex keyword extraction
  │    │         │    │
  │    │         │    └──→ Return: {title: "...", nodes: [...], style: "linear"}
  │    │         │
  │    │         ├──→ _render_linear_flow(concepts)
  │    │         │    │
  │    │         │    ├──→ Create PIL.Image canvas (1200x dynamic height)
  │    │         │    │
  │    │         │    ├──→ Draw background (dark gradient)
  │    │         │    │
  │    │         │    ├──→ Draw title (8 words max, wrapped)
  │    │         │    │
  │    │         │    ├──→ Draw subtitle
  │    │         │    │
  │    │         │    ├──→ [Loop through nodes:]
  │    │         │    │    │
  │    │         │    │    ├──→ _draw_node_card(node)
  │    │         │    │    │    │
  │    │         │    │    │    ├──→ Color (from 12-color palette)
  │    │         │    │    │    │
  │    │         │    │    │    ├──→ Draw rounded rectangle
  │    │         │    │    │    │
  │    │         │    │    │    ├──→ Draw number badge (1-5)
  │    │         │    │    │    │
  │    │         │    │    │    ├──→ Draw description text
  │    │         │    │    │    │
  │    │         │    │    │    └──→ Add glow effect
  │    │         │    │    │
  │    │         │    │    └──→ Draw connecting arrows (zigzag pattern)
  │    │         │    │
  │    │         │    ├──→ Draw footer (Key Insights)
  │    │         │    │
  │    │         │    └──→ Save PNG → generated_images/diagram_TIMESTAMP.png
  │    │         │
  │    │         └──→ Return filepath
  │    │
  │    └──→ Return image path
  │
  ├──→ format_post(strategy, image_path)
  │    │
  │    ├──→ Add hashtags from strategy (topic-specific)
  │    │
  │    ├──→ Format text (trim, clean whitespace)
  │    │
  │    └──→ Return: {post_text, image_path}
  │
  └──→ linkedin_client.share_post(post_data)
       │
       ├──→ Playwright: Open LinkedIn (linkedin.com)
       │
       ├──→ Login (with saved session)
       │
       ├──→ Navigate to post creation
       │
       ├──→ Upload image from generated_images/
       │
       ├──→ Write post text
       │
       ├──→ Click "Post"
       │
       └──→ Return published URL ✅

Result: Post LIVE on LinkedIn ✅
Image: generated_images/diagram_1775070312.png (57 KB)
```

### **Scenario 5: post2.py --ai --image-type ai**

```
Same as Scenario 4, but:

generate_post_image(post_text, image_type="ai")
  │
  └──→ if image_type == "ai":
       │
       └──→ ImageBuilder.generate_image(post_text)
            │
            ├──→ ImagePlannerAgent: Analyze post for visual themes
            │
            ├──→ PromptAgent: Generate 5 SDXL-optimized prompts
            │
            ├──→ VisualDesignerAgent: HuggingFace API call
            │    │ (POST to hf_inference_api/models/stabilityai/stable-diffusion-xl-base-1.0)
            │    │
            │    └──→ Receive image (512x512 base)
            │
            ├──→ RefinerAgent (Iteration 1-3):
            │    │
            │    ├──→ Critique image quality
            │    │
            │    ├──→ Modify prompt based on critique
            │    │
            │    ├──→ HF API call again (refine)
            │    │
            │    └──→ Compare quality scores
            │
            ├──→ UpscalerAgent:
            │    │
            │    ├──→ Upscale 2x (1024x1024)
            │    │
            │    ├──→ Enhance details
            │    │
            │    └──→ Final quality check
            │
            └──→ Save PNG → generated_images/ai_image_TIMESTAMP.png (200+ KB)

Cost: $0.02-0.05 per image (HF billing)
Time: 30-60 seconds per image
Result: Creative, topic-specific image ✅
```

---

## Error Handling & Fallback Chains

### **API Call Resilience**

```
┌─────────────────────────────────────────────────────┐
│          LLM API Call Pattern                       │
└─────────────────────────────────────────────────────┘

safe_text_call(prompt)
  │
  ├──→ Try: Gemini 2.0 Flash
  │    ├──→ Success? Return response
  │    └──→ Error (429/503/RESOURCE_EXHAUSTED)?
  │         │
  │         └──→ Retry 1-5 with exponential backoff (5s, 10s, 20s, 40s, 80s)
  │
  └──→ All retries failed?
       │
       ├──→ Fallback 1: Groq (qwen3-32b)
       │    └──→ Success? Return response
       │         └──→ Fail? Continue...
       │
       └──→ Fallback 2: OpenAI (gpt-4o-mini)
            └──→ Success? Return response
                 └──→ Fail? Return None (caller handles)

Result: 95%+ success rate
```

### **Database Errors**

```
┌─────────────────────────────────────────────────────┐
│      ChromaDB Dimension Mismatch Handling          │
└─────────────────────────────────────────────────────┘

Try: collection.add(ids=[...], documents=[...], metadata=[...])
  │
  ├──→ Success? Continue
  │
  └──→ Error: "dimension mismatch"?
       │
       ├──→ Delete entire collection
       │
       ├──→ Recreate collection (fresh embedding function)
       │
       ├──→ Retry add() operation
       │
       └──→ Still fail? Log warning, continue without ChromaDB
```

### **Browser Automation Errors**

```
┌─────────────────────────────────────────────────────┐
│      Playwright Browser Lock Handling              │
└─────────────────────────────────────────────────────┘

On startup:
  │
  ├──→ Delete: SingletonCookie
  ├──→ Delete: SingletonLock
  ├──→ Delete: SingletonSocket
  ├──→ Delete: Default/LOCK
  │
  └──→ Repair: Default/Preferences
       ├──→ Load JSON
       ├──→ Set exit_type = "Normal"
       ├──→ Set exited_cleanly = True
       └──→ Save

Result: Browser launches without lock file errors ✅
```

---

## Storage Layer Dependencies

```
┌───────────────────────────────────────────────────────────┐
│            SQLite (content_memory.db)                     │
│                                                           │
│  Stores: Posts, engagement, topic/tone/style analysis    │
│  Schema: feed_posts table                                │
│  Columns: id, post_text, author, likes, comments,        │
│           topic, tone, style, image_used, chroma_id      │
│  Updates: Each new post or engagement change             │
│  Queries:                                                │
│    - get_all_posts() — All posts                         │
│    - get_trending(limit=5) — Top by engagement           │
│    - get_topic_stats() — Aggregate per topic             │
│    - find_similar() — Semantic search                    │
└───────────────────────────────────────────────────────────┘
                         │
                         │
┌───────────────────────────────────────────────────────────┐
│            ChromaDB (chroma_db/)                          │
│                                                           │
│  Stores: Vector embeddings + metadata                    │
│  Embedding: SHA256-based numpy (deterministic)           │
│  Collection: linkedin_intelligence                       │
│  Metadata: topic, tone, style, engagement scores         │
│  Queries:                                                │
│    - query() — Find similar posts by semantic similarity │
│    - add() — Index new documents                         │
│    - delete() — Remove posts (maintenance)               │
└───────────────────────────────────────────────────────────┘
                         │
                         │
┌───────────────────────────────────────────────────────────┐
│            File System (generated_images/)                │
│                                                           │
│  Stores: PNG images (diagrams or AI-generated)          │
│  Files:                                                  │
│    - diagram_TIMESTAMP.png (57-170 KB)                  │
│    - ai_image_TIMESTAMP.png (200-400 KB)               │
│  Upload: To LinkedIn via Playwright                      │
│  Cleanup: Manual (images accumulate, can be deleted)     │
└───────────────────────────────────────────────────────────┘
```

---

## Complete Call Stack Example

### User Command:
```bash
python post2.py --ai --topic "agentic_workflows" --image-type diagram
```

### Call Stack:

```
post2.py:main()
  ├──→ argparse.parse_args() → args = {ai=True, topic="agentic_workflows", image_type="diagram"}
  │
  ├──→ load_strategy()
  │    └──→ ContentMemoryDB.get_trending() → {top_topic, top_tone, top_style, ...}
  │
  ├──→ ai_mode(image_type="diagram")
  │    │
  │    ├──→ generate_post(strategy, topic_override="agentic_workflows")
  │    │    │
  │    │    ├──→ safe_text_call(prompt)
  │    │    │    ├──→ client.models.generate_content() [Gemini]
  │    │    │    └──→ Return post_text
  │    │    │
  │    │    └──→ Return: "Agentic workflows: plan, execute, evaluate, govern. ..."
  │    │
  │    ├──→ generate_post_image(post_text, "diagram")
  │    │    │
  │    │    └──→ DiagramBuilder().generate_image(post_text)
  │    │         │
  │    │         ├──→ _extract_diagram_content() [Gemini + regex]
  │    │         │    └──→ {title, nodes=[...], style="linear"}
  │    │         │
  │    │         ├──→ _render_linear_flow()
  │    │         │    ├──→ PIL.Image.new() [1200x1400]
  │    │         │    ├──→ ImageDraw.rectangle() × 5 [nodes]
  │    │         │    ├──→ ImageDraw.polygon() × 4 [arrows]
  │    │         │    └──→ image.save("diagram_1775070312.png")
  │    │         │
  │    │         └──→ Return: "generated_images/diagram_1775070312.png"
  │    │
  │    ├──→ format_post(strategy, image_path)
  │    │    └──→ Return: {post_text: "...", image: "diagram_1775070312.png"}
  │    │
  │    └──→ linkedin_client.share_post(post_data)
  │         │
  │         ├──→ Playwright: browser.goto("linkedin.com")
  │         ├──→ Login with saved session
  │         ├──→ Upload image
  │         ├──→ Write post text
  │         ├──→ Click "Post" button
  │         │
  │         └──→ Return: "https://www.linkedin.com/feed/update/..."
  │
  └──→ Print success message + URL

Total Execution Time: ~5-10 seconds
API Calls: 2 (Gemini: post generation + concept extraction)
Files Created: 1 PNG image (57 KB)
Result: Post LIVE ✅
```

---

**Version:** 1.0  
**Last Updated:** Apr 2, 2026
