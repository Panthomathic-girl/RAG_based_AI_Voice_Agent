# modules/tts.py - PRODUCTION READY
from gtts import gTTS
from TTS.api import TTS
import os
import time
import edge_tts
import asyncio
from app.config import TEMP_DIR, COQUI_MODEL_NAME, KOKORO_MODEL_NAME, FALLBACK_TTS
from pydub import AudioSegment
import logging

logging.basicConfig(level=logging.INFO)
os.makedirs(TEMP_DIR, exist_ok=True)

# Global models
coqui_model = None
kokoro_model = None

def load_coqui_tts():
    global coqui_model
    if coqui_model is None:
        coqui_model = TTS(model_name=COQUI_MODEL_NAME, progress_bar=False, gpu=False)
    return coqui_model

def load_kokoro_tts():
    global kokoro_model
    if kokoro_model is None:
        kokoro_model = TTS(model_name=KOKORO_MODEL_NAME, progress_bar=False, gpu=False)
    return kokoro_model

async def edge_tts_safe(text: str, lang='hi', max_chars=1000):
    voice = "en-US-AnaNeural" if lang == 'en' else "hi-IN-SwaraNeural"
    if len(text) <= max_chars:
        communicate = edge_tts.Communicate(text, voice)
        tmp_file = os.path.join(TEMP_DIR, f"edge_{int(time.time()*1000)}.mp3")
        try:
            await communicate.save(tmp_file)
            return tmp_file
        except Exception as e:
            logging.error(f"Edge TTS failed: {e}")
            return None
    else:
        parts = [text[i:i+max_chars] for i in range(0, len(text), max_chars)]
        combined = AudioSegment.empty()
        for i, part in enumerate(parts):
            communicate = edge_tts.Communicate(part, voice)
            tmp = os.path.join(TEMP_DIR, f"edge_part_{i}.mp3")
            try:
                await communicate.save(tmp)
                combined += AudioSegment.from_mp3(tmp)
                os.unlink(tmp)
            except:
                continue
        if len(combined) == 0:
            return None
        final = os.path.join(TEMP_DIR, f"edge_final_{int(time.time()*1000)}.mp3")
        combined.export(final, format="mp3")
        return final

def gtts_safe(text: str, lang='hi'):
    max_chars = 300
    if len(text) <= max_chars:
        return gTTS(text, lang=lang)
    else:
        parts = [text[i:i+max_chars] for i in range(0, len(text), max_chars)]
        combined = AudioSegment.empty()
        for i, part in enumerate(parts):
            try:
                tts = gTTS(part, lang=lang)
                tmp = os.path.join(TEMP_DIR, f"gtts_part_{i}.mp3")
                tts.save(tmp)
                combined += AudioSegment.from_mp3(tmp)
                os.unlink(tmp)
            except:
                continue
        if len(combined) == 0:
            return None
        final = os.path.join(TEMP_DIR, f"gtts_final_{int(time.time()*1000)}.mp3")
        combined.export(final, format="mp3")
        return final

async def text_to_speech(text: str, mode: str = "edge", lang: str = 'hi') -> str:
    if not text.strip():
        text = "Sorry, something went wrong." if lang == 'en' else "क्षमा करें, कुछ गलत हुआ।"

    sentences = [s.strip() for s in text.replace("।", ".").split(".") if s.strip()]
    if not sentences:
        sentences = [text]

    audio_files = []

    for i, sentence in enumerate(sentences):
        sentence = sentence.strip() + ("." if not sentence.endswith((".", "!", "?")) else "")
        file_path = None

        try:
            if mode == "edge":
                file_path = await edge_tts_safe(sentence, lang=lang)
            elif mode == "gtts":
                tts_obj = gtts_safe(sentence, lang=lang)
                if tts_obj and isinstance(tts_obj, str):
                    file_path = tts_obj
                elif tts_obj:
                    tmp = os.path.join(TEMP_DIR, f"gtts_{int(time.time()*1000)}_{i}.mp3")
                    tts_obj.save(tmp)
                    file_path = tmp
            elif mode in ["coqui", "kokoro"]:
                model_lang = "eng" if lang == 'en' else "hin"
                model = load_coqui_tts() if mode == "coqui" else load_kokoro_tts()
                wav_file = os.path.join(TEMP_DIR, f"{mode}_{i}_{int(time.time()*1000)}.wav")
                model.tts_to_file(text=sentence, file_path=wav_file, language=model_lang, speed=1.0)
                if os.path.exists(wav_file):
                    mp3_file = wav_file.replace(".wav", ".mp3")
                    AudioSegment.from_wav(wav_file).export(mp3_file, format="mp3")
                    os.unlink(wav_file)
                    file_path = mp3_file
        except Exception as e:
            logging.error(f"{mode} TTS failed for sentence ({lang}): {e}")

        if not file_path:
            tts_obj = gtts_safe(sentence, lang=lang)
            if tts_obj and isinstance(tts_obj, str):
                file_path = tts_obj
            elif tts_obj:
                tmp = os.path.join(TEMP_DIR, f"fallback_gtts_{int(time.time()*1000)}_{i}.mp3")
                tts_obj.save(tmp)
                file_path = tmp

        if not file_path:
            beep = os.path.join(TEMP_DIR, "beep.mp3")
            if not os.path.exists(beep):
                AudioSegment.silent(duration=500).export(beep, format="mp3")
            file_path = beep

        audio_files.append(file_path)

    combined = AudioSegment.empty()
    silence = AudioSegment.silent(duration=200)
    for i, f in enumerate(audio_files):
        try:
            combined += AudioSegment.from_mp3(f)
            if i < len(audio_files) - 1:
                combined += silence
            if "beep" not in f:
                os.unlink(f)
        except:
            pass

    final_path = os.path.join(TEMP_DIR, f"final_{int(time.time()*1000)}.mp3")
    combined.export(final_path, format="mp3", bitrate="64k")
    logging.info(f"TTS SUCCESS: {final_path} ({os.path.getsize(final_path)} bytes)")
    return final_path






# # modules/tts.py - PRODUCTION READY
# # Changes: Added 'lang' param to select voices (English: 'en-US-AnaNeural', Hindi: 'hi-IN-SwaraNeural').
# # Ensured fallback uses lang-specific gTTS.
# from gtts import gTTS
# from TTS.api import TTS
# import os
# import time
# import edge_tts
# import asyncio
# from app.config import TEMP_DIR, COQUI_MODEL_NAME, KOKORO_MODEL_NAME, FALLBACK_TTS
# from pydub import AudioSegment
# import logging

# logging.basicConfig(level=logging.INFO)
# os.makedirs(TEMP_DIR, exist_ok=True)

# # Global models
# coqui_model = None
# kokoro_model = None

# def load_coqui_tts():
#     global coqui_model
#     if coqui_model is None:
#         coqui_model = TTS(model_name=COQUI_MODEL_NAME, progress_bar=False, gpu=False)
#     return coqui_model

# def load_kokoro_tts():
#     global kokoro_model
#     if kokoro_model is None:
#         kokoro_model = TTS(model_name=KOKORO_MODEL_NAME, progress_bar=False, gpu=False)
#     return kokoro_model

# async def edge_tts_safe(text: str, lang='hi', max_chars=1000):
#     """Edge TTS with chunking, lang-specific voice."""
#     voice = "en-US-AnaNeural" if lang == 'en' else "hi-IN-SwaraNeural"
#     if len(text) <= max_chars:
#         communicate = edge_tts.Communicate(text, voice)
#         tmp_file = os.path.join(TEMP_DIR, f"edge_{int(time.time()*1000)}.mp3")
#         try:
#             await communicate.save(tmp_file)
#             return tmp_file
#         except Exception as e:
#             logging.error(f"Edge TTS failed: {e}")
#             return None
#     else:
#         parts = [text[i:i+max_chars] for i in range(0, len(text), max_chars)]
#         combined = AudioSegment.empty()
#         for i, part in enumerate(parts):
#             communicate = edge_tts.Communicate(part, voice)
#             tmp = os.path.join(TEMP_DIR, f"edge_part_{i}.mp3")
#             try:
#                 await communicate.save(tmp)
#                 combined += AudioSegment.from_mp3(tmp)
#                 os.unlink(tmp)
#             except:
#                 continue
#         if len(combined) == 0:
#             return None
#         final = os.path.join(TEMP_DIR, f"edge_final_{int(time.time()*1000)}.mp3")
#         combined.export(final, format="mp3")
#         return final

# def gtts_safe(text: str, lang='hi'):
#     """gTTS with chunking for long text"""
#     max_chars = 300
#     if len(text) <= max_chars:
#         return gTTS(text, lang=lang)
#     else:
#         parts = [text[i:i+max_chars] for i in range(0, len(text), max_chars)]
#         combined = AudioSegment.empty()
#         for i, part in enumerate(parts):
#             try:
#                 tts = gTTS(part, lang=lang)
#                 tmp = os.path.join(TEMP_DIR, f"gtts_part_{i}.mp3")
#                 tts.save(tmp)
#                 combined += AudioSegment.from_mp3(tmp)
#                 os.unlink(tmp)
#             except:
#                 continue
#         if len(combined) == 0:
#             return None
#         final = os.path.join(TEMP_DIR, f"gtts_final_{int(time.time()*1000)}.mp3")
#         combined.export(final, format="mp3")
#         return final

# async def text_to_speech(text: str, mode: str = "edge", lang: str = 'hi') -> str:
#     """Returns path to MP3 file. Handles lang for voices/models."""
#     if not text.strip():
#         text = "Sorry, something went wrong." if lang == 'en' else "क्षमा करें, कुछ गलत हुआ।"

#     # Split into sentences
#     sentences = [s.strip() for s in text.replace("।", ".").split(".") if s.strip()]
#     if not sentences:
#         sentences = [text]

#     audio_files = []

#     for i, sentence in enumerate(sentences):
#         sentence = sentence.strip() + ("." if not sentence.endswith((".", "!", "?")) else "")
#         file_path = None

#         try:
#             if mode == "edge":
#                 file_path = await edge_tts_safe(sentence, lang=lang)
#             elif mode == "gtts":
#                 tts_obj = gtts_safe(sentence, lang=lang)
#                 if tts_obj and isinstance(tts_obj, str):
#                     file_path = tts_obj
#                 elif tts_obj:
#                     tmp = os.path.join(TEMP_DIR, f"gtts_{int(time.time()*1000)}_{i}.mp3")
#                     tts_obj.save(tmp)
#                     file_path = tmp
#             elif mode in ["coqui", "kokoro"]:
#                 model_lang = "eng" if lang == 'en' else "hin"
#                 model = load_coqui_tts() if mode == "coqui" else load_kokoro_tts()
#                 wav_file = os.path.join(TEMP_DIR, f"{mode}_{i}_{int(time.time()*1000)}.wav")
#                 model.tts_to_file(text=sentence, file_path=wav_file, language=model_lang, speed=1.0)
#                 if os.path.exists(wav_file):
#                     mp3_file = wav_file.replace(".wav", ".mp3")
#                     AudioSegment.from_wav(wav_file).export(mp3_file, format="mp3")
#                     os.unlink(wav_file)
#                     file_path = mp3_file
#         except Exception as e:
#             logging.error(f"{mode} TTS failed for sentence ({lang}): {e}")

#         # Fallback to gTTS
#         if not file_path:
#             tts_obj = gtts_safe(sentence, lang=lang)
#             if tts_obj and isinstance(tts_obj, str):
#                 file_path = tts_obj
#             elif tts_obj:
#                 tmp = os.path.join(TEMP_DIR, f"fallback_gtts_{int(time.time()*1000)}_{i}.mp3")
#                 tts_obj.save(tmp)
#                 file_path = tmp

#         if not file_path:
#             beep = os.path.join(TEMP_DIR, "beep.mp3")
#             if not os.path.exists(beep):
#                 AudioSegment.silent(duration=500).export(beep, format="mp3")
#             file_path = beep

#         audio_files.append(file_path)

#     # Combine with 200ms silence between sentences
#     combined = AudioSegment.empty()
#     silence = AudioSegment.silent(duration=200)
#     for i, f in enumerate(audio_files):
#         try:
#             combined += AudioSegment.from_mp3(f)
#             if i < len(audio_files) - 1:
#                 combined += silence
#             if "beep" not in f:
#                 os.unlink(f)
#         except:
#             pass

#     final_path = os.path.join(TEMP_DIR, f"final_{int(time.time()*1000)}.mp3")
#     combined.export(final_path, format="mp3", bitrate="64k")
#     return final_path