# app/llm.py
# Unchanged.
import google.generativeai as genai
from app.config import GEMINI_API_KEY, GEMINI_MODEL
import logging

logging.basicConfig(level=logging.INFO)

genai.configure(api_key=GEMINI_API_KEY)

def get_google_response_stream(prompt: str):
    model = genai.GenerativeModel(GEMINI_MODEL)
    response = model.generate_content(prompt, stream=True)
    for chunk in response:
        yield chunk.text

def get_image_description(image_bytes: bytes) -> str:
    model = genai.GenerativeModel(GEMINI_MODEL)
    response = model.generate_content([
        {"mime_type": "image/jpeg", "data": image_bytes},
        "Describe this image in detail."
    ])
    return response.text.strip()