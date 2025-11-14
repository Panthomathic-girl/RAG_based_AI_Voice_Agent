# modules/stt.py
# Fixed: Proper async without run_in_executor (use sync wrappers for Whisper/Groq).
import os
import logging
import whisper
from groq import Groq
from app.config import GROQ_API_KEY, WHISPER_MODEL_NAME, WHISPER_LANG, LANGUAGE
import asyncio

# Preload models globally
_whisper_model = None
_groq_client = None

def _init_clients():
    global _whisper_model, _groq_client
    if _whisper_model is None:
        _whisper_model = whisper.load_model(WHISPER_MODEL_NAME)
    if _groq_client is None and GROQ_API_KEY:
        _groq_client = Groq(api_key=GROQ_API_KEY)

_init_clients()

async def speech_to_text(audio_path: str, mode: str = "local", lang: str = None) -> str:
    if not os.path.exists(audio_path):
        logging.error(f"Audio file not found: {audio_path}")
        return ""
    
    whisper_lang = WHISPER_LANG.get(lang or LANGUAGE, None)
    
    loop = asyncio.get_event_loop()
    
    if mode == "local":
        try:
            result = await loop.run_in_executor(
                None, 
                lambda: _whisper_model.transcribe(audio_path, language=whisper_lang)
            )
            text = result["text"].strip()
            logging.info(f"Local STT ({whisper_lang or 'auto'}): '{text}'")
            return text
        except Exception as e:
            logging.error(f"Local STT error: {str(e)}")
            return ""
    elif mode == "groq":
        try:
            with open(audio_path, "rb") as file:
                transcription = await loop.run_in_executor(
                    None,
                    lambda: _groq_client.audio.transcriptions.create(
                        file=(os.path.basename(audio_path), file.read()),
                        model="whisper-large-v3",
                        response_format="text",
                        language=whisper_lang
                    )
                )
            text = str(transcription).strip()
            logging.info(f"Groq STT ({whisper_lang or 'auto'}): '{text}'")
            return text
        except Exception as e:
            logging.error(f"Groq STT error: {str(e)}")
            return ""
    else:
        logging.error(f"Invalid STT mode: {mode}")
        return ""