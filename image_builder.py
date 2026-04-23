"""
Agentic Image Builder Module
===========================
Implements a ReAct-style image creation pipeline for LinkedIn post visuals.

Flow:
Think -> Decide -> Act -> Observe -> Improve
"""

import os
import re
import json as pyjson
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    from google import genai
except ImportError:  # pragma: no cover
    genai = None

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    Image = None
    ImageDraw = None
    ImageFont = None

if load_dotenv:
    load_dotenv()


REPLICATE_IMAGE_MODEL = os.getenv("REPLICATE_IMAGE_MODEL", "replicate-community/sdxl")
HF_IMAGE_MODEL = os.getenv("HF_IMAGE_MODEL", "stabilityai/stable-diffusion-xl-base-1.0")
DEFAULT_IMAGE_MODEL = os.getenv("IMAGE_MODEL_PRIMARY", f"huggingface:{HF_IMAGE_MODEL}")
FALLBACK_IMAGE_MODELS = [
    f"huggingface:{HF_IMAGE_MODEL}",
    "huggingface:black-forest-labs/FLUX.1-schnell",
    f"replicate:{REPLICATE_IMAGE_MODEL}",
]
PLANNER_MODEL = os.getenv("GEMINI_IMAGE_PLANNER_MODEL", "gemini-2.0-flash")
REPLICATE_WAIT_SECONDS = max(1, min(60, int(os.getenv("REPLICATE_WAIT_SECONDS", "60"))))
REPLICATE_CANCEL_AFTER = os.getenv("REPLICATE_CANCEL_AFTER", "2m")
REPLICATE_SDXL_REFINE = os.getenv("REPLICATE_SDXL_REFINE", "no_refiner")

NEGATIVE_PROMPT = """
blurry, low quality, distorted, deformed, photographic, realistic photos,
people, faces, portraits, human, photography, camera,
mushy, blurry details, low contrast, flat, boring,
text, words, letters, numbers, writing, typography, labels, captions,
readable text, english text, any text, watermark, logo, signature,
text artifacts, bad typography, gibberish text, garbled letters,
stock photo, generic, amateur, oversaturated
""".strip()

VISUAL_STYLES = {
    "ai": ("technical infographic with data visualization", "deep blue and cyan accents", "clean structured layers"),
    "cloud": ("system architecture diagram", "blue and white with accent borders", "precise geometric clarity"),
    "leadership": ("business strategy infographic", "navy and amber accent highlights", "professional structured design"),
    "productivity": ("workflow diagram with process flows", "graphite and neon blue accents", "clear information hierarchy"),
    "security": ("security architecture system diagram", "deep blue and emerald highlights", "structured node connections"),
    "career": ("professional development roadmap", "warm neutrals and blue accents", "clear step-by-step flow"),
}

VISUAL_MODES = {
    "executive_editorial_ai_visual": {
        "label": "technical architecture infographic",
        "style": "professional information graphic with structured layers",
        "palette": "deep blue, cyan accents, white backgrounds, clean borders",
        "lighting": "professional diagram lighting with clear contrast and readability",
        "composition": "centered hierarchy with flowing connections and labeled nodes",
        "scene_focus": "a clear, structured technical diagram showing AI/system architecture",
        "accent_terms": [
            "high information density",
            "structured visual hierarchy",
            "professional infographic",
            "clean diagram style",
            "technical clarity",
        ],
    },
    "clean_agent_architecture_diagram": {
        "label": "agent system architecture with workflow visualization",
        "style": "technical system diagram with agent nodes and data flows",
        "palette": "navy blue, cyan flows, white space, accent borders",
        "lighting": "professional diagram contrast with clear layer separation",
        "composition": "central agent hub with radiating workflow connections to external systems",
        "scene_focus": "a professional multi-agent system diagram showing orchestration and flows between components",
        "accent_terms": [
            "agentic workflow diagram",
            "system orchestration visual",
            "clear data flow paths",
            "professional architecture diagram",
            "structured hierarchy",
        ],
    },
    "human_system_interface_enterprise_ai": {
        "label": "enterprise AI adoption roadmap infographic",
        "style": "business strategy infographic showing adoption journey",
        "palette": "graphite, blue, cyan accents, professional white backgrounds",
        "lighting": "professional information graphic lighting with hierarchy emphasis",
        "composition": "stepped progression or circular flow showing relationship between human teams and AI systems",
        "scene_focus": "a professional business infographic showing enterprise AI adoption strategy and human-system integration",
        "accent_terms": [
            "enterprise adoption roadmap",
            "business infographic",
            "strategic integration flow",
            "professional business visual",
            "adoption journey diagram",
        ],
    },
}

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY")) if genai and os.getenv("GEMINI_API_KEY") else None


def _extract_json_object(text: str) -> Dict[str, Any]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in model response")
    return pyjson.loads(match.group(0))


def _first_matching_style(text: str) -> Tuple[str, str, str]:
    lowered = text.lower()
    for keyword, visual in VISUAL_STYLES.items():
        if keyword in lowered:
            return visual
    return ("professional information graphic", "deep blue and cyan", "clean diagram clarity")


def _keyword_flags(post_text: str) -> Dict[str, bool]:
    lowered = post_text.lower()
    return {
        "needs_infographic": any(word in lowered for word in ["architecture", "system", "workflow", "pipeline", "agent", "flow", "process", "strategy", "roadmap", "adoption"]),
        "needs_data_viz": any(word in lowered for word in ["data", "analytics", "metrics", "performance", "ranking", "comparison", "trend"]),
        "needs_diagram": any(word in lowered for word in ["cloud", "infrastructure", "orchestration", "integration", "deployment", "topology"]),
    }


def _safe_slug(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", value).strip("_")
    return cleaned[:40] or "image"


def _mask_secret(secret: Optional[str]) -> str:
    if not secret:
        return "missing"
    if len(secret) <= 8:
        return f"{secret[:2]}***{secret[-1:]}"
    return f"{secret[:4]}...{secret[-4:]}"


def _split_provider_model(model_name: str) -> Tuple[str, str]:
    if ":" in model_name:
        provider, actual_name = model_name.split(":", 1)
        return provider, actual_name
    return "huggingface", model_name


def _provider_secret(provider: str) -> Optional[str]:
    if provider == "replicate":
        return os.getenv("REPLICATE_API_TOKEN")
    if provider == "huggingface":
        return os.getenv("HF_TOKEN")
    return None


def _is_model_available(model_name: str) -> bool:
    provider, _ = _split_provider_model(model_name)
    return bool(_provider_secret(provider))


def _extract_output_url(output: Any) -> Optional[str]:
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        for item in output:
            if isinstance(item, str):
                return item
    return None


class ApiUsageTracker:
    """Tracks API calls per provider and masked credential for a single run."""

    def __init__(self):
        self.reset_run()

    def reset_run(self) -> None:
        self.calls: Dict[Tuple[str, str], int] = {}

    def record(self, provider: str, secret_value: Optional[str]) -> None:
        key_label = _mask_secret(secret_value)
        bucket = (provider, key_label)
        self.calls[bucket] = self.calls.get(bucket, 0) + 1

    def print_summary(self) -> None:
        print("[ImageBuilder][API Usage] Run summary:")
        if not self.calls:
            print("[ImageBuilder][API Usage] No external API calls were made.")
            return
        total_calls = 0
        for (provider, key_label), count in sorted(self.calls.items()):
            total_calls += count
            print(f"[ImageBuilder][API Usage] {provider} via key {key_label}: {count} call(s)")
        print(f"[ImageBuilder][API Usage] Total external calls: {total_calls}")


def _select_visual_modes(post_text: str) -> List[str]:
    lowered = post_text.lower()
    ranked: List[str] = []

    if any(word in lowered for word in ["agent", "agentic", "orchestration", "workflow", "pipeline"]):
        ranked.append("clean_agent_architecture_diagram")
    if any(word in lowered for word in ["adoption", "enterprise", "team", "human", "integration", "transform"]):
        ranked.append("human_system_interface_enterprise_ai")
    if any(word in lowered for word in ["leader", "executive", "thought leadership", "strategy", "ai architect"]):
        ranked.append("executive_editorial_ai_visual")

    for mode_name in VISUAL_MODES:
        if mode_name not in ranked:
            ranked.append(mode_name)
    return ranked


class ImagePlannerAgent:
    """Analyzes post content and determines visual requirements."""

    def extract_visual_concept(
        self,
        post_text: str,
        usage_tracker: Optional[ApiUsageTracker] = None,
    ) -> Dict[str, Any]:
        if not client:
            return ImagePlannerAgent._fallback_visual_concept(post_text)

        prompt = f"""
You are an expert LinkedIn visual strategist.

Analyze this post and decide how to turn it into a premium, high-performing LinkedIn image.
Favor clear visual metaphors, strong contrast, clean composition, and business-professional aesthetics.

Return strict JSON with:
{{
  "core_idea": "",
  "visual_metaphor": "",
  "style": "",
  "scene": "",
  "goal": "",
  "audience": "",
  "must_avoid": ["", ""]
}}

Post:
{post_text}
"""
        try:
            if usage_tracker:
                usage_tracker.record("Gemini", os.getenv("GEMINI_API_KEY"))
            response = client.models.generate_content(model=PLANNER_MODEL, contents=prompt)
            return _extract_json_object(response.text or "")
        except Exception:
            return ImagePlannerAgent._fallback_visual_concept(post_text)

    @staticmethod
    def _fallback_visual_concept(post_text: str) -> Dict[str, Any]:
        style, palette, lighting = _first_matching_style(post_text)
        flags = _keyword_flags(post_text)
        scene_bits = ["professional information graphic"]
        if flags["needs_diagram"]:
            scene_bits.append("system architecture diagram with connected components")
        if flags["needs_infographic"]:
            scene_bits.append("structured infographic with information hierarchy")
        if flags["needs_data_viz"]:
            scene_bits.append("data visualization with labeled metrics and flow")

        return {
            "core_idea": post_text[:100].strip(),
            "visual_metaphor": "structured information turning insights into clarity",
            "style": f"professional diagram, {style}",
            "scene": ", ".join(scene_bits),
            "goal": "create a professional information graphic that communicates the post's key insights",
            "audience": "LinkedIn professionals and enterprise decision makers",
            "must_avoid": ["photorealistic people", "realistic photography", "artistic renders", "text inside image"],
            "palette_hint": palette,
            "candidate_visual_modes": _select_visual_modes(post_text),
        }

    def plan(
        self,
        post_text: str,
        usage_tracker: Optional[ApiUsageTracker] = None,
        intelligence_context: Optional[str] = None,
    ) -> Dict[str, Any]:
        combined_text = f"{intelligence_context}\n\n{post_text}" if intelligence_context else post_text
        visual = self.extract_visual_concept(combined_text, usage_tracker=usage_tracker)
        return {
            "theme": visual.get("core_idea", "AI thought leadership"),
            "style": visual.get("style", "modern editorial"),
            "elements": [visual.get("visual_metaphor", "clarity through structured flow")],
            "scene": visual.get("scene", "clean professional concept art"),
            "goal": visual.get("goal", "support the post with a premium visual"),
            "audience": visual.get("audience", "LinkedIn professionals"),
            "must_avoid": visual.get("must_avoid", []),
            "prompt_seed": post_text[:180],
            "source_post": post_text,
            "iteration_notes": [],
            "candidate_visual_modes": visual.get(
                "candidate_visual_modes", _select_visual_modes(post_text)
            ),
            "planner_metadata": visual,
        }


class PromptAgent:
    """Crafts a detailed prompt for the image generator."""

    def build_prompt(self, plan: Dict[str, Any], guidance: Dict[str, Any]) -> str:
        accents = guidance.get("accent_terms", [])
        accent_text = ", ".join(accents)
        avoid_text = ", ".join(plan.get("must_avoid", []))
        scene_focus = guidance.get("scene_focus", "")
        return (
            f"{plan.get('scene', '')}, "
            f"{plan.get('style', '')}, "
            f"scene focus: {scene_focus}, "
            f"visual metaphor: {', '.join(plan.get('elements', []))}, "
            f"composition: {guidance.get('composition', 'structured diagram')}, "
            f"palette: {guidance.get('color_palette', 'deep blue and cyan')}, "
            f"{accent_text}, "
            "technical architecture diagram showing system components with connecting lines, "
            "business infographic with colored boxes arrows and structured layout, "
            "colored rectangles nodes connected by arrows and lines, "
            "empty boxes with no text inside them, blank label areas, "
            "absolutely no words no letters no numbers no writing anywhere in the image, "
            "clean white background with high contrast colored elements, "
            "professional technical illustration style like blueprint architecture, "
            "detailed vector graphics with fine lines and crisp edges, "
            "structured grid layout with multiple information zones, "
            "rich details many layers and information density, "
            "no photorealistic images, no people, no faces, no realistic textures, "
            "no text no words no letters no numbers no writing no typography, "
            f"avoid: {avoid_text}"
        )


class VisualDesignerAgent:
    """Suggests composition, color palette, and layout."""

    def design(self, plan: Dict[str, Any], visual_mode_name: Optional[str] = None) -> Dict[str, Any]:
        theme_text = " ".join(
            [
                str(plan.get("theme", "")),
                str(plan.get("style", "")),
                str(plan.get("scene", "")),
                str(plan.get("source_post", "")),
            ]
        )
        style, palette, lighting = _first_matching_style(theme_text)
        flags = _keyword_flags(theme_text)
        mode_name = visual_mode_name or plan.get("candidate_visual_modes", ["clean_agent_architecture_diagram"])[0]
        mode_config = VISUAL_MODES.get(mode_name, VISUAL_MODES["clean_agent_architecture_diagram"])

        # Default to structured diagram compositions
        composition = "centered technical diagram with structured information hierarchy"
        if flags["needs_infographic"]:
            composition = "professional infographic with clear information zones and visual metaphors"
        elif flags["needs_diagram"]:
            composition = "technical architecture diagram with connected nodes and data flows"
        elif flags["needs_data_viz"]:
            composition = "data visualization with clear metrics and comparative elements"

        return {
            "color_palette": mode_config.get("palette", palette),
            "composition": mode_config.get("composition", composition),
            "lighting": mode_config.get("lighting", lighting),
            "scene_focus": mode_config.get("scene_focus", ""),
            "visual_mode_label": mode_config.get("label", mode_name),
            "visual_mode_name": mode_name,
            "accent_terms": [
                mode_config.get("style", style),
                "professional information design",
                "structured clarity",
                "LinkedIn-optimized visual",
            ] + list(mode_config.get("accent_terms", [])),
        }


class ModelSelectorAgent:
    """Chooses the best image generation model."""

    def select_model(self, plan: Dict[str, Any], observation: Optional[Dict[str, Any]] = None) -> str:
        if observation and observation.get("action") == "switch_model":
            current = observation.get("current_model", DEFAULT_IMAGE_MODEL)
            for candidate in FALLBACK_IMAGE_MODELS:
                if candidate != current and _is_model_available(candidate):
                    return candidate
        for candidate in FALLBACK_IMAGE_MODELS:
            if _is_model_available(candidate):
                return candidate
        return DEFAULT_IMAGE_MODEL


class ImageGeneratorAgent:
    """Generates an image using the selected model and prompt."""

    def __init__(self, images_dir: Optional[str] = None):
        self.images_dir = images_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "generated_images"
        )
        os.makedirs(self.images_dir, exist_ok=True)

    def _build_output_path(self, model_name: str, iteration: int) -> str:
        file_stem = _safe_slug(model_name.replace(":", "_"))
        return os.path.join(
            self.images_dir, f"{file_stem}_{int(time.time())}_try{iteration}.png"
        )

    def _download_image(self, image_url: str, image_path: str, timeout: int = 90) -> None:
        response = requests.get(image_url, timeout=timeout)
        response.raise_for_status()
        with open(image_path, "wb") as handle:
            handle.write(response.content)

    def _generate_via_huggingface(
        self,
        prompt: str,
        model_name: str,
        parameters: Dict[str, Any],
        iteration: int,
        usage_tracker: Optional[ApiUsageTracker] = None,
    ) -> Dict[str, Any]:
        hf_token = os.getenv("HF_TOKEN")
        if not hf_token:
            return {
                "ok": False,
                "image_path": None,
                "error": "HF_TOKEN not found",
                "model_name": model_name,
                "parameters": parameters,
                "iteration": iteration,
            }

        image_path = self._build_output_path(model_name, iteration)
        api_url = f"https://router.huggingface.co/hf-inference/models/{model_name}"
        headers = {"Authorization": f"Bearer {hf_token}"}
        payload = {"inputs": prompt, "parameters": parameters}

        print(f"[ImageGeneratorAgent] Generating image via {model_name} (try {iteration})...")
        print(f"[ImageGeneratorAgent] Parameters: guidance_scale={parameters.get('guidance_scale', 7.5)}, steps={parameters.get('num_inference_steps', 40)}")
        try:
            if usage_tracker:
                usage_tracker.record("HuggingFace", hf_token)
            response = requests.post(api_url, headers=headers, json=payload, timeout=90)
            if response.status_code == 200:
                with open(image_path, "wb") as handle:
                    handle.write(response.content)
                file_size = len(response.content)
                print(f"[ImageGeneratorAgent] Success! Image size: {file_size} bytes")
                return {
                    "ok": True,
                    "image_path": image_path,
                    "error": None,
                    "model_name": model_name,
                    "parameters": parameters,
                    "iteration": iteration,
                    "status_code": response.status_code,
                    "file_size": file_size,
                }
            # On rate-limit (429), fail fast to switch models/providers instead of retrying
            if response.status_code == 429:
                error_text = response.text[:300] if response.text else "rate limited"
                print(f"[ImageGeneratorAgent] Rate limited (429) — switching model.")
                return {
                    "ok": False,
                    "image_path": None,
                    "error": f"429: {error_text}",
                    "model_name": model_name,
                    "parameters": parameters,
                    "iteration": iteration,
                    "status_code": response.status_code,
                }
            return {
                "ok": False,
                "image_path": None,
                "error": f"{response.status_code}: {response.text[:300]}",
                "model_name": model_name,
                "parameters": parameters,
                "iteration": iteration,
                "status_code": response.status_code,
            }
        except Exception as exc:
            return {
                "ok": False,
                "image_path": None,
                "error": str(exc),
                "model_name": model_name,
                "parameters": parameters,
                "iteration": iteration,
            }

    def _poll_replicate_prediction(
        self,
        prediction_url: str,
        headers: Dict[str, str],
        timeout_seconds: int = 90,
    ) -> Dict[str, Any]:
        deadline = time.time() + timeout_seconds
        last_prediction: Dict[str, Any] = {}

        while time.time() < deadline:
            response = requests.get(prediction_url, headers=headers, timeout=30)
            response.raise_for_status()
            prediction = response.json()
            last_prediction = prediction
            if prediction.get("status") in {"succeeded", "failed", "canceled", "aborted"}:
                return prediction
            time.sleep(2)

        return last_prediction

    def _generate_via_replicate(
        self,
        prompt: str,
        model_name: str,
        parameters: Dict[str, Any],
        iteration: int,
        usage_tracker: Optional[ApiUsageTracker] = None,
    ) -> Dict[str, Any]:
        replicate_token = os.getenv("REPLICATE_API_TOKEN")
        if not replicate_token:
            return {
                "ok": False,
                "image_path": None,
                "error": "REPLICATE_API_TOKEN not found",
                "model_name": model_name,
                "parameters": parameters,
                "iteration": iteration,
            }

        image_path = self._build_output_path(model_name, iteration)
        api_url = f"https://api.replicate.com/v1/models/{model_name}/predictions"
        headers = {
            "Authorization": f"Bearer {replicate_token}",
            "Content-Type": "application/json",
            "Prefer": f"wait={REPLICATE_WAIT_SECONDS}",
            "Cancel-After": REPLICATE_CANCEL_AFTER,
        }
        payload = {
            "input": {
                "prompt": prompt,
                "negative_prompt": parameters.get("negative_prompt", NEGATIVE_PROMPT),
                "width": parameters.get("width", 1024),
                "height": parameters.get("height", 1024),
                "num_outputs": 1,
                "num_inference_steps": parameters.get("num_inference_steps", 40),
                "guidance_scale": parameters.get("guidance_scale", 7.5),
                "refine": REPLICATE_SDXL_REFINE,
            }
        }

        print(f"[ImageGeneratorAgent] Generating image via {model_name} (try {iteration})...")
        try:
            if usage_tracker:
                usage_tracker.record("Replicate", replicate_token)
            response = requests.post(api_url, headers=headers, json=payload, timeout=REPLICATE_WAIT_SECONDS + 30)
            if response.status_code >= 400:
                # On rate-limit (429), fail fast to switch providers instead of retrying
                if response.status_code == 429:
                    error_text = response.json().get("detail", response.text[:300]) if response.text else "rate limited"
                    print(f"[ImageGeneratorAgent] Rate limited (429) — switching provider.")
                    return {
                        "ok": False,
                        "image_path": None,
                        "error": f"429: {error_text}",
                        "model_name": model_name,
                        "parameters": parameters,
                        "iteration": iteration,
                        "status_code": response.status_code,
                    }
                return {
                    "ok": False,
                    "image_path": None,
                    "error": f"{response.status_code}: {response.text[:300]}",
                    "model_name": model_name,
                    "parameters": parameters,
                    "iteration": iteration,
                    "status_code": response.status_code,
                }

            prediction = response.json()
            if prediction.get("status") not in {"succeeded", "failed", "canceled", "aborted"} and prediction.get("urls", {}).get("get"):
                prediction = self._poll_replicate_prediction(
                    prediction["urls"]["get"],
                    headers={
                        "Authorization": f"Bearer {replicate_token}",
                        "Content-Type": "application/json",
                    },
                    timeout_seconds=max(REPLICATE_WAIT_SECONDS, 60),
                )

            output_url = _extract_output_url(prediction.get("output"))
            if prediction.get("status") == "succeeded" and output_url:
                self._download_image(output_url, image_path, timeout=90)
                return {
                    "ok": True,
                    "image_path": image_path,
                    "error": None,
                    "model_name": model_name,
                    "parameters": parameters,
                    "iteration": iteration,
                    "status": prediction.get("status"),
                }

            error_text = prediction.get("error") or prediction.get("status") or "no image output returned"
            return {
                "ok": False,
                "image_path": None,
                "error": str(error_text),
                "model_name": model_name,
                "parameters": parameters,
                "iteration": iteration,
                "status": prediction.get("status"),
            }
        except Exception as exc:
            return {
                "ok": False,
                "image_path": None,
                "error": str(exc),
                "model_name": model_name,
                "parameters": parameters,
                "iteration": iteration,
            }

    def generate(
        self,
        prompt: str,
        model_name: str,
        parameters: Dict[str, Any],
        iteration: int,
        usage_tracker: Optional[ApiUsageTracker] = None,
    ) -> Dict[str, Any]:
        provider, actual_model_name = _split_provider_model(model_name)
        if provider == "replicate":
            return self._generate_via_replicate(
                prompt,
                actual_model_name,
                parameters,
                iteration,
                usage_tracker=usage_tracker,
            )
        return self._generate_via_huggingface(
            prompt,
            actual_model_name,
            parameters,
            iteration,
            usage_tracker=usage_tracker,
        )


class RefinerAgent:
    """Observes output quality and recommends the next improvement step."""

    def observe(
        self,
        generation_result: Dict[str, Any],
        prompt: str,
        plan: Dict[str, Any],
    ) -> Dict[str, Any]:
        notes: List[str] = []
        score = 0
        action = "accept"

        if not generation_result.get("ok"):
            notes.append(f"generation failed: {generation_result.get('error', 'unknown error')}")
            error_text = str(generation_result.get("error", "")).lower()
            if any(
                token in error_text
                for token in [
                    "401",
                    "402",
                    "403",
                    "429",
                    "quota",
                    "credit",
                    "billing",
                    "invalid username or password",
                    "not found",
                    "timeout",
                    "loading",
                    "unavailable",
                ]
            ):
                action = "switch_model"
            else:
                action = "strengthen_prompt"
            return {
                "score": 0,
                "accepted": False,
                "notes": notes,
                "action": action,
                "current_model": generation_result.get("model_name"),
            }

        image_path = generation_result.get("image_path")
        file_size = generation_result.get("file_size") or (os.path.getsize(image_path) if image_path and os.path.exists(image_path) else 0)
        
        # Base scoring on file size — larger = more detail
        # Diagrams have different size expectations than editorial photos
        is_diagram_prompt = "diagram" in prompt.lower() or "infographic" in prompt.lower() or "architecture" in prompt.lower()
        if is_diagram_prompt:
            # Diagram-specific thresholds (diagrams are inherently smaller files)
            if file_size > 300000:
                score += 50
                notes.append(f"excellent file size: {file_size} bytes (very large diagram)")
            elif file_size > 200000:
                score += 40
                notes.append(f"good file size: {file_size} bytes (substantial diagram)")
            elif file_size > 150000:
                score += 30
                notes.append(f"adequate file size: {file_size} bytes (reasonable detail for diagram)")
            elif file_size > 100000:
                score += 20
                notes.append(f"moderate file size: {file_size} bytes (acceptable for diagram)")
            else:
                score += 10
                notes.append(f"small file size: {file_size} bytes (minimal diagram)")
        else:
            # Editorial/photorealistic thresholds (these should be large files)
            if file_size > 500000:
                score += 50
                notes.append(f"excellent file size: {file_size} bytes (large, detailed output)")
            elif file_size > 350000:
                score += 40
                notes.append(f"good file size: {file_size} bytes (substantial output)")
            elif file_size > 200000:
                score += 25
                notes.append(f"moderate file size: {file_size} bytes (acceptable)")
            else:
                notes.append(f"small file size: {file_size} bytes (may be weak/compressed)")
                action = "increase_detail"

        if "high contrast" in prompt.lower():
            score += 15
        else:
            notes.append("prompt missing 'high contrast' language")
            action = "increase_contrast"

        if "clean negative space" in prompt.lower():
            score += 10

        if len(plan.get("scene", "")) > 40:
            score += 15
        else:
            notes.append("scene description is underspecified")
            action = "strengthen_prompt"

        if len(plan.get("elements", [])) > 0:
            score += 10

        if "text inside image" in ", ".join(plan.get("must_avoid", [])).lower():
            score += 10

        accepted = score >= 75
        if accepted:
            notes.append("quality threshold met for LinkedIn post use")
        else:
            notes.append(f"quality threshold not met ({score}/100); refinement needed")

        return {
            "score": score,
            "accepted": accepted,
            "notes": notes,
            "action": action,
            "current_model": generation_result.get("model_name"),
        }

    def refine(
        self,
        plan: Dict[str, Any],
        guidance: Dict[str, Any],
        observation: Dict[str, Any],
        parameters: Dict[str, Any],
    ) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        next_plan = dict(plan)
        next_guidance = dict(guidance)
        next_parameters = dict(parameters)

        action = observation.get("action")
        note = "; ".join(observation.get("notes", []))
        next_plan["iteration_notes"] = list(plan.get("iteration_notes", [])) + [note]

        print(f"[ImageBuilder][Refine] Action: {action} — adjusting for next iteration")

        if action == "increase_contrast":
            next_guidance["lighting"] = "dramatic high contrast rim lighting with bold separation"
            next_plan["scene"] = f"{plan.get('scene', '')}, strong foreground-background contrast, crisp edges"
            next_guidance["accent_terms"] = list(next_guidance.get("accent_terms", [])) + [
                "strong contrast",
                "bold subject separation",
                "ultra crisp",
            ]
            next_parameters["guidance_scale"] = min(next_parameters.get("guidance_scale", 7.5) + 2.0, 15.0)
            print(f"[ImageBuilder][Refine] Increased guidance_scale to {next_parameters['guidance_scale']}")
        elif action == "increase_detail":
            next_parameters["num_inference_steps"] = min(next_parameters.get("num_inference_steps", 40) + 15, 100)
            # For diagram-focused modes, use lower guidance (7-8) to avoid compression
            # For editorial modes, use higher guidance (9-11)
            mode_label = str(next_guidance.get("visual_mode_label", "")).lower()
            is_diagram_mode = any(keyword in mode_label for keyword in ["architecture", "roadmap", "diagram", "infographic", "workflow", "visualization"])
            if is_diagram_mode:
                next_parameters["guidance_scale"] = min(next_parameters.get("guidance_scale", 7.5) + 0.5, 8.5)
            else:
                next_parameters["guidance_scale"] = min(next_parameters.get("guidance_scale", 7.5) + 1.5, 15.0)
            next_plan["scene"] = f"{plan.get('scene', '')}, intricate details, fine textures, complex layers"
            next_guidance["accent_terms"] = list(next_guidance.get("accent_terms", [])) + [
                "fine detail",
                "polished surfaces",
                "highly detailed",
                "complex composition",
            ]
            print(f"[ImageBuilder][Refine] Increased steps to {next_parameters['num_inference_steps']}, guidance to {next_parameters['guidance_scale']}")
        elif action == "strengthen_prompt":
            next_plan["scene"] = (
                f"{plan.get('scene', '')}, dramatic focal point, premium editorial depth, "
                "clear layers, visual hierarchy, professional composition"
            ).strip(", ")
            next_parameters["guidance_scale"] = min(next_parameters.get("guidance_scale", 7.5) + 1.0, 15.0)
            next_guidance["accent_terms"] = list(next_guidance.get("accent_terms", [])) + [
                "sharper focal subject",
                "clear composition hierarchy",
                "magazine-quality",
            ]
            print(f"[ImageBuilder][Refine] Strengthened prompt and increased guidance to {next_parameters['guidance_scale']}")
        elif action == "switch_model":
            print(f"[ImageBuilder][Refine] Marking for model switch in next iteration")
            next_parameters["guidance_scale"] = min(next_parameters.get("guidance_scale", 7.5) + 0.5, 15.0)

        return next_plan, next_guidance, next_parameters


class UpscalerAgent:
    """Upscales the image to higher resolution when Pillow is available."""

    def upscale(self, image_path: str) -> str:
        if not Image or not image_path or not os.path.exists(image_path):
            print("[UpscalerAgent] Pillow unavailable or image missing; returning original image.")
            return image_path

        upscaled_path = os.path.splitext(image_path)[0] + "_upscaled.png"
        try:
            with Image.open(image_path) as img:
                upscaled = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
                upscaled.save(upscaled_path, format="PNG", optimize=True)
            print(f"[UpscalerAgent] Upscaled image saved to {upscaled_path}")
            return upscaled_path
        except Exception as exc:
            print(f"[UpscalerAgent] Upscaling failed: {exc}")
            return image_path


class TextOverlayAgent:
    """Applies readable English labels to generated diagrams."""

    def _font(self, size: int, bold: bool = False):
        # Prefer common Windows fonts; fallback keeps the pipeline resilient.
        font_candidates = [
            "arialbd.ttf" if bold else "arial.ttf",
            "segoeuib.ttf" if bold else "segoeui.ttf",
            "calibrib.ttf" if bold else "calibri.ttf",
        ]
        if ImageFont:
            for candidate in font_candidates:
                try:
                    return ImageFont.truetype(candidate, size)
                except Exception:
                    continue
            try:
                return ImageFont.load_default()
            except Exception:
                return None
        return None

    def _clean_text(self, text: str) -> str:
        cleaned = re.sub(r"[#*_`]+", "", text or "")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _extract_copy(self, post_text: str) -> Tuple[str, List[str]]:
        cleaned = self._clean_text(post_text)
        sentences = [s.strip() for s in re.split(r"[.!?\n]\s*", cleaned) if s.strip()]

        title = "AI Workflow Blueprint"
        if sentences:
            first = sentences[0]
            title = " ".join(first.split()[:8]).strip() or title
            title = title[:80]

        bullets: List[str] = []
        for sentence in sentences[1:8]:
            sentence = sentence[:120].strip()
            if len(sentence) >= 8:
                bullets.append(sentence)
            if len(bullets) == 4:
                break

        if len(bullets) < 3:
            defaults = [
                "Define agent roles and decision boundaries.",
                "Connect data flow with governance checkpoints.",
                "Measure outcomes with clear business KPIs.",
            ]
            for d in defaults:
                if d not in bullets and len(bullets) < 4:
                    bullets.append(d)
        return title, bullets

    def _extract_copy_smart(self, post_text: str) -> Tuple[str, List[str]]:
        """Use Gemini to extract a clean title + bullets; falls back to regex."""
        if client:
            try:
                prompt = f"""Extract a short title (max 8 words) and 3-4 concise bullet points (each max 15 words) that summarise the key ideas of this LinkedIn post.

Return strict JSON:
{{"title": "...", "bullets": ["...", "...", "..."]}}

Post:
{post_text[:800]}
"""
                response = client.models.generate_content(model=PLANNER_MODEL, contents=prompt)
                data = _extract_json_object(response.text or "")
                title = str(data.get("title", ""))[:80]
                bullets = [str(b)[:120] for b in data.get("bullets", []) if b][:4]
                if title and len(bullets) >= 2:
                    return title, bullets
            except Exception:
                pass
        return self._extract_copy(post_text)

    def _wrap(self, text: str, width: int) -> List[str]:
        words = text.split()
        if not words:
            return [""]
        lines: List[str] = []
        current = words[0]
        for word in words[1:]:
            probe = f"{current} {word}"
            if len(probe) <= width:
                current = probe
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def apply(self, image_path: str, post_text: str) -> str:
        if not Image or not ImageDraw or not image_path or not os.path.exists(image_path):
            return image_path

        title, bullets = self._extract_copy_smart(post_text)
        output_path = os.path.splitext(image_path)[0] + "_labeled.png"

        try:
            with Image.open(image_path).convert("RGBA") as img:
                draw = ImageDraw.Draw(img, "RGBA")
                w, h = img.size

                title_font = self._font(max(26, w // 42), bold=True)
                bullet_font = self._font(max(18, w // 58), bold=False)

                # Title band
                band_h = max(88, h // 10)
                draw.rounded_rectangle(
                    [(24, 20), (w - 24, 20 + band_h)],
                    radius=16,
                    fill=(8, 22, 45, 212),
                    outline=(140, 210, 255, 230),
                    width=2,
                )
                draw.text((44, 40), title, fill=(242, 250, 255, 255), font=title_font)

                # Summary box — calculate height dynamically instead of using fixed 1/3
                wrap_width = 64 if w >= 1400 else 50
                line_h = max(28, h // 46)
                gap_h = max(10, h // 110)
                heading_h = max(42, h // 24)
                total_content_lines = 1  # "Key Insights" heading
                for bullet in bullets:
                    total_content_lines += len(self._wrap(bullet, wrap_width))
                box_content_h = heading_h + total_content_lines * line_h + len(bullets) * gap_h + 56
                box_top = h - box_content_h
                box_top = max(box_top, h // 2)  # never cover more than half

                draw.rounded_rectangle(
                    [(24, box_top), (w - 24, h - 24)],
                    radius=18,
                    fill=(255, 255, 255, 228),
                    outline=(40, 96, 150, 220),
                    width=2,
                )

                y = box_top + 28
                draw.text((42, y), "Key Insights", fill=(16, 55, 98, 255), font=title_font)
                y += heading_h

                for bullet in bullets:
                    wrapped = self._wrap(bullet, wrap_width)
                    for idx, line in enumerate(wrapped):
                        prefix = "\u2022 " if idx == 0 else "  "
                        draw.text((46, y), f"{prefix}{line}", fill=(10, 45, 84, 255), font=bullet_font)
                        y += line_h
                    y += gap_h
                    if y > h - 52:
                        break

                img.convert("RGB").save(output_path, format="PNG", optimize=True)
            print(f"[TextOverlayAgent] English text overlay applied: {output_path}")
            return output_path
        except Exception as exc:
            print(f"[TextOverlayAgent] Overlay failed: {exc}")
            return image_path


def image_agent(post_text: str) -> Optional[str]:
    builder = ImageBuilder()
    return builder.generate_image(post_text)


class ImageBuilder:
    """Agentic image creation orchestrator with a ReAct improvement loop."""

    def __init__(self, max_iterations: int = 3):
        self.max_iterations = max_iterations
        self.api_usage = ApiUsageTracker()
        self.planner = ImagePlannerAgent()
        self.prompt_agent = PromptAgent()
        self.visual_designer = VisualDesignerAgent()
        self.model_selector = ModelSelectorAgent()
        self.generator = ImageGeneratorAgent()
        self.refiner = RefinerAgent()
        self.upscaler = UpscalerAgent()
        self.text_overlay = TextOverlayAgent()

    def _initial_parameters(self) -> Dict[str, Any]:
        return {
            "guidance_scale": 7.5,
            "num_inference_steps": 40,
            "width": 1024,
            "height": 1024,
            "negative_prompt": NEGATIVE_PROMPT,
        }

    def generate_image(self, post_text: str, strategy: Dict[str, Any] = None, intel: Dict[str, Any] = None) -> Optional[str]:
        """Generate image aligned with content intelligence strategy if provided."""
        self.api_usage.reset_run()
        
        # Build context-aware prompt if intelligence is provided
        if strategy and intel:
            intelligence_context = self._build_intelligence_context(strategy, intel, post_text)
            print(f"[ImageBuilder] Using intelligence-guided generation")
            print(f"[ImageBuilder] Strategy: topic={strategy.get('top_topic')}, tone={strategy.get('top_tone')}, style={strategy.get('top_style')}")
        else:
            intelligence_context = None
            print(f"[ImageBuilder] Using standard generation (no intelligence context)")
        
        plan = self.planner.plan(post_text, usage_tracker=self.api_usage, intelligence_context=intelligence_context)
        parameters = self._initial_parameters()
        best_result: Optional[Dict[str, Any]] = None
        best_observation: Optional[Dict[str, Any]] = None
        last_observation: Optional[Dict[str, Any]] = None
        visual_modes = plan.get("candidate_visual_modes", ["executive_editorial_ai_visual"])

        for iteration in range(1, self.max_iterations + 1):
            mode_name = visual_modes[min(iteration - 1, len(visual_modes) - 1)]
            guidance = self.visual_designer.design(plan, mode_name)
            model_name = self.model_selector.select_model(plan, last_observation)
            prompt = self.prompt_agent.build_prompt(plan, guidance)

            print(f"[ImageBuilder][Think] Iteration {iteration}: planning LinkedIn visual strategy.")
            print(
                f"[ImageBuilder][Decide] Mode={guidance['visual_mode_label']}, "
                f"Model={model_name}, guidance_scale={parameters['guidance_scale']}, "
                f"steps={parameters['num_inference_steps']}"
            )

            result = self.generator.generate(
                prompt,
                model_name,
                parameters,
                iteration,
                usage_tracker=self.api_usage,
            )
            observation = self.refiner.observe(result, prompt, plan)

            print(f"[ImageBuilder][Observe] score={observation['score']} accepted={observation['accepted']}")
            for note in observation.get("notes", []):
                print(f"[ImageBuilder][Observe] {note}")

            if best_observation is None or observation["score"] > best_observation["score"]:
                best_result = result
                best_observation = observation

            if result.get("ok") and observation.get("accepted"):
                final_path = self.upscaler.upscale(result["image_path"])
                final_path = self.text_overlay.apply(final_path, post_text)
                print("[ImageBuilder][Improve] Accepted best image.")
                self.api_usage.print_summary()
                return final_path

            if iteration < self.max_iterations:
                plan, guidance, parameters = self.refiner.refine(plan, guidance, observation, parameters)
                print("[ImageBuilder][Improve] Refining prompt/settings for next attempt.")
            last_observation = observation

        if best_result and best_result.get("ok") and best_result.get("image_path"):
            print("[ImageBuilder] Returning best available image after retry budget exhausted.")
            final_path = self.upscaler.upscale(best_result["image_path"])
            final_path = self.text_overlay.apply(final_path, post_text)
            self.api_usage.print_summary()
            return final_path

        print("[ImageBuilder] Failed to produce an image.")
        self.api_usage.print_summary()
        return None
    
    def _build_intelligence_context(self, strategy: Dict[str, Any], intel: Dict[str, Any], post_text: str) -> str:
        """Build prompt context from content intelligence strategy."""
        trending = intel.get("trending", [])
        similar = intel.get("similar", [])
        topic_stats = intel.get("topic_stats", [])
        
        context = f"""
This image is for a LinkedIn post guided by content intelligence analysis.

WINNING STRATEGY:
- Topic: {strategy.get('top_topic', 'AI trends')}
- Tone: {strategy.get('top_tone', 'educational')}
- Style: {strategy.get('top_style', 'narrative')}
- Image Impact: {'Critical (high-engagement posts use images)' if strategy.get('image_required') else 'Optional'}

POST CONTENT:
{post_text[:500]}

TRENDING PATTERNS (from {len(trending)} top posts):
"""
        
        if trending:
            for i, t in enumerate(trending[:3], 1):
                context += f"  {i}. Topic: {t.get('topic')} | Tone: {t.get('tone')} | Style: {t.get('style')} | Engagement: {t.get('likes', 0)} likes + {t.get('comments', 0)} comments\n"
        
        context += f"\nSEMANTIC PATTERNS ({len(similar)} similar high-performing posts):\n"
        if similar:
            for i, s in enumerate(similar[:3], 1):
                context += f"  {i}. Tone: {s.get('tone')} | Style: {s.get('style')} | Engagement: {s.get('likes', 0)} likes\n"
        
        context += "\nContext: Create a premium, professional visual that amplifies this intelligent post strategy."
        
        return context
