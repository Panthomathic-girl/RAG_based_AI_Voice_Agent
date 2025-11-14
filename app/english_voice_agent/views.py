# app/english_voice_agent/views.py
# Changes: Import llm_en.py, no changes to syntax – production-ready.
import os
import importlib
os.environ['LANGUAGE'] = 'en'
import app.config
importlib.reload(app.config)
assert app.config.LANGUAGE == 'en'

from fastapi import APIRouter, UploadFile, File, HTTPException, Query, BackgroundTasks
from fastapi.responses import StreamingResponse, JSONResponse
import asyncio
import json
import tempfile
import logging
import time
from pydub import AudioSegment
from modules.stt import speech_to_text
from modules.llm_en import get_llm_response_en  # English LLM
from app.config import SAMPLE_RATE, FALLBACK_TTS
from typing import AsyncGenerator

router = APIRouter(prefix="/english_voice_agent", tags=["English Voice Agent"])

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("logs/app.log"), logging.StreamHandler()]
)

def cleanup_file(path: str):
    if os.path.exists(path):
        os.unlink(path)

class VoiceAgent:
    def __init__(self, stt_mode: str = "local", tts_mode: str = "gtts", llm_mode: str = "gemini"):
        self.stt_mode = stt_mode
        self.tts_mode = tts_mode
        self.llm_mode = llm_mode
        self.lang = 'en'

    async def process_audio_to_text(self, audio_bytes: bytes, stt_mode: str, file_extension: str) -> str:
        with tempfile.NamedTemporaryFile(suffix=f".{file_extension}", delete=False) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name
        try:
            if file_extension.lower() == "webm":
                wav_path = tmp_path.replace(".webm", ".wav")
                audio = AudioSegment.from_file(tmp_path, format="webm")
                audio = audio.set_frame_rate(SAMPLE_RATE).set_channels(1)
                audio.export(wav_path, format="wav")
                tmp_path = wav_path
            text = await asyncio.wait_for(speech_to_text(tmp_path, mode=stt_mode, lang=self.lang), timeout=20.0)
            logging.info(f"STT Result: {text}")
            return text if text else "[no speech]"
        except asyncio.TimeoutError:
            logging.error("STT timeout")
            return "[no speech]"
        except Exception as e:
            logging.error(f"STT processing error: {str(e)}")
            return "[no speech]"
        finally:
            cleanup_file(tmp_path)
            if file_extension.lower() == "webm" and 'wav_path' in locals() and os.path.exists(wav_path):
                cleanup_file(wav_path)

    async def generate_response(self, text: str, llm_mode: str) -> str:
        if not text or text == "[no speech]":
            return "I didn't hear anything. Please speak again."
        if "bye" in text.lower() or "exit" in text.lower():
            return "Goodbye! Have a great day."
        return get_llm_response_en(text, mode=llm_mode)

    async def stream_llm_response(self, text: str, llm_mode: str) -> AsyncGenerator[dict, None]:
        full_response = await self.generate_response(text, llm_mode)
        words = full_response.split()
        first_chunk = True
        start_time = time.time()
        for word in words:
            chunk = word + " "
            yield {
                "type": "text_chunk",
                "chunk": chunk,
                "ttfc": time.time() - start_time if first_chunk else None
            }
            first_chunk = False
            await asyncio.sleep(0.05)
        if full_response.endswith((".", "!", "?")):
            yield {
                "type": "text_chunk",
                "chunk": full_response[-1],
                "ttfc": None
            }

    async def text_to_audio(self, text: str, tts_mode: str) -> bytes:
        from modules.tts import text_to_speech
        try:
            file_path = await asyncio.wait_for(text_to_speech(text, mode=tts_mode, lang=self.lang), timeout=20.0)
            if not file_path or not os.path.exists(file_path):
                logging.warning(f"TTS failed for {tts_mode}, falling back to {FALLBACK_TTS}")
                file_path = await text_to_speech(text, mode=FALLBACK_TTS, lang=self.lang)
            if not file_path:
                raise HTTPException(status_code=500, detail="TTS generation failed")
            with open(file_path, "rb") as f:
                audio_bytes = f.read()
            cleanup_file(file_path)
            return audio_bytes
        except Exception as e:
            logging.error(f"TTS error: {str(e)}")
            raise HTTPException(status_code=500, detail=f"TTS failed: {str(e)}")

agent = VoiceAgent()

@router.post("/voice-upload")
async def voice_upload(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    stt_mode: str = Query("local"),
    tts_mode: str = Query("gtts"),
    llm_mode: str = Query("gemini")
):
    if not file.filename.lower().endswith(('.wav', '.mp3', '.webm')):
        raise HTTPException(status_code=415, detail="Only WAV/MP3/WebM files are supported.")
    if stt_mode not in ["local", "groq"]:
        raise HTTPException(status_code=400, detail="Invalid STT mode. Choose 'local' or 'groq'.")
    if tts_mode not in ["gtts", "coqui", "kokoro", "edge"]:
        raise HTTPException(status_code=400, detail="Invalid TTS mode. Choose 'gtts', 'coqui', 'kokoro', or 'edge'.")
    if llm_mode not in ["gemini", "groq"]:
        raise HTTPException(status_code=400, detail="Invalid LLM mode. Choose 'gemini' or 'groq'.")
    contents = await file.read()
    file_extension = file.filename.split('.')[-1].lower()
    try:
        text = await agent.process_audio_to_text(contents, stt_mode=stt_mode, file_extension=file_extension)
        response_text = await agent.generate_response(text, llm_mode=llm_mode)
        audio_bytes = await agent.text_to_audio(response_text, tts_mode=tts_mode)
        return JSONResponse({
            "transcription": text,
            "response": response_text,
            "audio": audio_bytes.hex(),
            "supportMessage": {"label": "Do you want to know more?", "options": ["Record Again"]}
        })
    except Exception as e:
        logging.error(f"Upload processing failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")

@router.post("/voice-stream")
async def voice_stream(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    stt_mode: str = Query("local"),
    tts_mode: str = Query("gtts"),
    llm_mode: str = Query("gemini")
):
    if not file.filename.lower().endswith(('.wav', '.mp3', '.webm')):
        raise HTTPException(status_code=415, detail="Only WAV/MP3/WebM files are supported.")
    if stt_mode not in ["local", "groq"]:
        raise HTTPException(status_code=400, detail="Invalid STT mode. Choose 'local' or 'groq'.")
    if tts_mode not in ["gtts", "coqui", "kokoro", "edge"]:
        raise HTTPException(status_code=400, detail="Invalid TTS mode. Choose 'gtts', 'coqui', 'kokoro', or 'edge'.")
    if llm_mode not in ["gemini", "groq"]:
        raise HTTPException(status_code=400, detail="Invalid LLM mode. Choose 'gemini' or 'groq'.")
    contents = await file.read()
    file_extension = file.filename.split('.')[-1].lower()
    text = await agent.process_audio_to_text(contents, stt_mode=stt_mode, file_extension=file_extension)

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            yield f"data: {json.dumps({'type': 'transcription', 'text': text, 'timestamp': time.time()})}\n\n"
            if not text or text == "[no speech]":
                yield f"data: {json.dumps({'type': 'no_speech'})}\n\n"
                yield "event: done\ndata: {}\n\n"
                return
            full_response = ""
            async for chunk_data in agent.stream_llm_response(text, llm_mode):
                full_response += chunk_data["chunk"]
                yield f"data: {json.dumps(chunk_data)}\n\n"
            audio_bytes = await agent.text_to_audio(full_response, tts_mode=tts_mode)
            chunk_size = 1024 * 10
            for i in range(0, len(audio_bytes), chunk_size):
                chunk = audio_bytes[i:i + chunk_size]
                yield f"data: {json.dumps({'type': 'audio_chunk', 'data': chunk.hex(), 'index': i // chunk_size, 'total': (len(audio_bytes) + chunk_size - 1) // chunk_size})}\n\n"
                await asyncio.sleep(0.01)
            yield f"data: {json.dumps({'type': 'audio_done'})}\n\n"
            yield f"data: {json.dumps({'supportMessage': {'label': 'Do you want to know more?', 'options': ['Record Again']}})}\n\n"
            yield "event: done\ndata: {}\n\n"
        except Exception as e:
            logging.error(f"Stream error: {str(e)}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
            yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")