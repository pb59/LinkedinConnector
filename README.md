# AI LinkedIn Auto-Poster

An AI-powered LinkedIn automation agent that generates post content and images using Google Gemini, Groq, OpenAI, Replicate SDXL, and Hugging Face image models, then publishes them to LinkedIn with Playwright.

## Features

- AI-generated post text with Gemini, Groq, and OpenAI fallback
- AI-generated images starting with Replicate SDXL, with Hugging Face fallback
- Automated LinkedIn posting with a persistent browser session
- Interactive mode, CLI mode, and scheduled posting
- Shared content intelligence memory for smarter post generation

## Prerequisites

- Python 3.9+
- Gemini API key
- Groq API key
- Optional OpenAI API key
- Replicate API token for primary image generation
- Hugging Face token for image generation
- Playwright with Chromium installed

## Installation

```bash
pip install playwright google-genai python-dotenv requests schedule openai groq
playwright install chromium
```

Create `.env` in the project root:

```env
GEMINI_API_KEY=your_google_gemini_api_key
GROQ_API_KEY=your_groq_api_key
GROQ_TEXT_MODEL=qwen/qwen3-32b
OPENAI_API_KEY=your_openai_api_key
REPLICATE_API_TOKEN=your_replicate_api_token
IMAGE_MODEL_PRIMARY=replicate:stability-ai/sdxl
REPLICATE_IMAGE_MODEL=stability-ai/sdxl
HF_TOKEN=your_hugging_face_token
```

## Usage

```bash
python post2.py
python post2.py --ai
python post2.py --topic "Future of RAG in enterprise AI"
python content_intelligence.py --generate --topic "Agentic AI"
```

## Environment Variables

- `GEMINI_API_KEY`: Gemini API key
- `GROQ_API_KEY`: Groq API key for Qwen fallback
- `GROQ_TEXT_MODEL`: Groq text model id
- `OPENAI_API_KEY`: OpenAI API key for text fallback
- `REPLICATE_API_TOKEN`: Replicate API token for primary image generation
- `IMAGE_MODEL_PRIMARY`: primary image target, default `replicate:stability-ai/sdxl`
- `REPLICATE_IMAGE_MODEL`: Replicate image model slug
- `HF_TOKEN`: Hugging Face token for image generation
