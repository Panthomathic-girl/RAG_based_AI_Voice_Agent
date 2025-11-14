# modules/llm_en.py
# Changes: Added lang detection for Hindi/Hinglish, translate and respond in English.
import google.generativeai as genai
from groq import Groq
import logging
import re

from app.config import GEMINI_API_KEY, GROQ_API_KEY, GEMINI_MODEL, GROQ_MODEL

logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler()])

gemini_model = None
if GEMINI_API_KEY and not GEMINI_API_KEY.startswith("your-"):
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        gemini_model = genai.GenerativeModel(GEMINI_MODEL)
    except Exception as e:
        logging.error(f"Gemini EN init failed: {e}")

groq_client = None
if GROQ_API_KEY and not GROQ_API_KEY.startswith("your-"):
    try:
        groq_client = Groq(api_key=GROQ_API_KEY)
    except Exception as e:
        logging.error(f"Groq EN init failed: {e}")

def _detect_lang(text: str) -> str:
    hindi_chars = len(re.findall(r'[\u0900-\u097F]', text))
    return 'hi' if hindi_chars > len(text) * 0.2 else 'en'  # Detect Hindi/Hinglish

def gemini_response_en(user_text: str) -> str:
    if not gemini_model:
        return "Gemini unavailable – set GEMINI_API_KEY in .env"
    lang = _detect_lang(user_text)
    try:
        prompt = f"You are a helpful voice assistant. If query is in Hindi or Hinglish, translate it to English and respond in plain English only. No markdown, no symbols. Be concise.\nUser: {user_text}\nAssistant:"
        response = gemini_model.generate_content(prompt)
        reply = response.text.strip()
        logging.info(f"Gemini EN: {reply[:50]}...")
        return reply
    except Exception as e:
        logging.error(f"Gemini EN error: {e}")
        return "Gemini error – trying Groq fallback."

def groq_response_en(user_text: str) -> str:
    if not groq_client:
        return "Groq unavailable – set GROQ_API_KEY in .env"
    lang = _detect_lang(user_text)
    try:
        prompt = f"You are a helpful voice assistant. If query is in Hindi or Hinglish, translate it to English and respond in plain English only. No markdown, no symbols. Be concise.\nUser: {user_text}\nAssistant:"
        response = groq_client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=GROQ_MODEL,
            temperature=0.5,
            max_tokens=150
        )
        reply = response.choices[0].message.content.strip()
        logging.info(f"Groq EN: {reply[:50]}...")
        return reply
    except Exception as e:
        logging.error(f"Groq EN error: {e}")
        return "Groq error – check connection."

def get_llm_response_en(user_text: str, mode: str = "gemini") -> str:
    if not user_text.strip():
        return "I didn't hear anything. Please speak again."
    if "bye" in user_text.lower() or "exit" in user_text.lower():
        return "Goodbye! Have a great day."
    
    reply = None
    if mode == "gemini":
        reply = gemini_response_en(user_text)
        if "unavailable" in reply or "error" in reply:
            reply = groq_response_en(user_text)
    else:
        reply = groq_response_en(user_text)
        if "unavailable" in reply or "error" in reply:
            reply = gemini_response_en(user_text)
    
    return reply if reply else "LLM unavailable – check API keys in .env"