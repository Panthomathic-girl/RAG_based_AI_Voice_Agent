# app/multimodal_rag/views.py
import os
import json
import time
import logging
import tempfile
import asyncio
from typing import AsyncGenerator

from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from pydub import AudioSegment

from app.multimodal_rag.utils import (
    _enforce_size_limit,
    _save_to_temp,
    _extract_pdf_text,
    _extract_pdf_images,
)
from app.multimodal_rag.rag import get_vector_store, upsert_texts, query_vector_store
from app.llm import get_google_response_stream, get_image_description
from modules.stt import speech_to_text
from modules.tts import text_to_speech
from app.config import SAMPLE_RATE

router = APIRouter(prefix="/multimodal_rag", tags=["Multimodal RAG (PDF)"])

# --------------------------------------------------------------------------- #
# 1. PDF upload
# --------------------------------------------------------------------------- #
@router.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF files supported.")

    content = _enforce_size_limit(file)
    temp_path = _save_to_temp(content, ".pdf")

    try:
        text, num_pages = _extract_pdf_text(temp_path)
        upsert_texts(text, file.filename, "pdf", source="text")

        images = _extract_pdf_images(content)
        for img_bytes, page_num in images:
            desc = get_image_description(img_bytes)
            upsert_texts(
                desc,
                file.filename,
                "pdf",
                source="image",
                extra_metadata={"page_number": page_num},
            )

        return JSONResponse(
            {"filename": file.filename, "pages": num_pages, "status": "success"}
        )
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


# --------------------------------------------------------------------------- #
# 2. Text-only stream (debug)
# --------------------------------------------------------------------------- #
@router.get("/stream")
async def multimodal_stream(
    query: str = Query(...),
    filename: str = Query(None),
    top_k: int = Query(5),
):
    filter_ = {"filename": {"$eq": filename}} if filename else None
    results = query_vector_store(query, top_k=top_k, filter=filter_)

    context_texts = []
    for match in results.get("matches", []):
        if "text" in match["metadata"]:
            src = match["metadata"].get("source", "text")
            txt = match["metadata"]["text"]
            if src == "image":
                txt = f"Image on page {match['metadata'].get('page_number', 'unknown')}: {txt}"
            context_texts.append(txt)

    async def event_stream():
        if context_texts:
            context = "\n\n".join(context_texts)
            rag_prompt = f"Based on context from PDF:\n{context}\n\nQuestion: {query}\nAnswer concisely:"
            full = ""
            for chunk in get_google_response_stream(rag_prompt):
                full += chunk
                yield f"data: {json.dumps({'chunk': chunk})}\n\n"
            yield f"data: {json.dumps({'message': full})}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


# --------------------------------------------------------------------------- #
# 3. Safe audio → text
# --------------------------------------------------------------------------- #
async def process_audio_to_text(audio_bytes: bytes, stt_mode: str, file_extension: str) -> str:
    with tempfile.NamedTemporaryFile(suffix=f".{file_extension}", delete=False) as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    wav_path: str | None = None
    try:
        if file_extension.lower() == "webm":
            wav_path = tmp_path.replace(".webm", ".wav")
            audio = AudioSegment.from_file(tmp_path, format="webm")
            audio = audio.set_frame_rate(SAMPLE_RATE).set_channels(1)
            audio.export(wav_path, format="wav")
            tmp_path = wav_path

        transcribed = await speech_to_text(tmp_path, mode=stt_mode, lang="en")
        return transcribed.strip() if transcribed else "[no speech]"

    except Exception as e:
        logging.error(f"STT failed: {e}")
        return "[no speech]"

    finally:
        for path in (tmp_path, wav_path):
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except Exception as e:
                    logging.warning(f"Failed to delete temp file {path}: {e}")


# --------------------------------------------------------------------------- #
# 4. Main Voice RAG Endpoint
# --------------------------------------------------------------------------- #
@router.post("/process")
async def process_audio_pdf(
    file: UploadFile = File(...),
    stt_mode: str = Query("local"),
    llm_mode: str = Query("gemini"),
    tts_mode: str = Query("gtts"),
    filename: str = Query(...),
):
    allowed = {".wav", ".mp3", ".webm"}
    ext = "." + file.filename.split(".")[-1].lower()
    if ext not in allowed:
        raise HTTPException(status_code=415, detail="Only .wav, .mp3, .webm supported.")

    audio_bytes = await file.read()
    transcription = await process_audio_to_text(audio_bytes, stt_mode, ext[1:])

    if not transcription or transcription == "[no speech]":
        async def empty():
            yield f"data: {json.dumps({'type': 'no_speech'})}\n\n"
            yield "event: done" + "data: {}\n\n"
        return StreamingResponse(empty(), media_type="text/event-stream")

    filter_ = {"filename": {"$eq": filename}}
    results = query_vector_store(transcription, top_k=5, filter=filter_)

    context_parts = []
    for match in results.get("matches", []):
        if "text" in match["metadata"]:
            src = match["metadata"].get("source", "text")
            txt = match["metadata"]["text"]
            if src == "image":
                txt = f"Image description: {txt}"
            context_parts.append(txt)

    context = "\n\n".join(context_parts) if context_parts else "No relevant information found."
    rag_prompt = (
        f"Based on the following context from PDF (text and images):\n{context}\n\n"
        f"Question: {transcription}\n\nProvide a concise answer based on the context only:"
    )

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            # 1. Transcription
            yield f"data: {json.dumps({'type': 'transcription', 'text': transcription})}\n\n"

            # 2. LLM Streaming
            full_response = ""
            for chunk in get_google_response_stream(rag_prompt):
                full_response += chunk
                yield f"data: {json.dumps({'chunk': chunk})}\n\n"

            # 3. TTS + Stream Audio
            audio_path = await text_to_speech(full_response, mode=tts_mode, lang="en")
            logging.info(f"TTS generated: {audio_path}")

            try:
                with open(audio_path, "rb") as f:
                    audio_data = f.read()

                chunk_size = 10 * 1024
                total_chunks = (len(audio_data) + chunk_size - 1) // chunk_size
                for i in range(0, len(audio_data), chunk_size):
                    chunk = audio_data[i:i + chunk_size]
                    yield f"data: {json.dumps({'type': 'audio_chunk', 'data': chunk.hex(), 'index': i // chunk_size, 'total': total_chunks})}\n\n"
                    await asyncio.sleep(0.01)

                yield f"data: {json.dumps({'type': 'audio_done'})}\n\n"

            finally:
                if os.path.exists(audio_path):
                    os.unlink(audio_path)
                    logging.info(f"TTS file cleaned: {audio_path}")

            # 4. Support Message
            yield f"data: {json.dumps({'supportMessage': {'label': 'Ask another question?', 'options': ['Try again']}})}\n\n"
            yield "event: done\ndata: {}\n\n\n"

        except Exception as e:
            logging.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
            yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")