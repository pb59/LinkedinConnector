# 🚀 Quick Start Guide — Social Media AI Agent

## 📁 Project Structure

```
Social Media App/
├── content_intelligence.py      ← Phase 1: Scrape & analyze LinkedIn feed
├── engagement_boost.py          ← Phase 2: Analyze YOUR posts, generate variations
├── post2.py                     ← Phase 3: Generate posts + images, publish to LinkedIn
├── diagram_builder.py           ← Image rendering (Pillow, deterministic)
├── image_builder.py             ← Image generation (HF SDXL, AI-powered)
├── ARCHITECTURE.md              ← Full system design document
├── content_memory.db            ← SQLite storage
├── chroma_db/                   ← Vector database (embeddings)
├── generated_images/            ← Output diagrams & images
└── .env                         ← API keys (not committed)
```

---

## 🎯 Complete User Workflow (Start Here)

### **Day 1: Learn What Works**

#### Step 1a: Analyze the LinkedIn Feed (Trending Posts)
```bash
python content_intelligence.py --scan --count 30
```
This will:
- ✅ Open your LinkedIn feed in a browser
- ✅ Scroll and extract 30 AI/Tech posts
- ✅ Store them in SQLite + ChromaDB
- ✅ Show: Author, Engagement (likes + comments), Image usage

**Expect:** 2-3 minutes, ~50 posts displayed

---

#### Step 1b: View the Insights Report
```bash
python content_intelligence.py --insights
```
This will show:
- ✅ Top 6 trending topics
- ✅ Best performing tones (educational, inspirational, analytical, etc.)
- ✅ Best performing styles (narrative, bullet-list, data-driven, etc.)
- ✅ Image impact (posts with images vs without)
- ✅ Top 3 posts by engagement (likes + comments)

**Example Output:**
```
TOP TOPICS (ranked by avg likes)
  1. LLM Agents              5 posts | avg 2450 ❤
  2. RAG Systems             4 posts | avg 1890 ❤
  3. MLOps Architecture      3 posts | avg 1200 ❤

BEST PERFORMING TONES (avg likes)
  educational   avg 2100 ❤  ████████████████ (14 posts)
  inspirational avg 1800 ❤  ██████████████   (8 posts)

BEST PERFORMING STYLES (avg likes)
  narrative     avg 2300 ❤  █████████████████ (12 posts)
  bullet-list   avg 1950 ❤  ███████████████   (9 posts)
```

---

### **Day 1 (Continued): Analyze YOUR Posts**

#### Step 2: Analyze Your Top 10 Posts
```bash
python engagement_boost.py --analyze --source profile
```
This will:
- ✅ Open your LinkedIn profile (`https://www.linkedin.com/in/prithviraj999/recent-activity/all/`)
- ✅ Scroll through your recent posts (~30)
- ✅ Identify top 10 by engagement
- ✅ Extract winning patterns

**Example Output:**
```
ENGAGEMENT ANALYSIS — Top 10 Post Patterns
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 #  Engagement  Topic              Tone            Style
1   4523        LLM Agents         educational     narrative
2   3891        RAG Systems        analytical      bullet-list
3   3456        MLOps              inspirational   data-driven
4   3102        Cloud Architecture educational     narrative
...

WINNING PATTERNS (from top 10)
───────────────────────────────
Average Engagement:         3650 interactions
Average Post Length:        280 words
% Posts with Questions:     80%

Most Common Topics:
- LLM Agents        (5/10 posts)
- RAG Systems       (3/10 posts)
- MLOps             (2/10 posts)

Top Keywords:
- "agentic" (appears 12x)
- "orchestration" (appears 9x)
- "reasoning" (appears 7x)

Strong Opening Hooks:
1. "Agentic systems are not about replacing humans"
2. "Two years later, RAG is finally mature enough to..."
3. "The dirty secret about cloud architecture..."
```

---

### **Day 2: Generate Similar Posts**

#### Step 3: Generate Variations of Your Top Posts
```bash
python engagement_boost.py --generate --count 5 --source profile
```
This will:
- ✅ Load your top 10 posts (already analyzed)
- ✅ For each top post, generate **2 variations** (10 posts total)
- ✅ Use different opening hooks (5 variations):
  - Contrarian statement
  - Surprising statistic
  - Challenge assumptions
  - Provocative question
  - Bold claim + explanation
- ✅ Save to `generated_posts.json` for review

**Example Output:**
```
SIMILAR POST GENERATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Generating variations for Top Post #1
───────────────────────────────────
Original: "Agentic AI isn't about replacing humans..."
Engagement: 4523 | Topic: LLM Agents | Tone: educational

Generating 2 variation(s)...

  VARIATION 1:
  Most organizations deploying agentic systems are making the same critical mistakes. 
  They're treating AI agents as autonomous robots that can reason on their own. 
  But here's the truth: agents are tools that amplify human judgment, not replace it...

  VARIATION 2:
  Five years from now, every enterprise will run on agentic AI. 
  But 80% will fail their first deployment. Why? Because they missed the core principle...
```

---

#### Step 3b: Interactive Mode (Manual Approval)
```bash
python engagement_boost.py --interactive --source profile --count 5
```
Same as above, but after each generated post, it asks:
```
  Save this post? (y/n): _
```
Only accepted posts get saved to `generated_posts.json`

---

### **Day 2/3: Generate & Publish Posts**

#### Step 4a: Generate Post with Diagram (Default - FREE)
```bash
python post2.py --ai --topic "agentic_workflows"
```
This will:
- ✅ Load strategy from `content_intelligence` (best topics/tones/styles)
- ✅ Override with your topic: "agentic_workflows"
- ✅ Generate post text using Gemini LLM
- ✅ Extract key concepts from post
- ✅ Create professional diagram (Pillow-based):
  - ✅ Title + subtitle
  - ✅ 5 numbered nodes with descriptions
  - ✅ Arrows connecting nodes
  - ✅ Dark theme with glows
- ✅ Format post text (add hashtags)
- ✅ Open LinkedIn browser
- ✅ Publish post + image

**Result:**
- 📊 Diagram saved: `generated_images/diagram_1775070312.png` (57 KB)
- 📝 Post published to LinkedIn with image
- 🔗 LinkedIn URL returned

**Cost:** FREE ✅

---

#### Step 4b: Generate Post with AI Image (PAID)
```bash
python post2.py --ai --topic "rag_pipelines" --image-type ai
```
Same as above, but:
- ✅ Uses AI Image Generator (HuggingFace SDXL)
- ✅ 3-iteration refinement loop:
  1. Generate base image
  2. Refine prompt based on critique
  3. Regenerate improved image
  4. Upscale 2x final version
- ✅ Creates creative, topic-specific image

**Result:**
- 🎨 AI image saved: `generated_images/ai_image_1775070450.png` (200+ KB)
- 📝 Post published to LinkedIn
- 🔗 LinkedIn URL returned

**Cost:** ~$0.02-0.05 per image (requires HuggingFace credits)

---

#### Step 4c: Interactive Image Selection
```bash
python post2.py --ai --topic "mlops_infrastructure"
```
If `--image-type` not specified, it prompts:
```
Select image type:
[1] Diagram (Fast, Free, Deterministic)
[2] AI Image (Slow, Paid, Creative)
Enter choice (1 or 2): _
```

---

#### Step 4d: Use Generated Posts (from engagement_boost)
```bash
# First generate variations
python engagement_boost.py --generate --count 5 --source profile

# Then manually edit generated_posts.json to select post text

# Use it in post2.py
python post2.py --ai --image-type diagram
```

---

## 🎮 All Available Commands

### **content_intelligence.py** — Feed Analysis

```bash
# Scrape 30 trending AI/Tech posts from LinkedIn
python content_intelligence.py --scan --count 30

# Show trending insights report
python content_intelligence.py --insights

# Do both
python content_intelligence.py --scan --insights

# Generate a new post based on learned strategy
python content_intelligence.py --generate

# Override topic for generation
python content_intelligence.py --generate --topic "RAG pipelines"

# Wipe all stored posts (reset database)
python content_intelligence.py --clear
```

---

### **engagement_boost.py** — Your Post Analysis

```bash
# Analyze your top 10 posts from LinkedIn profile
python engagement_boost.py --analyze --source profile

# Analyze top 30 posts from database (faster, already scraped)
python engagement_boost.py --analyze --source database

# Analyze posts from CSV file
python engagement_boost.py --analyze --source csv:my_posts.csv

# Generate 5 similar posts
python engagement_boost.py --generate --count 5 --source profile

# Generate 10 similar posts, manually approve each
python engagement_boost.py --interactive --count 10 --source profile

# Generate from database (no browser needed)
python engagement_boost.py --generate --count 5 --source database
```

---

### **post2.py** — Post Generation & Publishing

```bash
# Generate post + diagram, choose topic (interactive prompt)
python post2.py --ai

# Generate post + diagram for specific topic
python post2.py --ai --topic "agentic_workflows" --image-type diagram

# Generate post + AI image
python post2.py --ai --topic "rag_systems" --image-type ai

# Interactive image type selection
python post2.py --ai --topic "mlops_architecture"

# Use custom post text
python post2.py --ai --post "Your custom post text here"

# Show all available options
python post2.py --help
```

---

## 📊 Data Sources

### Load Posts From:

| Source | Command | Details |
|--------|---------|---------|
| **LinkedIn Feed** | `--scan` | Scrape trending posts (trending_intelligence) |
| **Your Profile** | `--source profile` | Scrape your own 30 recent posts |
| **SQLite DB** | `--source database` | Previously scraped posts (fast) |
| **CSV File** | `--source csv:file.csv` | Local CSV with columns: text, likes, comments |
| **JSON File** | `--source json:file.json` | Local JSON array of post objects |

### CSV Format Example:
```csv
text,author,likes,comments
"AI Agents are the future of...",Prithvi,450,23
"RAG pipelines: A practical guide...",Prithvi,389,15
```

### JSON Format Example:
```json
[
  {
    "text": "AI Agents are the future...",
    "author": "Prithvi",
    "likes": 450,
    "comments": 23
  },
  ...
]
```

---

## 📈 Typical Results

### Feed Analysis (content_intelligence.py)
- **Time to scan:** 2-3 minutes
- **Posts extracted:** 5-30 AI/Tech posts
- **Data stored:** Topic, tone, style, engagement metrics
- **Output:** Trending report with best practices

### Post Analysis (engagement_boost.py)
- **Posts analyzed:** 30 of yours
- **Top performers identified:** Top 10 by engagement
- **Patterns extracted:** Topics, hooks, keywords, structure
- **Posts generated:** 5-10 variations (2 per top post)
- **Generation time:** 10-30 seconds total

### Post Publishing (post2.py)
- **Diagram generation:** <1 second, FREE
- **AI image generation:** 30-60 seconds, $0.02-0.05
- **Publishing:** 15-30 seconds
- **Total time:** 1-3 minutes
- **Result:** Post LIVE on LinkedIn with image

---

## 🛠️ Troubleshooting

### "LinkedIn login required"
```bash
# First time running, browser will open
# Log in manually as prompted
# Session saved automatically for future runs
```

### "Gemini API timeout"
```bash
# Automatic retry (5x with backoff)
# Falls back to Groq → OpenAI
# Check internet connection
```

### "HuggingFace credits depleted"
```bash
# Switch to diagram mode (no cost)
python post2.py --ai --topic "xyz" --image-type diagram

# Or upgrade your HF account
# https://huggingface.co/settings/billing
```

### "No posts found"
```bash
# Check if content_intelligence.py --scan was run first
# Or use --source profile to load from your own posts

# Or load from CSV:
python engagement_boost.py --analyze --source csv:my_posts.csv
```

---

## 🔐 Setup Required

### 1. Create `.env` file in project root:
```env
GEMINI_API_KEY=AIza...BIxU
GROQ_API_KEY=gsk_...
OPENAI_API_KEY=sk-...
HUGGINGFACE_API_KEY=hf_U...ExAB
```

### 2. Get API Keys:
- **Gemini:** https://ai.google.dev/ (Free tier)
- **Groq:** https://console.groq.com/ (Free tier)
- **OpenAI:** https://platform.openai.com/ (Paid, ~$0.01/1K tokens)
- **HuggingFace:** https://huggingface.co/settings/tokens (Paid for SDXL)

### 3. First LinkedIn Login:
```bash
python content_intelligence.py --scan --count 5
# Browser opens → Log in as prompted → Session saved
```

---

## 📊 Key Metrics

| Metric | Value | Notes |
|--------|-------|-------|
| Posts per feed scan | 5-30 | Configurable with `--count` |
| Analysis time | 1-10s | Depends on post count |
| Generation time | 5-60s | Diagram: <1s, AI: 30-60s |
| Cost per post | $0-0.05 | Diagram: free, AI: ~$0.05 |
| Storage used | <100MB | SQLite + ChromaDB |
| Success rate | >95% | Handles API failures gracefully |

---

## 🎓 Learning Path

**New User? Follow this order:**

1. ✅ Run `--help` on each script to see options
2. ✅ `python content_intelligence.py --scan --count 5`
3. ✅ `python content_intelligence.py --insights`
4. ✅ `python engagement_boost.py --analyze --source database`
5. ✅ `python engagement_boost.py --generate --count 3`
6. ✅ Review `generated_posts.json`
7. ✅ `python post2.py --ai --topic "your_topic"`
8. ✅ Review post on LinkedIn
9. ✅ Repeat! 🚀

---

## ⚡ Pro Tips

### Maximize Engagement:
1. Use topics from `--insights` report (they're proven winners)
2. Check `% Posts with Questions` — include one if high
3. Use opening hooks from top performers
4. Aim for post length from `--insights` report

### Save API Credits:
1. Use `--image-type diagram` by default (FREE)
2. Use AI images only for important posts
3. Batch posts on same topic (reuse insights)
4. Monitor `--insights` to validate strategy

### Automate Workflow:
```bash
#!/bin/bash
# Daily engagement analysis
python content_intelligence.py --scan --insights

# Weekly post generation
python engagement_boost.py --generate --count 5 --source profile

# Publish 3x weekly
for i in {1..3}; do
    python post2.py --ai --image-type diagram
    sleep 3600  # Wait 1 hour between posts
done
```

---

**Version:** 1.0 (MVP)  
**Last Updated:** Apr 2, 2026  
**Author:** AI Architecture System
