from dotenv import load_dotenv
import os
import time

load_dotenv()

from google import genai

api_key = os.getenv("GEMINI_API_KEY")
print(f"API key loaded: {'Yes' if api_key else 'No'}")

client = genai.Client(api_key=api_key)


def safe_gemini_call(prompt, model="gemini-1.5-flash", max_retries=5):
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

print("Testing Gemini API (gemini-3-flash-preview)...")
try:
    response_text = safe_gemini_call(
        "Say hello in one sentence",
        model="gemini-3-flash-preview",
    )
    if response_text:
        print(f"Gemini response: {response_text}")
        print("SUCCESS - Gemini API is working!")
    else:
        print("Gemini did not return text after retries.")
except Exception as e:
    print(f"Error: {e}")
    raise SystemExit(1)

raise SystemExit(0)
