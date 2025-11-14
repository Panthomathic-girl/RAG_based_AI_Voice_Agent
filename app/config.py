# app/config.py
# Updated to include DB credentials for SQL/NoSQL.
import os
from dotenv import load_dotenv

load_dotenv()

# Language for non-RAG
LANGUAGE = os.getenv("LANGUAGE", "en").lower()

# API Keys
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or "your-gemini-api-key-here"
GROQ_API_KEY = os.getenv("GROQ_API_KEY") or "your-groq-api-key-here"
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_UNSTRUCTURED_INDEX = os.getenv("PINECONE_UNSTRUCTURED_INDEX", "rag-pdf-index")
PINECONE_TABULAR_INDEX = os.getenv("PINECONE_TABULAR_INDEX", "tabular-index")
PINECONE_CLOUD = os.getenv("PINECONE_CLOUD", "aws")
PINECONE_REGION = os.getenv("PINECONE_REGION", "us-east-1")

# DB Credentials for SQL/NoSQL
POSTGRES_DB = os.getenv("POSTGRES_DB")
POSTGRES_USER = os.getenv("POSTGRES_USER")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
MONGO_HOST = os.getenv("MONGO_HOST", "localhost")
MONGO_PORT = os.getenv("MONGO_PORT", "27017")
MONGO_USER = os.getenv("MONGO_USER")
MONGO_PASSWORD = os.getenv("MONGO_PASSWORD")
MONGO_DB = os.getenv("MONGO_DB")

# Audio Settings
SAMPLE_RATE = 16000
RECORD_SECONDS = 5
WHISPER_MODEL_NAME = "small.en" if LANGUAGE == "en" else "small"

# TTS Settings
COQUI_MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
KOKORO_MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
FALLBACK_TTS = "gtts"

# LLM Models
GEMINI_MODEL = "gemini-2.5-flash"
GROQ_MODEL = "llama-3.1-8b-instant"

# Paths
TEMP_DIR = "temp_audio"
LOG_DIR = "logs"
os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

# Language Mappings
VOICE_MAP = {
    "hi": "hi-IN-SwaraNeural",
    "en": "en-US-AnaNeural"
}
WHISPER_LANG = {
    "hi": None,
    "en": "en"
}
COQUI_LANG = {
    "hi": "hin",
    "en": "eng"
}

class Settings:
    GOOGLE_API_KEY = GOOGLE_API_KEY
    PINECONE_API_KEY = PINECONE_API_KEY
    PINECONE_UNSTRUCTURED_INDEX = PINECONE_UNSTRUCTURED_INDEX
    PINECONE_TABULAR_INDEX = PINECONE_TABULAR_INDEX
    PINECONE_CLOUD = PINECONE_CLOUD
    PINECONE_REGION = PINECONE_REGION
    POSTGRES_DB = POSTGRES_DB
    POSTGRES_USER = POSTGRES_USER
    POSTGRES_PASSWORD = POSTGRES_PASSWORD
    POSTGRES_HOST = POSTGRES_HOST
    POSTGRES_PORT = POSTGRES_PORT
    MONGO_HOST = MONGO_HOST
    MONGO_PORT = MONGO_PORT
    MONGO_USER = MONGO_USER
    MONGO_PASSWORD = MONGO_PASSWORD
    MONGO_DB = MONGO_DB

# # app/config.py
# # Unified configuration for both Hindi and English voice agents.
# # Set LANGUAGE = "hi" for Hindi agent, LANGUAGE = "en" for English agent.
# import os
# from dotenv import load_dotenv

# load_dotenv()

# # -------------------------------------------------------------------------
# # LANGUAGE SWITCH (set per-agent in views.py or via environment variable)
# # -------------------------------------------------------------------------
# LANGUAGE = os.getenv("LANGUAGE", "hi").lower()   # default = Hindi

# # -------------------------------------------------------------------------
# # API KEYS
# # -------------------------------------------------------------------------
# GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or "your-gemini-api-key-here"
# GROQ_API_KEY   = os.getenv("GROQ_API_KEY")   or "your-groq-api-key-here"

# # -------------------------------------------------------------------------
# # AUDIO SETTINGS
# # -------------------------------------------------------------------------
# SAMPLE_RATE       = 16000
# RECORD_SECONDS    = 5

# # Whisper model – English-only model is faster & more accurate for English
# WHISPER_MODEL_NAME = "small.en" if LANGUAGE == "en" else "small"

# # -------------------------------------------------------------------------
# # TTS SETTINGS
# # -------------------------------------------------------------------------
# # XTTS models support both languages (use same model, language flag is passed at runtime)
# COQUI_MODEL_NAME  = "tts_models/multilingual/multi-dataset/xtts_v2"
# KOKORO_MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
# FALLBACK_TTS      = "gtts"

# # -------------------------------------------------------------------------
# # LLM MODELS (Updated for 2025)
# # -------------------------------------------------------------------------
# GEMINI_MODEL = "gemini-2.5-flash"          # Fast, multilingual (updated from 1.5)
# GROQ_MODEL   = "llama-3.1-8b-instant"            # Reliable, fast (updated from 3.1-instant)

# # -------------------------------------------------------------------------
# # PATHS
# # -------------------------------------------------------------------------
# TEMP_DIR = "temp_audio"
# LOG_DIR  = "logs"
# os.makedirs(TEMP_DIR, exist_ok=True)
# os.makedirs(LOG_DIR,  exist_ok=True)

# # -------------------------------------------------------------------------
# # LANGUAGE-SPECIFIC MAPPINGS (used by modules/tts.py, llm.py, stt.py)
# # -------------------------------------------------------------------------
# VOICE_MAP = {
#     "hi": "hi-IN-SwaraNeural",
#     "en": "en-US-AnaNeural"
# }

# # Whisper language code for forced detection
# WHISPER_LANG = {
#     "hi": None,      # auto-detect (Hindi + English)
#     "en": "en"       # force English
# }

# # Coqui / Kokoro language code
# COQUI_LANG = {
#     "hi": "hin",
#     "en": "eng"
# }






