"""
Programmatic Diagram Builder
============================
Creates professional Agentic AI flow diagrams using Pillow.
No AI image generation — pure code-rendered diagrams with correct English text.
"""

import math
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    raise ImportError("Pillow is required: pip install Pillow")

try:
    from google import genai
    from dotenv import load_dotenv
    load_dotenv()
    _gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY")) if os.getenv("GEMINI_API_KEY") else None
except Exception:
    _gemini_client = None

PLANNER_MODEL = os.getenv("GEMINI_IMAGE_PLANNER_MODEL", "gemini-2.0-flash")

# ── Color Palette ──────────────────────────────────────────────────────────
COLORS = {
    "bg":           (13, 17, 29),
    "bg_grad":      (18, 28, 52),
    "card":         (22, 34, 65),
    "card_border":  (58, 110, 180),
    "highlight":    (56, 182, 255),
    "accent":       (0, 230, 180),
    "accent2":      (140, 100, 255),
    "accent3":      (255, 160, 50),
    "text_white":   (240, 248, 255),
    "text_light":   (180, 200, 225),
    "text_muted":   (120, 145, 170),
    "arrow":        (80, 170, 255),
    "glow":         (56, 182, 255, 40),
    "success":      (40, 210, 140),
    "warning":      (255, 180, 50),
}

NODE_COLORS = [
    ((30, 80, 160), (56, 182, 255)),    # blue
    ((25, 120, 90), (0, 230, 180)),     # teal
    ((90, 50, 160), (140, 100, 255)),   # purple
    ((160, 80, 20), (255, 160, 50)),    # orange
    ((130, 30, 50), (255, 80, 100)),    # red
    ((20, 100, 130), (60, 210, 220)),   # cyan
]


# ── Font Helper ────────────────────────────────────────────────────────────
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        "arialbd.ttf" if bold else "arial.ttf",
        "segoeuib.ttf" if bold else "segoeui.ttf",
        "calibrib.ttf" if bold else "calibri.ttf",
    ]
    for name in candidates:
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _text_size(draw: ImageDraw.Draw, text: str, font) -> Tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _wrap_text(text: str, font, max_width: int, draw: ImageDraw.Draw) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = words[0]
    for word in words[1:]:
        probe = f"{current} {word}"
        tw, _ = _text_size(draw, probe, font)
        if tw <= max_width:
            current = probe
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


# ── Smart Content Extraction ──────────────────────────────────────────────
def _extract_diagram_content(post_text: str) -> Dict[str, Any]:
    """Use Gemini to extract structured diagram content from post; fallback to regex."""
    if _gemini_client:
        try:
            prompt = f"""You are an expert at creating professional technical diagrams for LinkedIn posts.
Analyze this post and extract content for a flowchart/architecture diagram.

Return strict JSON with:
{{
  "title": "short title (max 6 words)",
  "subtitle": "one-line subtitle (max 12 words)",
  "nodes": [
    {{"label": "short name (2-4 words)", "description": "one sentence (max 12 words)"}},
    ... (4-6 nodes that form a logical flow)
  ],
  "flow_type": "linear|circular|hub_spoke",
  "footer": "one-line takeaway (max 15 words)"
}}

Post:
{post_text[:1000]}
"""
            response = _gemini_client.models.generate_content(model=PLANNER_MODEL, contents=prompt)
            text = response.text or ""
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                import json
                data = json.loads(match.group(0))
                if data.get("nodes") and len(data["nodes"]) >= 3:
                    return data
        except Exception:
            pass

    return _fallback_extract(post_text)


def _fallback_extract(post_text: str) -> Dict[str, Any]:
    """Regex-based extraction when LLM is unavailable."""
    cleaned = re.sub(r"[#*_`]+", "", post_text)
    sentences = [s.strip() for s in re.split(r"[.!?\n]\s*", cleaned) if len(s.strip()) > 8]

    title = " ".join(sentences[0].split()[:8]) if sentences else "Agentic AI Workflow"
    if len(title) > 50:
        title = " ".join(title.split()[:6])
    # Subtitle: use second sentence as context
    subtitle = ""
    if len(sentences) > 1:
        for s in sentences[1:3]:
            candidate = " ".join(s.split()[:10])
            if len(candidate) > 15:
                subtitle = candidate
                break
    subtitle = subtitle or "Intelligent orchestration for enterprise scale"
    footer = " ".join(sentences[-1].split()[:15]) if len(sentences) > 2 else subtitle

    # Try to extract meaningful nodes from post content — match keywords to specific sentences
    keywords = {
        "plan": ("Planning Agent", "Analyzes inputs and creates strategic action plans"),
        "agent": ("Agent System", "Autonomous AI components working toward shared goals"),
        "orchestr": ("Orchestrator", "Coordinates tasks and routes work across agents"),
        "tool": ("Tool Execution", "Runs specialized tools and processes task outputs"),
        "evaluat": ("Evaluation", "Scores quality and validates agent outputs"),
        "govern": ("Governance", "Enforces policies, compliance, and safety guardrails"),
        "data": ("Data Pipeline", "Transforms and routes data between system components"),
        "deploy": ("Deployment", "Packages and ships solutions to production environments"),
        "monitor": ("Monitoring", "Tracks performance metrics and detects anomalies"),
        "feedback": ("Feedback Loop", "Captures learnings and improves future iterations"),
        "human": ("Human Oversight", "Validates critical decisions with human judgment"),
        "automat": ("Automation Engine", "Executes repetitive tasks at scale without intervention"),
        "llm": ("LLM Engine", "Powers natural language understanding and generation"),
        "rag": ("RAG Pipeline", "Retrieves context and grounds responses in real data"),
        "workflow": ("Workflow Engine", "Defines and executes multi-step processing flows"),
        "decision": ("Decision Engine", "Makes informed choices from available options"),
        "integrat": ("Integration Layer", "Connects external systems and APIs seamlessly"),
        "api": ("API Layer", "Provides interfaces for service communication"),
        "memory": ("Memory Store", "Persists context and learnings across sessions"),
        "retriev": ("Retrieval System", "Searches and fetches relevant information on demand"),
        "execut": ("Execution Agent", "Carries out tasks and produces concrete outputs"),
        "score": ("Quality Scorer", "Rates output against defined quality benchmarks"),
        "parallel": ("Parallel Processing", "Distributes work across concurrent agent threads"),
    }

    lowered = post_text.lower()
    matched_nodes = []
    used_labels = set()
    used_sentences = set()

    # Skip first sentence (used as title) and last (used as footer)
    candidate_sentences = sentences[1:-1] if len(sentences) > 2 else sentences[1:]

    for kw, (label, default_desc) in keywords.items():
        if kw in lowered and label not in used_labels:
            desc_sentence = next(
                (s for s in candidate_sentences if kw in s.lower() and s not in used_sentences),
                None
            )
            if desc_sentence:
                used_sentences.add(desc_sentence)
                desc = " ".join(desc_sentence.split()[:10])
            else:
                desc = default_desc
            used_labels.add(label)
            matched_nodes.append((label, desc))
            if len(matched_nodes) >= 5:
                break

    if len(matched_nodes) < 4:
        matched_nodes = [
            ("Planning Agent", "Analyzes requirements and sets goals"),
            ("Orchestrator", "Coordinates tasks across agent teams"),
            ("Execution Agent", "Runs tools and processes data"),
            ("Evaluation Agent", "Scores output quality and accuracy"),
            ("Human Review", "Governance checkpoint for oversight"),
        ]

    nodes = [{"label": l, "description": d} for l, d in matched_nodes]

    return {
        "title": title,
        "subtitle": subtitle,
        "nodes": nodes,
        "flow_type": "linear",
        "footer": footer,
    }


# ── Drawing Primitives ────────────────────────────────────────────────────
def _draw_gradient_bg(img: Image.Image):
    """Draw a dark gradient background."""
    draw = ImageDraw.Draw(img)
    w, h = img.size
    for y in range(h):
        ratio = y / h
        r = int(COLORS["bg"][0] + (COLORS["bg_grad"][0] - COLORS["bg"][0]) * ratio)
        g = int(COLORS["bg"][1] + (COLORS["bg_grad"][1] - COLORS["bg"][1]) * ratio)
        b = int(COLORS["bg"][2] + (COLORS["bg_grad"][2] - COLORS["bg"][2]) * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b))


def _draw_grid_dots(draw: ImageDraw.Draw, w: int, h: int, spacing: int = 40):
    """Subtle dot grid for professional look."""
    for x in range(0, w, spacing):
        for y in range(0, h, spacing):
            draw.ellipse([(x - 1, y - 1), (x + 1, y + 1)], fill=(40, 55, 80, 60))


def _draw_rounded_rect(draw: ImageDraw.Draw, xy, radius: int, fill, outline=None, width: int = 1):
    """Draw a rounded rectangle (works on older Pillow too)."""
    try:
        draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)
    except AttributeError:
        # Fallback for older Pillow
        x0, y0 = xy[0]
        x1, y1 = xy[1]
        draw.rectangle([(x0 + radius, y0), (x1 - radius, y1)], fill=fill)
        draw.rectangle([(x0, y0 + radius), (x1, y1 - radius)], fill=fill)
        draw.pieslice([(x0, y0), (x0 + 2 * radius, y0 + 2 * radius)], 180, 270, fill=fill)
        draw.pieslice([(x1 - 2 * radius, y0), (x1, y0 + 2 * radius)], 270, 360, fill=fill)
        draw.pieslice([(x0, y1 - 2 * radius), (x0 + 2 * radius, y1)], 90, 180, fill=fill)
        draw.pieslice([(x1 - 2 * radius, y1 - 2 * radius), (x1, y1)], 0, 90, fill=fill)
        if outline:
            draw.rounded_rectangle(xy, radius=radius, outline=outline, width=width)


def _draw_arrow(draw: ImageDraw.Draw, start: Tuple[int, int], end: Tuple[int, int],
                color=None, width: int = 3):
    """Draw an arrow with arrowhead."""
    color = color or COLORS["arrow"]
    draw.line([start, end], fill=color, width=width)

    # Arrowhead
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length = math.sqrt(dx * dx + dy * dy) or 1
    ux, uy = dx / length, dy / length
    head_len = 14
    head_w = 8
    px, py = end[0] - ux * head_len, end[1] - uy * head_len
    lx, ly = px - uy * head_w, py + ux * head_w
    rx, ry = px + uy * head_w, py - ux * head_w
    draw.polygon([(end[0], end[1]), (int(lx), int(ly)), (int(rx), int(ry))], fill=color)


def _draw_glow_circle(draw: ImageDraw.Draw, cx: int, cy: int, r: int, color: Tuple):
    """Draw a soft glow behind a node."""
    for i in range(r, 0, -2):
        alpha = max(5, int(30 * (i / r)))
        glow_color = (*color[:3], alpha) if len(color) == 3 else (*color[:3], alpha)
        draw.ellipse([(cx - i, cy - i), (cx + i, cy + i)], fill=glow_color)


# ── Node Card Renderer ────────────────────────────────────────────────────
def _draw_node_card(draw: ImageDraw.Draw, x: int, y: int, w: int, h: int,
                    label: str, description: str, color_pair: Tuple,
                    index: int, font_label, font_desc):
    """Draw a single node card with number badge, label, and description."""
    bg_color, accent_color = color_pair

    # Card background
    _draw_rounded_rect(draw, [(x, y), (x + w, y + h)], radius=14,
                       fill=(*bg_color, 220), outline=(*accent_color, 180), width=2)

    # Number badge
    badge_r = 18
    badge_cx = x + 28
    badge_cy = y + 28
    draw.ellipse([(badge_cx - badge_r, badge_cy - badge_r),
                  (badge_cx + badge_r, badge_cy + badge_r)],
                 fill=accent_color)
    num_font = _font(18, bold=True)
    nw, _ = _text_size(draw, str(index), num_font)
    draw.text((badge_cx - nw // 2, badge_cy - 10), str(index),
              fill=(255, 255, 255), font=num_font)

    # Accent bar
    draw.rectangle([(x + 8, y + h - 6), (x + w - 8, y + h - 3)], fill=accent_color)

    # Label
    label_x = badge_cx + badge_r + 12
    draw.text((label_x, y + 16), label, fill=COLORS["text_white"], font=font_label)

    # Description (wrapped)
    desc_lines = _wrap_text(description, font_desc, w - 30, draw)
    dy = y + 48
    for line in desc_lines[:2]:
        draw.text((x + 16, dy), line, fill=COLORS["text_light"], font=font_desc)
        dy += 22


# ── Main Diagram Renderers ────────────────────────────────────────────────
def _render_linear_flow(img: Image.Image, content: Dict[str, Any]):
    """Render a top-to-bottom linear flow diagram."""
    draw = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    nodes = content["nodes"]
    n = len(nodes)

    font_title = _font(38, bold=True)
    font_subtitle = _font(20, bold=False)
    font_label = _font(22, bold=True)
    font_desc = _font(16, bold=False)
    font_footer = _font(18, bold=True)

    # Title area — wrap if too wide
    title_text = content["title"]
    tw, _ = _text_size(draw, title_text, font_title)
    title_lines = _wrap_text(title_text, font_title, w - 120, draw) if tw > w - 120 else [title_text]
    title_block_h = len(title_lines) * 46 + 46  # +46 for subtitle
    _draw_rounded_rect(draw, [(40, 30), (w - 40, 30 + title_block_h)], radius=16,
                       fill=(20, 40, 80, 200), outline=COLORS["highlight"], width=2)
    ty = 42
    for tline in title_lines:
        tlw, _ = _text_size(draw, tline, font_title)
        draw.text(((w - tlw) // 2, ty), tline, fill=COLORS["text_white"], font=font_title)
        ty += 46
    stw, _ = _text_size(draw, content["subtitle"], font_subtitle)
    draw.text(((w - stw) // 2, ty), content["subtitle"],
              fill=COLORS["text_muted"], font=font_subtitle)
    content_start_y = 30 + title_block_h + 16

    # Calculate node layout — compact, no excess whitespace
    card_w = min(440, w - 100)
    card_h = 90
    gap = 18
    total_h = n * card_h + (n - 1) * gap
    start_y = content_start_y
    center_x = w // 2

    # Alternate left/right for visual interest
    for i, node in enumerate(nodes):
        offset = -80 if i % 2 == 0 else 80
        nx = center_x - card_w // 2 + offset
        ny = start_y + i * (card_h + gap)
        color_pair = NODE_COLORS[i % len(NODE_COLORS)]

        # Glow
        _draw_glow_circle(draw, nx + card_w // 2, ny + card_h // 2, 60,
                          (*color_pair[1], 25))

        _draw_node_card(draw, nx, ny, card_w, card_h,
                        node["label"], node.get("description", ""),
                        color_pair, i + 1, font_label, font_desc)

        # Arrow to next node
        if i < n - 1:
            next_offset = 80 if i % 2 == 0 else -80
            next_x = center_x + next_offset
            arrow_start = (nx + card_w // 2, ny + card_h + 2)
            arrow_end = (center_x - card_w // 2 + next_offset + card_w // 2,
                         start_y + (i + 1) * (card_h + gap) - 2)
            _draw_arrow(draw, arrow_start, arrow_end, color=(*COLORS["arrow"], 200))

    # Footer — position just below last node
    footer_y = start_y + total_h + 30
    footer_y = max(footer_y, h - 80)  # At least near bottom
    _draw_rounded_rect(draw, [(60, footer_y), (w - 60, footer_y + 46)], radius=12,
                       fill=(20, 40, 80, 180), outline=COLORS["accent"], width=1)
    ftw, _ = _text_size(draw, content["footer"], font_footer)
    draw.text(((w - ftw) // 2, footer_y + 10), content["footer"],
              fill=COLORS["accent"], font=font_footer)


def _render_hub_spoke(img: Image.Image, content: Dict[str, Any]):
    """Render a hub-and-spoke diagram with center node."""
    draw = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    nodes = content["nodes"]

    font_title = _font(36, bold=True)
    font_subtitle = _font(18, bold=False)
    font_label = _font(20, bold=True)
    font_desc = _font(14, bold=False)
    font_footer = _font(18, bold=True)

    # Title
    tw, _ = _text_size(draw, content["title"], font_title)
    draw.text(((w - tw) // 2, 30), content["title"],
              fill=COLORS["text_white"], font=font_title)
    stw, _ = _text_size(draw, content["subtitle"], font_subtitle)
    draw.text(((w - stw) // 2, 76), content["subtitle"],
              fill=COLORS["text_muted"], font=font_subtitle)

    # Center hub
    cx, cy = w // 2, h // 2 + 10
    hub_r = 70
    _draw_glow_circle(draw, cx, cy, hub_r + 30, COLORS["highlight"])
    draw.ellipse([(cx - hub_r, cy - hub_r), (cx + hub_r, cy + hub_r)],
                 fill=COLORS["card"], outline=COLORS["highlight"], width=3)
    hub_label = nodes[0]["label"] if nodes else "Core"
    hlw, _ = _text_size(draw, hub_label, font_label)
    draw.text((cx - hlw // 2, cy - 12), hub_label,
              fill=COLORS["text_white"], font=font_label)

    # Spoke nodes
    spoke_nodes = nodes[1:] if len(nodes) > 1 else nodes
    spoke_n = len(spoke_nodes)
    radius = min(w, h) // 2 - 140
    card_w, card_h = 220, 80

    for i, node in enumerate(spoke_nodes):
        angle = -math.pi / 2 + (2 * math.pi * i / spoke_n)
        nx = int(cx + radius * math.cos(angle)) - card_w // 2
        ny = int(cy + radius * math.sin(angle)) - card_h // 2
        color_pair = NODE_COLORS[(i + 1) % len(NODE_COLORS)]

        # Arrow from hub to node
        edge_x = int(cx + (hub_r + 10) * math.cos(angle))
        edge_y = int(cy + (hub_r + 10) * math.sin(angle))
        card_cx = nx + card_w // 2
        card_cy = ny + card_h // 2
        _draw_arrow(draw, (edge_x, edge_y), (card_cx, card_cy),
                    color=(*color_pair[1], 160))

        _draw_node_card(draw, nx, ny, card_w, card_h,
                        node["label"], node.get("description", ""),
                        color_pair, i + 1, font_label, font_desc)

    # Footer
    _draw_rounded_rect(draw, [(60, h - 66), (w - 60, h - 22)], radius=12,
                       fill=(20, 40, 80, 180), outline=COLORS["accent"], width=1)
    ftw, _ = _text_size(draw, content["footer"], font_footer)
    draw.text(((w - ftw) // 2, h - 58), content["footer"],
              fill=COLORS["accent"], font=font_footer)


# ── Public API ─────────────────────────────────────────────────────────────
class DiagramBuilder:
    """Creates professional flow diagrams from post text. No AI image generation needed."""

    def __init__(self, output_dir: str = None, size: Tuple[int, int] = (1200, 1200)):
        self.output_dir = output_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "generated_images"
        )
        os.makedirs(self.output_dir, exist_ok=True)
        self.size = size

    def generate_image(self, post_text: str, strategy: Dict[str, Any] = None,
                       intel: Dict[str, Any] = None) -> Optional[str]:
        """Generate a professional diagram from the post text."""
        print("[DiagramBuilder] Extracting diagram content from post...")
        content = _extract_diagram_content(post_text)
        flow_type = content.get("flow_type", "linear")
        nodes = content.get("nodes", [])

        print(f"[DiagramBuilder] Title: {content.get('title')}")
        print(f"[DiagramBuilder] Nodes: {len(nodes)}")
        print(f"[DiagramBuilder] Flow type: {flow_type}")

        # Auto-size height based on content
        n = len(nodes)
        title_len = len(content.get("title", ""))
        title_lines_est = max(1, title_len // 40)  # rough estimate
        title_block_h = title_lines_est * 46 + 46 + 16
        if flow_type == "hub_spoke" and n >= 4:
            img_h = self.size[1]
        else:
            img_h = max(700, title_block_h + 30 + n * 108 + 120)
        img_w = self.size[0]

        # Create the image
        img = Image.new("RGBA", (img_w, img_h), COLORS["bg"])
        _draw_gradient_bg(img)

        # Convert to RGBA for alpha compositing
        overlay = Image.new("RGBA", (img_w, img_h), (0, 0, 0, 0))
        overlay_draw = ImageDraw.Draw(overlay, "RGBA")
        _draw_grid_dots(overlay_draw, img_w, img_h)
        img = Image.alpha_composite(img.convert("RGBA"), overlay)

        # Render the diagram
        if flow_type == "hub_spoke" and len(content.get("nodes", [])) >= 4:
            _render_hub_spoke(img, content)
        else:
            _render_linear_flow(img, content)

        # Branding watermark
        draw = ImageDraw.Draw(img)
        brand_font = _font(13, bold=False)
        draw.text((img_w - 220, img_h - 18),
                  "Built with AI Content Intelligence",
                  fill=COLORS["text_muted"], font=brand_font)

        # Save
        filename = f"diagram_{int(time.time())}.png"
        output_path = os.path.join(self.output_dir, filename)
        img.convert("RGB").save(output_path, format="PNG", optimize=True)
        file_size = os.path.getsize(output_path)
        print(f"[DiagramBuilder] Saved: {output_path} ({file_size:,} bytes)")
        return output_path


# ── Backward-compatible entry point ───────────────────────────────────────
def image_agent(post_text: str) -> Optional[str]:
    builder = DiagramBuilder()
    return builder.generate_image(post_text)
