# app/tabular_rag/views.py
import os
import tempfile
from fastapi import APIRouter, UploadFile, File, HTTPException, Query
from fastapi.responses import JSONResponse, StreamingResponse
from app.llm import get_google_response_stream
from app.tabular_rag.utils import _enforce_size_limit, _parse_csv, get_postgres_connection, get_mongo_connection
from app.tabular_rag.rag import upsert_texts, query_vector_store
from app.config import Settings
import google.generativeai as genai
import json
import psycopg2.extras
import re
import logging
import pandas as pd  # For NL2Pandas
from langdetect import detect
import asyncio
from typing import AsyncGenerator
from pydub import AudioSegment
from modules.stt import speech_to_text
from modules.tts import text_to_speech
from app.config import SAMPLE_RATE

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

genai.configure(api_key=Settings.GOOGLE_API_KEY)

router = APIRouter(prefix="/tabular_rag", tags=["Tabular RAG"])

# Global in-memory storage for CSV data (for NL2Pandas)
CSV_DATA = None

def clean_sql_query(sql_text: str) -> str:
    cleaned = re.sub(r'```(?:sql)?\s*', '', sql_text, flags=re.MULTILINE)
    cleaned = re.sub(r'```$', '', cleaned, flags=re.MULTILINE)
    cleaned = ' '.join(cleaned.strip().split())
    if not cleaned.upper().startswith('SELECT'):
        raise ValueError("Generated query is not a valid SELECT query.")
    return cleaned

@router.post("/upload-csv")
async def upload_csv(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Only .csv files are supported.")
    try:
        content = _enforce_size_limit(file)
        data = _parse_csv(content)
        global CSV_DATA
        CSV_DATA = pd.DataFrame(data)  # Store as pandas DataFrame for NL2Pandas
        stored_count = upsert_texts(data, file.filename, "csv")
        return JSONResponse({
            "filename": file.filename,
            "total_rows": len(data),
            "stored_vectors": stored_count,
            "status": "success"
        })
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")

@router.post("/upload-sql")
async def upload_sql(query: str = Query(...)):
    try:
        conn = get_postgres_connection()
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            cursor.execute(query)
            data = cursor.fetchall()
        conn.close()
        stored_count = upsert_texts(data, "sql_query", "sql")
        return JSONResponse({
            "source": "sql",
            "total_rows": len(data),
            "stored_vectors": stored_count,
            "status": "success"
        })
    except psycopg2.Error as e:
        raise HTTPException(status_code=500, detail=f"SQL query execution failed: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Processing failed: {str(e)}")

@router.post("/upload-nosql")
async def upload_nosql(collection: str = Query(...)):
    try:
        db = get_mongo_connection()
        data = list(db[collection].find({}, {'_id': 0}))  # Exclude _id
        stored_count = upsert_texts(data, collection, "nosql")
        return JSONResponse({
            "source": "nosql",
            "collection": collection,
            "total_rows": len(data),
            "stored_vectors": stored_count,
            "status": "success"
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"NoSQL fetch failed: {str(e)}")

@router.get("/query")
async def query_data(
    query: str = Query(...),
    source: str = Query("csv"),
    top_k: int = Query(5)
):
    async def event_stream():
        try:
            if source == "csv" and CSV_DATA is not None:
                # NL2Pandas for CSV
                prompt = f"Convert this natural language query to a pandas query on a DataFrame called df: {query}\nReturn ONLY the pandas code, no explanations."
                model = genai.GenerativeModel('gemini-1.5-flash')
                response = model.generate_content(prompt)
                pandas_code = response.text.strip()
                pandas_code = re.sub(r'```(?:python)?\s*', '', pandas_code)
                pandas_code = re.sub(r'```$', '', pandas_code)
                
                exec_locals = {"df": CSV_DATA}
                exec(pandas_code, globals(), exec_locals)
                result = exec_locals.get('result', None)
                if isinstance(result, pd.DataFrame):
                    context = result.to_string(index=False)
                elif isinstance(result, pd.Series):
                    context = result.to_string()
                else:
                    context = str(result)
                
                if not context:
                    context = "No data found."
                
            else:
                # RAG for csv (fallback) or nosql
                results = query_vector_store(query, top_k=top_k, filter={"source": source})
                
                context_texts = [m['metadata']['text'] for m in results.get('matches', []) if 'text' in m.get('metadata', {})]
                if not context_texts:
                    yield f"data: {json.dumps({'error': 'No relevant information found.'})}\n\n"
                    yield "event: done\ndata: [DONE]\n\n"
                    return
                
                context = "\n\n".join(context_texts)
                logger.info(f"RAG context: {context}")
            
            prompt = f"""
            You are a precise chatbot. Answer the user's query concisely in natural language based EXCLUSIVELY on the provided tabular data. 
            Do NOT add any information, names, or data not explicitly present in the context. 
            If the context contains numerical results (e.g., counts or averages), use them directly with exact values. 
            For lists of names, include all names provided without truncation unless explicitly stated. 
            If no data is found, state so clearly. 
            Do not fabricate or infer additional data.
            
            Context:
            {context}
            
            Query: {query}
            
            Answer:
            """
            
            model = genai.GenerativeModel('gemini-1.5-flash')
            response = model.generate_content(prompt)
            full_response = response.text.strip()
            
            yield f"data: {json.dumps({'chunk': full_response})}\n\n"
            yield f"data: {json.dumps({'message': full_response})}\n\n"
            yield "event: done\ndata: [DONE]\n\n"
        except Exception as e:
            logger.error(f"Query processing failed: {str(e)}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
            yield "event: done\ndata: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")

# NEW: Voice Endpoint for Tabular RAG (like multimodal)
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

        transcribed = await speech_to_text(tmp_path, mode=stt_mode, lang="en")  # Adjust lang if needed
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

@router.post("/process")
async def process_audio_tabular(
    file: UploadFile = File(...),
    stt_mode: str = Query("local"),
    llm_mode: str = Query("gemini"),
    tts_mode: str = Query("gtts"),
    source: str = Query("csv"),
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
            yield "event: done\ndata: {}\n\n"
        return StreamingResponse(empty(), media_type="text/event-stream")

    try:
        detected_lang = detect(transcription)
        lang = "hi" if detected_lang.startswith("hi") else "en"
    except:
        lang = "en"

    results = query_vector_store(transcription, top_k=5, filter={"source": source})

    context_parts = []
    for match in results.get("matches", []):
        if "text" in match["metadata"]:
            txt = match["metadata"]["text"]
            context_parts.append(txt)

    context = "\n\n".join(context_parts) if context_parts else "No relevant information found."

    if lang == "hi":
        rag_prompt = (
            f"तालिका डेटा से लिए गए इस संदर्भ के आधार पर:\n{context}\n\n"
            f"प्रश्न: {transcription}\n\nसंदर्भ के आधार पर संक्षिप्त उत्तर दें:"
        )
    else:
        rag_prompt = (
            f"Based on the following tabular data context:\n{context}\n\n"
            f"Question: {transcription}\n\nProvide a concise answer based on the context only:"
        )

    async def event_stream() -> AsyncGenerator[str, None]:
        try:
            yield f"data: {json.dumps({'type': 'transcription', 'text': transcription})}\n\n"

            full_response = ""
            for chunk in get_google_response_stream(rag_prompt):
                full_response += chunk
                yield f"data: {json.dumps({'chunk': chunk})}\n\n"

            audio_path = await text_to_speech(full_response, mode=tts_mode, lang=lang)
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

            yield f"data: {json.dumps({'supportMessage': {'label': 'Ask another question?', 'options': ['Try again']}})}\n\n"
            yield "event: done\ndata: {}\n\n\n"

        except Exception as e:
            logging.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
            yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")