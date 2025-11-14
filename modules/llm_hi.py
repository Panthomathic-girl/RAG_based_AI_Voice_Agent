# modules/llm_hi.py
# Changes: Added _clean() to remove symbols (** `` ''' etc.). Prompt emphasizes "plain text only, no symbols, no grammar notes".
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
        logging.error(f"Gemini HI init failed: {e}")

groq_client = None
if GROQ_API_KEY and not GROQ_API_KEY.startswith("your-"):
    try:
        groq_client = Groq(api_key=GROQ_API_KEY)
    except Exception as e:
        logging.error(f"Groq HI init failed: {e}")

def _clean(text: str) -> str:
    """Remove all symbols, markdown, grammar notes."""
    text = re.sub(r'[\*`\'"()[\]{}<>\-_\|]', '', text)  # Remove ** `` ''' etc.
    text = re.sub(r'\s+', ' ', text).strip()  # Clean spaces
    text = re.sub(r'(grammar|symbol|note|mark|format)', '', text, flags=re.I)  # Remove grammar mentions
    return text

def gemini_response_hi(user_text: str) -> str:
    if not gemini_model:
        return "Gemini unavailable – set GEMINI_API_KEY in .env"
    try:
        prompt = f"आप एक सहायक वॉयस असिस्टेंट हैं। यदि एकाधिक प्रश्न हैं, तो सभी को संबोधित करें। स्वाभाविक और संक्षिप्त रूप से हिंदी में उत्तर दें। उत्तर में कोई मार्कडाउन, बोल्ड, इटैलिक, कोड, या कोई विशेष प्रतीक (** `` ''') का उपयोग न करें। केवल सादा पाठ दें। कोई व्याकरण नोट्स न जोड़ें।\nउपयोगकर्ता: {user_text}\nसहायक:"
        response = gemini_model.generate_content(prompt)
        reply = _clean(response.text.strip())
        logging.info(f"Gemini HI: {reply[:50]}...")
        return reply
    except Exception as e:
        logging.error(f"Gemini HI error: {e}")
        return "Gemini त्रुटि – Groq fallback आज़माएं।"

def groq_response_hi(user_text: str) -> str:
    if not groq_client:
        return "Groq unavailable – set GROQ_API_KEY in .env"
    try:
        prompt = f"आप एक सहायक वॉयस असिस्टेंट हैं। यदि एकाधिक प्रश्न हैं, तो सभी को संबोधित करें। स्वाभाविक और संक्षिप्त रूप से हिंदी में उत्तर दें। उत्तर में कोई मार्कडाउन, बोल्ड, इटैलिक, कोड, या कोई विशेष प्रतीक (** `` ''') का उपयोग न करें। केवल सादा पाठ दें। कोई व्याकरण नोट्स न जोड़ें।\nउपयोगकर्ता: {user_text}\nसहायक:"
        response = groq_client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=GROQ_MODEL,
            temperature=0.5,
            max_tokens=150
        )
        reply = _clean(response.choices[0].message.content.strip())
        logging.info(f"Groq HI: {reply[:50]}...")
        return reply
    except Exception as e:
        logging.error(f"Groq HI error: {e}")
        return "Groq त्रुटि – कनेक्शन जांचें।"

def get_llm_response_hi(user_text: str, mode: str = "gemini") -> str:
    if not user_text.strip():
        return "मैंने कुछ नहीं सुना। कृपया फिर से बोलें।"
    if "bye" in user_text.lower() or "exit" in user_text.lower():
        return "अलविदा! आपका दिन शुभ हो।"
    
    reply = None
    if mode == "gemini":
        reply = gemini_response_hi(user_text)
        if "unavailable" in reply or "error" in reply:
            reply = groq_response_hi(user_text)
    else:
        reply = groq_response_hi(user_text)
        if "unavailable" in reply or "error" in reply:
            reply = gemini_response_hi(user_text)
    
    return reply if reply else "LLM उपलब्ध नहीं – .env में API keys सेट करें"