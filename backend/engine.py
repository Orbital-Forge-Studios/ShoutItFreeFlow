import os
import sys

# Detect if running in a PyInstaller bundle
IS_FROZEN = getattr(sys, 'frozen', False)

# ─── Console Hiding for Windows Defender Heuristic Bypass ─────────────────────
# We compile as a console app to avoid aggressive AV heuristics, but hide the
# console window programmatically on startup for a clean GUI experience.
if IS_FROZEN:
    try:
        import ctypes
        kernel32 = ctypes.WinDLL('kernel32')
        user32 = ctypes.WinDLL('user32')
        hWnd = kernel32.GetConsoleWindow()
        if hWnd:
            user32.ShowWindow(hWnd, 0)  # 0 = SW_HIDE
    except Exception as e:
        pass

# ─── PyInstaller PATH Injection for ctypes (sounddevice / portaudio) ──────────
# sounddevice loads portaudio DLLs using ctypes, which requires sys._MEIPASS
# to be in the DLL search PATH when running as a compiled executable.
if IS_FROZEN:
    os.environ['PATH'] = sys._MEIPASS + os.pathsep + os.environ.get('PATH', '')

# ─── PyInstaller --noconsole Stdout/Stderr Redirect Fix ────────────────────────
# In --noconsole mode, sys.stdout and sys.stderr are None. This causes libraries
# like uvicorn (which checks sys.stdout.isatty()) to crash.
# We redirect standard output and error to an engine.log file next to the exe when frozen,
# which also acts as a useful debug log.
if IS_FROZEN:
    exe_dir = os.path.dirname(sys.executable)
    data_dir = os.path.join(exe_dir, "backend")
    os.makedirs(data_dir, exist_ok=True)
    log_file_path = os.path.join(data_dir, "engine.log")
    
    class FileStream:
        def __init__(self, filepath):
            self.file = open(filepath, "a", encoding="utf-8")
        def write(self, data):
            self.file.write(data)
            self.file.flush()
        def flush(self):
            self.file.flush()
        def isatty(self):
            return False
            
    # Redirect streams if they are None or we want to capture logs
    sys.stdout = FileStream(log_file_path)
    sys.stderr = FileStream(log_file_path)
elif sys.stdout is None or sys.stderr is None:
    class DummyStream:
        def write(self, data): pass
        def flush(self): pass
        def isatty(self): return False
    if sys.stdout is None:
        sys.stdout = DummyStream()
    if sys.stderr is None:
        sys.stderr = DummyStream()

# ─── Command-Line Overlay Flag Check ──────────────────────────────────────────
# This is placed at the absolute top of the file to bypass heavy imports
# (like torch, faster-whisper, etc.) and launch the Tkinter GUI instantly.
if "--overlay" in sys.argv:
    try:
        from overlay import FlowOverlay
        import tkinter as tk
        app = FlowOverlay()
        sw = app.root.winfo_screenwidth()
        sh = app.root.winfo_screenheight()
        app.root.geometry(f"+{int(sw/2-95)}+{sh-100}")
        app.root.mainloop()
    except Exception as e:
        print(f"Error launching overlay GUI: {e}")
    sys.exit(0)

import queue
import re
import sounddevice as sd
import numpy as np
import json
import subprocess
import datetime
import threading
import time
import requests
import math
import asyncio
import string
import difflib
import wave

try:
    import pythoncom
except ImportError:
    try:
        import pywin32_bootstrap
        import pythoncom
    except ImportError:
        pass # Handled internally if needed, but prevents crash on import
import winsound
import pystray
import traceback
from PIL import Image, ImageDraw
import psutil
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
from comtypes import CLSCTX_ALL
from ctypes import cast, POINTER
import torch
import pyperclip
from faster_whisper import WhisperModel
from pynput import keyboard
from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
import uvicorn
from huggingface_hub import hf_hub_download
import webbrowser
import win32gui
import win32con

class SafeStaticFiles(StaticFiles):
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        await super().__call__(scope, receive, send)

# Silicon HF warnings
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

app = FastAPI()

# Global state
active_connections: list[WebSocket] = []

# Configuration
WHISPER_MODEL_SIZE = "small"
GGUF_REPO = "bartowski/google_gemma-4-E4B-it-GGUF"
GGUF_FILE = "google_gemma-4-E4B-it-Q4_K_M.gguf"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
COMPUTE_TYPE = "float16" if torch.cuda.is_available() else "int8"
LLAMA_SERVER_PORT = 8080

if IS_FROZEN:
    # Directory of the running executable
    EXE_DIR = os.path.dirname(sys.executable)
    # PyInstaller temporary extraction folder
    BASE_DIR = sys._MEIPASS
    
    # Executable-relative paths for user data and external binaries
    DATA_DIR = os.path.join(EXE_DIR, "backend")
    BIN_DIR = os.path.join(DATA_DIR, "bin")
    
    # Bundled frontend static assets
    DIST_DIR = os.path.join(BASE_DIR, "static")
else:
    # Development mode paths
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    DATA_DIR = BASE_DIR
    BIN_DIR = os.path.join(BASE_DIR, "bin")
    DIST_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend", "dist")

HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
DICT_FILE = os.path.join(DATA_DIR, "dictionary.json")
SNIP_FILE = os.path.join(DATA_DIR, "snippets.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
SCRATCHPAD_FILE = os.path.join(DATA_DIR, "scratchpad.json")


class DictationEngine:
    def __init__(self):
        self.recording = False
        self.whisper_model = None
        self.llama_process = None
        self.current_audio = []
        self.history = self._load_data(HISTORY_FILE)
        self.dictionary = self._load_data(DICT_FILE)
        self.snippets = self._load_data(SNIP_FILE)
        self.settings = self._load_data(SETTINGS_FILE)
        self.notes = self._load_data(SCRATCHPAD_FILE)
        if not self.settings:
            self.settings = {}
        # Ensure all default keys exist in settings
        defaults = {
            "style": "Professional", 
            "outputMode": "type",
            "hotkey": "alt+f8",
            "mic": "Default",
            "language": "English",
            "launchAtLogin": False,
            "showFlowBar": True,
            "dictationSounds": True,
            "muteMusic": False,
            "vibeVariables": False,
            "vibeFileTagging": True,
            "autoSaveNotes": True,
            "autoAddDictionary": False,
            "creatorMode": False,
            "userName": "User",
            "llmMode": "local",
            "geminiApiKey": "",
            "smartContext": True,
            "translateMode": False,
            "whisperModel": "base",
            "autoOpenBrowser": "edge_app"
        }
        for k, v in defaults.items():
            if k not in self.settings:
                self.settings[k] = v
        if not self.notes:
            self.notes = [{
                "id": "welcome",
                "title": "Welcome to Flow Scratchpad",
                "content": "This is your new scratchpad. You can draft long notes, emails, or ideas here.\n\nEverything you type is auto-saved locally.",
                "x": 450,
                "y": 100,
                "isOpen": True
            }]
            
        self.http_session = requests.Session()
            
        self.original_mute_state = False
        self.overlay_process = None
        # Use definitive path for assets (relative to DATA_DIR)
        self.assets_dir = os.path.join(DATA_DIR, "assets")
        
        # Thread-safety for shared recording state
        self.state_lock = threading.Lock()
        self.models_ready = threading.Event()
        self._history_id_counter = 0
        self.audio_stream = None
        
        # Initialize models lazily
        self._load_models_thread = threading.Thread(target=self._load_models, daemon=True)
        self._load_models_thread.start()

    def get_mic_device_index(self):
        """Resolve the configured microphone name to a sounddevice device index."""
        mic_name = self.settings.get("mic", "Default")
        if mic_name == "Default":
            return None
        try:
            devices = sd.query_devices()
            for i, d in enumerate(devices):
                if d.get('max_input_channels', 0) > 0 and d.get('name') == mic_name:
                    return i
        except Exception as e:
            print(f"DEBUG: Could not resolve mic device: {e}")
        return None

    def start_audio_stream(self):
        """Start the audio input stream on the configured microphone."""
        self.stop_audio_stream()
        mic_device = self.get_mic_device_index()
        try:
            self.audio_stream = sd.InputStream(
                samplerate=16000,
                channels=1,
                device=mic_device,
                callback=self.audio_callback
            )
            self.audio_stream.start()
            print(f"DEBUG: Audio stream started (device={mic_device}).")
        except Exception as e:
            print(f"ERROR: Failed to start audio stream: {e}")
            self.audio_stream = None

    def stop_audio_stream(self):
        """Stop the active audio input stream."""
        if self.audio_stream:
            try:
                self.audio_stream.stop()
                self.audio_stream.close()
            except Exception as e:
                print(f"DEBUG: Error stopping audio stream: {e}")
            finally:
                self.audio_stream = None

    def restart_audio_stream(self):
        """Restart the audio stream (e.g. after microphone setting change)."""
        print("DEBUG: Restarting audio stream for microphone change.")
        self.start_audio_stream()

    def _start_llama_server(self, model_path):
        server_exe = os.path.join(BIN_DIR, "llama-server.exe")
        print(f"Starting standalone engine: {server_exe}")
        
        cmd = [
            server_exe,
            "-m", model_path,
            "--n-gpu-layers", "99",
            "--port", str(LLAMA_SERVER_PORT),
            "--host", "127.0.0.1"
        ]
        
        self.llama_process = subprocess.Popen(
            cmd,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        
        # Wait for server to be ready
        retries = 30
        while retries > 0:
            try:
                resp = requests.get(f"http://127.0.0.1:{LLAMA_SERVER_PORT}/health", timeout=2)
                if resp.status_code == 200:
                    print("Standalone engine is ready.")
                    return
            except Exception as e:
                pass
            time.sleep(1)
            retries -= 1
        print("Error: Standalone engine failed to start.")

    def ensure_local_gemma_running(self):
        if self.llama_process and self.llama_process.poll() is None:
            return
        
        print(f"Downloading/Loading GGUF model ({GGUF_FILE})...")
        gguf_local = os.path.join(DATA_DIR, "models", "gemma4", GGUF_FILE)
        if os.path.exists(gguf_local):
            print(f"DEBUG: Using local GGUF model at {gguf_local}")
            model_path = gguf_local
        else:
            print("Downloading GGUF model from Hugging Face...")
            model_path = hf_hub_download(repo_id=GGUF_REPO, filename=GGUF_FILE)
        
        self._start_llama_server(model_path)

    def _load_models(self):
        try:
            w_size = self.settings.get("whisperModel", "base")
            print(f"Loading Whisper model ({w_size})...")
            whisper_local = os.path.join(DATA_DIR, "models", f"whisper-{w_size}")
            
            # Explicit CPU threading optimization for faster-whisper on CPU
            cpu_threads = None
            if DEVICE == "cpu":
                import multiprocessing
                cpu_threads = multiprocessing.cpu_count()
                print(f"DEBUG: Optimizing CPU threads for Whisper (using {cpu_threads} cores)")
                
            if os.path.exists(whisper_local):
                print(f"DEBUG: Using local Whisper model at {whisper_local}")
                self.whisper_model = WhisperModel(whisper_local, device=DEVICE, compute_type=COMPUTE_TYPE, cpu_threads=cpu_threads)
            else:
                self.whisper_model = WhisperModel(w_size, device=DEVICE, compute_type=COMPUTE_TYPE, cpu_threads=cpu_threads)
            
            # Only start local Llama server if llmMode is local
            if self.settings.get("llmMode", "local") == "local":
                self.ensure_local_gemma_running()
            else:
                print("AI Engine: Gemini Cloud API mode selected. Skipping local Gemma startup.")
            print("Models loaded successfully.")
        except Exception as e:
            print(f"FATAL: Failed to load models: {e}")
            traceback.print_exc()
        finally:
            self.models_ready.set()

    def _play_sound(self, name):
        if not self.settings.get("dictationSounds", True):
            return
        try:
            # Force absolute, normalized path
            sound_path = os.path.normpath(os.path.join(DATA_DIR, "assets", f"{name}.wav"))
            
            if os.path.exists(sound_path):
                # SND_FILENAME | SND_ASYNC | SND_NODEFAULT to avoid windows sounds fallback
                winsound.PlaySound(sound_path, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            else:
                # Debug output if missing
                print(f"DEBUG: MISSING SOUND FILE -> {sound_path}")
        except Exception as e:
            print(f"DEBUG: Sound Playback Error: {e}")

    def _set_system_mute(self, mute: bool):
        if not self.settings.get("muteMusic", False):
            return
        
        pythoncom.CoInitialize()
        try:
            sessions = AudioUtilities.GetAllSessions()
            current_pid = os.getpid()
            
            if mute:
                self.original_session_states = {}
                for session in sessions:
                    interface = session.SimpleAudioVolume
                    if interface:
                        # SKIP muting our own process so we can still hear our audio cues!
                        if session.Process and session.Process.pid == current_pid:
                            continue
                        
                        self.original_session_states[session.ProcessId] = interface.GetMute()
                        interface.SetMute(1, None)
            else:
                for session in sessions:
                    interface = session.SimpleAudioVolume
                    if interface and hasattr(self, "original_session_states"):
                        restore_state = self.original_session_states.get(session.ProcessId, 0)
                        interface.SetMute(restore_state, None)
        except Exception as e:
            print(f"DEBUG: Session Audio Control Error: {type(e).__name__}: {e}")
        finally:
            pythoncom.CoUninitialize()

    def start_recording(self):
        with self.state_lock:
            if self.recording:
                return
            self.recording = True
            self.current_audio = []
        
        # Run sound play and system mute in a separate thread to ensure 0ms starting delay!
        def play_and_mute():
            self._play_sound("start")
            time.sleep(0.5)
            self._set_system_mute(True)
        threading.Thread(target=play_and_mute, daemon=True).start()
        
        print("Recording started...")
        notify_status("recording")
    
    def stop_recording(self):
        try:
            with self.state_lock:
                if not self.recording:
                    return
                self.recording = False
            self._set_system_mute(False)
            
            # Audible confirmation that the 'listening' phase is over
            winsound.Beep(600, 100) 
            
            print("Recording stopped. Processing...")
            notify_status("processing")
            
            # Offload heavy process_audio to background thread immediately!
            def process_async():
                try:
                    self.process_audio()
                except Exception as ex:
                    print(f"Async processing error: {ex}")
                    notify_status("idle")
            threading.Thread(target=process_async, daemon=True).start()
        except Exception:
            traceback.print_exc()
            notify_status("idle")
            self._play_sound("error")

    def audio_callback(self, indata, frames, time, status):
        with self.state_lock:
            if self.recording:
                self.current_audio.append(indata.copy())

    def _get_active_app_context(self):
        try:
            import win32gui
            import win32process
            import psutil
            
            hwnd = win32gui.GetForegroundWindow()
            if not hwnd:
                return "General", "Unknown"
            
            title = win32gui.GetWindowText(hwnd) or ""
            
            try:
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                proc = psutil.Process(pid)
                app_name = proc.name().lower()
            except Exception as pe:
                print(f"DEBUG: Could not resolve process name: {pe}")
                app_name = ""
            
            print(f"DEBUG: Active Window -> Process: '{app_name}', Title: '{title}'")
            
            title_lower = title.lower()
            
            # Helper: check if any token in title_lower matches a keyword set.
            # Splits on common delimiters to avoid substring false positives.
            title_tokens = set(re.split(r"[\s\-_.|()[\]{}]+", title_lower))
            
            coding_procs = {"code.exe", "devenv.exe", "pycharm64.exe", "pycharm.exe", "idea64.exe", "idea.exe", "webstorm64.exe", "webstorm.exe", "vscodium.exe", "cursor.exe", "sublime_text.exe", "atom.exe"}
            messaging_procs = {"slack.exe", "discord.exe", "teams.exe", "whatsapp.exe", "telegram.exe", "signal.exe", "messenger.exe"}
            email_procs = {"outlook.exe", "thunderbird.exe", "mail.exe", "mailspring.exe"}
            
            coding_title = {"vscode", "visual studio", "pycharm", "intellij", "webstorm", "github", "gitlab", "bitbucket", "stackoverflow", "code:", "replit", "codesandbox"}
            messaging_title = {"slack", "discord", "teams", "whatsapp", "telegram", "signal", "messenger"}
            email_title = {"gmail", "outlook", "thunderbird", "mail", " proton mail"}
            
            # 1. Coding contexts
            if app_name in coding_procs or title_tokens & coding_title:
                return "Coding", title
                
            # 2. Messaging contexts
            if app_name in messaging_procs or title_tokens & messaging_title:
                return "Messaging", title
                
            # 3. Email contexts
            if app_name in email_procs or title_tokens & email_title:
                return "Email", title
                
            # 4. Fallback scans on browser titles
            browser_procs = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
            if app_name in browser_procs:
                if title_tokens & email_title:
                    return "Email", title
                if title_tokens & coding_title:
                    return "Coding", title
                    
            return "General", title
        except Exception as e:
            print(f"DEBUG: Active App Recognition Error: {e}")
            return "General", ""

    def process_audio(self):
        final_text = None
        try:
            # Wait for model loading to complete (with timeout) before processing
            if not self.models_ready.wait(timeout=60):
                print("DEBUG: Models not ready in time.")
                self._play_sound("error")
                notify_status("idle")
                return None
            
            if self.whisper_model is None:
                print("DEBUG: Whisper model failed to load.")
                self._play_sound("error")
                notify_status("idle")
                return None
            
            if not self.current_audio:
                print("DEBUG: No audio data collected.")
                self._play_sound("error")
                notify_status("idle")
                return None

            audio_data = np.concatenate(self.current_audio, axis=0).flatten()
            duration = len(audio_data) / 16000
            
            if duration < 0.3:
                print("DEBUG: Recording too short.")
                self._play_sound("error")
                notify_status("idle")
                return None
            
            task_val = "translate" if self.settings.get("translateMode", False) else "transcribe"
            print(f"Transcribing (Whisper Task: {task_val})...")
            segments, info = self.whisper_model.transcribe(audio_data, beam_size=5, task=task_val)
            text = " ".join([segment.text for segment in segments]).strip()
            
            if not text:
                print("DEBUG: No speech detected.")
                self._play_sound("error")
                notify_status("idle")
                return None
                
            print(f"Raw text: {text}")
            
            # 1. Apply Snippets first
            text = self.apply_snippets(text)
            
            # 2. Extract any voice-triggered style commands
            text, voice_command, style_override = self.extract_voice_command(text)
            
            # 3. AI Polishing & Dictionary enforcement
            final_text = self.polish_text(text, command=voice_command, style_override=style_override)
            
            if not final_text:
                final_text = text
                
            print(f"Final text: {final_text}")
            
            # Save to history
            self._save_to_history(text, final_text, duration)
            notify_result(final_text)
            
            # Output handling with Clipboard Protection
            old_clipboard = pyperclip.paste()
            
            try:
                if self.settings.get("outputMode") == "clipboard":
                    pyperclip.copy(final_text)
                    self._play_sound("success")
                else:
                    # Fast-Paste Mode
                    pyperclip.copy(final_text)
                    keyboard_controller = keyboard.Controller()
                    time.sleep(0.1)
                    
                    with keyboard_controller.pressed(keyboard.Key.ctrl):
                        keyboard_controller.press('v')
                        keyboard_controller.release('v')
                    
                    self._play_sound("success")
                    time.sleep(0.3)
                    pyperclip.copy(old_clipboard)
            except Exception as e:
                print(f"DEBUG: Output/Restore Error: {e}")
                keyboard_controller = keyboard.Controller()
                keyboard_controller.type(final_text + " ")
                self._play_sound("success")
                
        except Exception:
            traceback.print_exc()
            self._play_sound("error")
        finally:
            notify_status("idle")
            
        return final_text

    def extract_voice_command(self, text):
        lower_text = text.lower().strip()
        command = None
        style_override = None
        
        # Look for trigger phrases at the end of the text
        if lower_text.endswith("make it formal"):
            style_override = "Formal"
            text = text[:lower_text.rfind("make it formal")].strip()
        elif lower_text.endswith("make it casual"):
            style_override = "Casual"
            text = text[:lower_text.rfind("make it casual")].strip()
        elif lower_text.endswith("summarize this") or lower_text.endswith("summarise this"):
            command = "Summarize the following text clearly and concisely."
            text = text[:lower_text.rfind("summar")].strip()
        elif lower_text.endswith("make it a bulleted list") or lower_text.endswith("make bullet points"):
            command = "Convert the following text into a clean, well-formatted bulleted list."
            text = text[:lower_text.rfind("make")].strip()
            
        return text, command, style_override

    def apply_snippets(self, text):
        # Sort snippets by trigger length (longest first) to prevent partial matches eating long ones
        sorted_snippets = sorted(self.snippets, key=lambda x: len(x.get("trigger", "")), reverse=True)
        
        for snip in sorted_snippets:
            trigger = snip.get("trigger", "").lower().strip()
            content = snip.get("content", "")
            if not trigger: continue
            
            # 1. Try Exact Match First
            if trigger in text.lower():
                print(f"DEBUG: Exact Snippet Trigger: '{trigger}' -> '{content}'")
                # Use a replacement function so regex back-references in content are not interpreted.
                text = re.sub(re.escape(trigger), lambda m: content, text, flags=re.IGNORECASE)
                continue
            
            # 2. Try Fuzzy Match for the whole phrase (e.g. "type my email adress" vs "type my email address")
            # We split by likely phrase boundaries (periods, commas, or just the whole thing)
            if trigger.count(" ") > 0: # Only for multi-word commands
                words = text.split()
                trigger_word_count = len(trigger.split())
                
                # Slide through the words to find a fuzzy match of the same length
                for i in range(len(words) - trigger_word_count + 1):
                    window = " ".join(words[i:i+trigger_word_count]).lower().strip(string.punctuation)
                    ratio = difflib.SequenceMatcher(None, trigger, window).ratio()
                    if ratio > 0.85: # High threshold for snippets to prevent accidental triggers
                        print(f"DEBUG: Fuzzy Snippet Trigger ({int(ratio*100)}%): '{window}' -> '{content}'")
                        # Replace the specific window in the original text
                        original_window = " ".join(words[i:i+trigger_word_count])
                        text = text.replace(original_window, content)
                        break
        return text

    def polish_text(self, text, command=None, style_override=None):
        # Create dictionary context
        dict_context = ""
        if self.dictionary:
            if isinstance(self.dictionary, dict):
                terms = "\n".join([f"- '{k}' should always be '{v}'" for k, v in self.dictionary.items()])
                dict_context = f"SPECIFIC CORRECTIONS:\n{terms}\n"
            else:
                terms = ", ".join(self.dictionary)
                dict_context = f"DICTIONARY (ALWAYS USE THESE SPELLINGS): {terms}\n"

        style = style_override if style_override else self.settings.get("style", "Professional")
        
        # Smart Context Style Override
        smart_context_enabled = self.settings.get("smartContext", True)
        detected_context = "General"
        active_title = ""
        
        if smart_context_enabled and not style_override and not command:
            detected_context, active_title = self._get_active_app_context()
            print(f"DEBUG: Smart Context Active Window -> Context: {detected_context}")
            
            if detected_context == "Coding":
                style = "Technical"
                print(f"DEBUG: Applying Style: Technical (Smart Override - Coding App focused)")
            elif detected_context == "Messaging":
                style = "Casual"
                print(f"DEBUG: Applying Style: Casual (Smart Override - Messaging App focused)")
            elif detected_context == "Email":
                style = "Professional"
                print(f"DEBUG: Applying Style: Professional (Smart Override - Email App focused)")
                
        print(f"DEBUG: Applying Style: {style} (Override: {style_override})")
        
        style_instructions = {
            "Professional": (
                "You are an expert, high-precision dictation copyeditor. Polish the user's spoken transcription to be clear, "
                "grammatically correct, and professional. Strictly preserve the original words, meaning, and intent. "
                "Do NOT paraphrase heavily or rewrite the text from scratch. Output ONLY the polished text."
            ),
            "Casual": (
                "You are an expert, high-precision dictation copyeditor. Polish the user's spoken transcription to be natural "
                "and relaxed, like a friendly conversation. Strictly preserve the original words, meaning, and intent. "
                "Do NOT paraphrase heavily or rewrite the text from scratch. Output ONLY the polished text."
            ),
            "Technical": (
                "You are an expert, high-precision dictation copyeditor. Polish the user's spoken transcription to be grammatically "
                "precise and clear. Keep all code variables and technical terms exactly as spoken. "
                "Strictly preserve the original words, meaning, and intent. Do NOT paraphrase heavily or rewrite the text from scratch. "
                "Output ONLY the polished text."
            )
        }
        base_instruction = style_instructions.get(style, style_instructions["Professional"])
        
        # Inject Vibe Coding Context
        vibe_instructions = ""
        vibe_vars = self.settings.get("vibeVariables", False)
        vibe_tagging = self.settings.get("vibeFileTagging", True)
        
        # Enforce Vibe Coding dynamically for Coding Context
        if smart_context_enabled and detected_context == "Coding":
            vibe_vars = True
            vibe_tagging = True
            print("DEBUG: Enforcing Vibe Variables & File Tagging (Smart Override - Coding App focused)")
            
        if vibe_vars:
            vibe_instructions += " PRESERVE CODE VARIABLES: Keep exact camelCase, snake_case, PascalCase, and CAPITALIZED words. Do not change their case or alter them."
        if vibe_tagging:
            vibe_instructions += " FILE TAGGING: Wrap all filenames, directories, and code extensions in backticks (e.g. `index.html`, `App.tsx`)."

        system_msg = (
            f"{base_instruction}\n"
            f"{vibe_instructions}\n"
            "STRICT CONSTRAINTS:\n"
            "- Fix spelling, punctuation, capitalization, and minor grammatical errors.\n"
            "- Do NOT paraphrase, do NOT rewrite from scratch, and do NOT truncate or omit any spoken words.\n"
            "- If the text is a question, do NOT answer it; only polish the grammar of the question itself.\n"
            "- Do NOT include introductory text, explanations, conversational remarks, or markdown code blocks.\n"
            "- Output ONLY the polished transcription."
        )
        
        if command:
            system_msg = f"You are an AI assistant. {command} Output ONLY the requested result and nothing else. DO NOT answer questions or engage in chat."

        if self.dictionary:
            system_msg += f"\nIMPORTANT DICTIONARY: You must use these exact spellings:\n{dict_context}"

        llm_mode = self.settings.get("llmMode", "local")
        api_key = self.settings.get("geminiApiKey", "").strip()
        raw_content = None
        
        if llm_mode == "gemini" and api_key:
            print(f"DEBUG: Using cloud model Gemini 3.5 Flash via API")
            try:
                url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent"
                headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
                payload = {
                    "contents": [{"parts": [{"text": text.strip()}]}],
                    "systemInstruction": {"parts": [{"text": system_msg}]},
                    "generationConfig": {
                        "temperature": 0.0,
                        "maxOutputTokens": 256
                    }
                }
                response = self.http_session.post(url, headers=headers, json=payload, timeout=6)
                if response.status_code == 200:
                    resp_json = response.json()
                    raw_content = resp_json['candidates'][0]['content']['parts'][0]['text']
                    print(f"DEBUG: Gemini API Response: '{raw_content}'")
                else:
                    print(f"ERROR: Gemini API returned status {response.status_code}: {response.text}")
                    raise Exception(f"Gemini API Error: {response.text}")
            except Exception as e:
                print(f"Gemini API polishing error, falling back to Local Gemma: {e}")
                # Seamless fallback to local! We'll start local server if not running
                self.ensure_local_gemma_running()
                llm_mode = "local" # Force fallback below

        if llm_mode == "local" or not api_key:
            prompt = (
                f"<start_of_turn>user\n{system_msg}\n\n"
                f"TEXT: \"{text.strip()}\"<end_of_turn>\n"
                f"<start_of_turn>model\n"
            )
            
            try:
                # Ensure the local server is running
                self.ensure_local_gemma_running()
                
                response = self.http_session.post(
                    f"http://127.0.0.1:{LLAMA_SERVER_PORT}/completion",
                    json={
                        "prompt": prompt,
                        "n_predict": 256,
                        "stop": ["<end_of_turn>", "###", "</start_of_turn>", "<eos>", "INPUT:", "USER:"],
                        "temperature": 0.0,
                        "top_p": 0.95
                    },
                    timeout=10
                )
                if response.status_code != 200:
                    print(f"ERROR: Local Llama returned status {response.status_code}: {response.text}")
                    raise Exception(f"Local Llama Error: {response.text}")
                raw_content = response.json().get('content')
            except Exception as e:
                print(f"Local Llama polishing error: {e}")
                return text.strip()

        if not raw_content:
            return text.strip()
            
        try:
            # SANITY CHECK: If the AI loops (e.g. "model model model...") 
            # or returns something 5x longer than input, discard it.
            if len(raw_content) > len(text) * 5 or "model" in raw_content[:10].lower():
                print(f"DEBUG: Rejected Hallucination: '{raw_content[:50]}...'")
                return text.strip()

            print(f"DEBUG: LLM Response: '{raw_content}'")
            
            # Remove whitespace and stray quotation marks
            polished = raw_content.strip().strip('"').strip("'")
            
            # Final safety strip for any stray tags
            for tag in ["<end_of_turn>", "</start_of_turn>", "<eos>", "<bos>"]:
                polished = polished.replace(tag, "")
            
            # FALLBACK: If AI is empty, use raw text
            final_result = polished.strip() if polished.strip() else text.strip()
            
            # THE SAFETY NET: Manually force dictionary spellings (with Fuzzy Logic)
            if self.dictionary:
                # First, try exact replacements
                for wrong, right in self.dictionary.items():
                    pattern = re.compile(re.escape(wrong), re.IGNORECASE)
                    final_result = pattern.sub(right, final_result)
                
                # Second, look for fuzzy matches for remaining words
                words = final_result.split()
                new_words = []
                dictionary_keys = list(self.dictionary.keys())
                
                for word in words:
                    clean_word = word.strip(string.punctuation).lower()
                    # Find if this word is "close enough" (80% match) to any known 'wrong' word
                    matches = difflib.get_close_matches(clean_word, dictionary_keys, n=1, cutoff=0.8)
                    if matches:
                        match = matches[0]
                        replacement = self.dictionary[match]
                        # Preserve leading/trailing punctuation, replace the inner alphabetic slice
                        leading = word[:len(word) - len(word.lstrip(string.punctuation))]
                        trailing = word[len(word.rstrip(string.punctuation)):]
                        new_words.append(leading + replacement + trailing)
                    else:
                        new_words.append(word)
                final_result = " ".join(new_words)
            
            return final_result
        except Exception as e:
            print(f"Polishing post-processing error: {e}")
            return text

    def learn_from_correction(self, history_id, new_text):
        # Find the old entry
        old_entry = next((h for h in self.history if h["id"] == history_id), None)
        if not old_entry: return
        
        old_text = old_entry["polished"]
        old_words = old_text.split()
        new_words = new_text.split()
        
        import string
        import difflib
        
        if isinstance(self.dictionary, list): 
            self.dictionary = {} # Convert old list style to dict
            
        # Use difflib to find the exact changed phrases (handles multi-word mismatch)
        matcher = difflib.SequenceMatcher(None, [w.lower() for w in old_words], [w.lower() for w in new_words])
        
        # Only learn if Auto-Add is ON
        if self.settings.get("autoAddDictionary", False):
            for tag, i1, i2, j1, j2 in matcher.get_opcodes():
                if tag == 'replace':
                    wrong_phrase = " ".join(old_words[i1:i2]).strip(string.punctuation).lower()
                    right_phrase = " ".join(new_words[j1:j2]).strip(string.punctuation)
                    
                    if len(wrong_phrase) > 2 and len(right_phrase) > 2:
                        print(f"DEBUG: Auto-Learning Map: '{wrong_phrase}' -> '{right_phrase}'")
                        self.dictionary[wrong_phrase] = right_phrase

            print(f"DEBUG: Target phrases added to memory.")
            self.update_dictionary(self.dictionary)
        
        notify_history_and_data()

        # Update history with the user's manual correction
        old_entry["polished"] = new_text
        self._save_data(HISTORY_FILE, self.history)
        notify_history_and_data()

    def _load_data(self, file_path):
        default = {} if "dictionary.json" in file_path else []
        if os.path.exists(file_path):
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # Migrating old lists to new dicts if needed
                    if "dictionary.json" in file_path and isinstance(data, list):
                        return {item.lower(): item for item in data}
                    return data
            except Exception as e:
                print(f"ERROR: Failed to load {file_path}: {e}. Backing up and returning default.")
                try:
                    backup_path = file_path + ".backup"
                    if os.path.exists(file_path):
                        import shutil
                        shutil.copy2(file_path, backup_path)
                except Exception:
                    pass
                return default
        return default

    def _save_data(self, file_path, data):
        try:
            tmp_path = file_path + ".tmp"
            with open(tmp_path, 'w', encoding='utf-8') as f:
                json.dump(data, f)
            os.replace(tmp_path, file_path)
        except Exception as e:
            print(f"ERROR: Failed to save {file_path}: {e}")

    def update_dictionary(self, new_dict):
        print(f"DEBUG: Syncing Dictionary ({len(new_dict)} items)")
        self.dictionary = new_dict
        self._save_data(DICT_FILE, self.dictionary)

    def update_snippets(self, new_snips):
        print(f"DEBUG: Syncing Snippets ({len(new_snips)} items)")
        self.snippets = new_snips
        self._save_data(SNIP_FILE, self.snippets)

    def update_settings(self, new_settings):
        old_mode = self.settings.get("llmMode", "local")
        new_mode = new_settings.get("llmMode", "local")
        
        old_w_model = self.settings.get("whisperModel", "base")
        new_w_model = new_settings.get("whisperModel", "base")
        
        old_hotkey = self.settings.get("hotkey", "alt+f8")
        new_hotkey = new_settings.get("hotkey", "alt+f8")
        
        print(f"DEBUG: Syncing Settings")
        self.settings = new_settings
        self._save_data(SETTINGS_FILE, self.settings)
        
        if old_mode != new_mode:
            print(f"AI Engine Mode Change: {old_mode} -> {new_mode}")
            if new_mode == "gemini":
                # Terminate local Gemma server to free RAM/VRAM
                if self.llama_process:
                    print("Terminating local Gemma engine to free up system memory...")
                    self._terminate_process(self.llama_process, "llama-server")
                    self.llama_process = None
            elif new_mode == "local":
                # Start local Gemma in a background thread to prevent UI lockup
                print("Starting local Gemma engine...")
                threading.Thread(target=self.ensure_local_gemma_running, daemon=True).start()
                
        if old_w_model != new_w_model:
            print(f"AI Engine: Reloading Whisper model to {new_w_model}...")
            threading.Thread(target=self._load_models, daemon=True).start()
        
        if old_hotkey != new_hotkey:
            update_hotkey(new_hotkey)

    def get_audio_devices(self):
        try:
            devices = sd.query_devices()
            return [d['name'] for d in devices if d['max_input_channels'] > 0]
        except:
            return ["Default"]

    def reset_app(self):
        print("DEBUG: Executing Factory Reset")
        for f in [HISTORY_FILE, DICT_FILE, SNIP_FILE, SCRATCHPAD_FILE]:
            if os.path.exists(f):
                os.remove(f)
        self.history = []
        self.dictionary = {}
        self.snippets = []
        self.notes = []
        notify_history_and_data()

    def update_notes(self, new_notes):
        print(f"DEBUG: Syncing Scratchpad ({len(new_notes)} drafts)")
        self.notes = new_notes
        self._save_data(SCRATCHPAD_FILE, self.notes)

    def _save_to_history(self, raw, polished, duration):
        self._history_id_counter += 1
        entry = {
            "id": self._history_id_counter,
            "timestamp": datetime.datetime.now().isoformat(),
            "raw": raw,
            "polished": polished,
            "duration": duration
        }
        self.history.insert(0, entry)
        self.history = self.history[:50]
        self._save_data(HISTORY_FILE, self.history)
        print(f"DEBUG: Saved to history. Total entries: {len(self.history)}")
        # Force immediate broadcast
        notify_history_and_data()

    def _terminate_process(self, proc, name="process"):
        if not proc:
            return
        try:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                print(f"DEBUG: {name} did not terminate in time, forcing kill.")
                proc.kill()
                proc.wait(timeout=3)
        except Exception as e:
            print(f"DEBUG: Error terminating {name}: {e}")

    def cleanup(self):
        print("Cleaning up...")
        self._terminate_process(self.llama_process, "llama-server")
        self._terminate_process(self.overlay_process, "overlay")
        self._set_system_mute(False)

engine = DictationEngine()

main_loop = None

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global main_loop
    main_loop = asyncio.get_running_loop()
    await websocket.accept()
    active_connections.append(websocket)
    
    # Send initial data immediately
    await websocket.send_text(json.dumps({"type": "history", "data": engine.history}))
    await websocket.send_text(json.dumps({"type": "dictionary", "data": engine.dictionary}))
    await websocket.send_text(json.dumps({"type": "snippets", "data": engine.snippets}))
    await websocket.send_text(json.dumps({"type": "settings", "data": engine.settings}))
    await websocket.send_text(json.dumps({"type": "notes", "data": engine.notes}))
    await websocket.send_text(json.dumps({"type": "audio_devices", "data": engine.get_audio_devices()}))

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            if message["type"] == "update_dict":
                engine.update_dictionary(message["data"])
            elif message["type"] == "update_snips":
                engine.update_snippets(message["data"])
            elif message["type"] == "update_settings":
                engine.update_settings(message["data"])
            elif message["type"] == "update_notes":
                engine.update_notes(message["data"])
            elif message["type"] == "reset_app":
                asyncio.create_task(asyncio.to_thread(engine.reset_app))
            elif message["type"] == "start_recording":
                engine.start_recording()
            elif message["type"] == "stop_recording":
                engine.stop_recording()
            elif message["type"] == "correction":
                asyncio.create_task(asyncio.to_thread(engine.learn_from_correction, message["id"], message["text"]))
    except:
        if websocket in active_connections:
            active_connections.remove(websocket)

async def broadcast(data):
    message = json.dumps(data)
    for connection in active_connections:
        try:
            await connection.send_text(message)
        except:
            if connection in active_connections:
                active_connections.remove(connection)

def notify_status(status_val):
    if main_loop:
        main_loop.call_soon_threadsafe(
            lambda: asyncio.create_task(broadcast({"type": "status", "value": status_val}))
        )

def notify_history_and_data():
    if main_loop:
        main_loop.call_soon_threadsafe(
            lambda: asyncio.create_task(broadcast({"type": "history", "data": engine.history}))
        )
        main_loop.call_soon_threadsafe(
            lambda: asyncio.create_task(broadcast({"type": "dictionary", "data": engine.dictionary}))
        )
        main_loop.call_soon_threadsafe(
            lambda: asyncio.create_task(broadcast({"type": "settings", "data": engine.settings}))
        )
        main_loop.call_soon_threadsafe(
            lambda: asyncio.create_task(broadcast({"type": "notes", "data": engine.notes}))
        )

def notify_result(text):
    if main_loop:
        main_loop.call_soon_threadsafe(
            lambda: asyncio.create_task(broadcast({"type": "result", "text": text}))
        )

def parse_hotkey(hotkey_str):
    """Parse a hotkey string like 'alt+f8' or 'ctrl+shift' into a set of pynput Keys."""
    parts = [p.strip().lower() for p in hotkey_str.split('+') if p.strip()]
    keys = set()
    for part in parts:
        # Map common aliases
        if part in ('ctrl', 'control'):
            keys.add(keyboard.Key.ctrl_l)
        elif part in ('alt'):
            keys.add(keyboard.Key.alt_l)
        elif part in ('shift'):
            keys.add(keyboard.Key.shift_l)
        elif part in ('cmd', 'command', 'win', 'windows'):
            keys.add(keyboard.Key.cmd_l)
        elif hasattr(keyboard.Key, part):
            keys.add(getattr(keyboard.Key, part))
        else:
            # Single character key
            keys.add(keyboard.KeyCode.from_char(part))
    return keys if keys else {keyboard.Key.ctrl_l, keyboard.Key.shift_l}

current_keys = set()
hotkey = parse_hotkey(engine.settings.get("hotkey", "alt+f8"))

def update_hotkey(new_hotkey_str):
    global hotkey
    hotkey = parse_hotkey(new_hotkey_str)
    print(f"DEBUG: Hotkey updated to {new_hotkey_str}")

def on_press(key):
    global current_keys
    try:
        if key in hotkey:
            current_keys.add(key)
            if all(k in current_keys for k in hotkey):
                if not engine.recording:
                    engine.start_recording()
    except:
        pass

def on_release(key):
    global current_keys
    try:
        if key in current_keys:
            if all(k in current_keys for k in hotkey):
                engine.stop_recording()
                # Typing is now handled reliably by process_audio inside the engine thread
                # This prevents duplicate typing or threading crashes
            current_keys.remove(key)
    except:
        pass

def run_hotkey_listener():
    with keyboard.Listener(on_press=on_press, on_release=on_release) as listener:
        listener.join()

def open_dashboard():
    """Open the web dashboard using the user's preferred browser setting."""
    mode = engine.settings.get("autoOpenBrowser", "edge_app")
    if mode == "none":
        return
    url = "http://localhost:8000"
    if mode == "edge_app" and os.name == 'nt':
        try:
            subprocess.Popen(['start', 'msedge', f'--app={url}'], shell=True)
            return
        except Exception as e:
            print(f"DEBUG: Could not open Edge app mode: {e}")
    # Fallback to system default browser
    try:
        webbrowser.open(url)
    except Exception as e:
        print(f"DEBUG: Could not open browser: {e}")

def create_tray_icon():
    def on_exit(icon, item):
        engine.cleanup()
        icon.stop()
        os._exit(0)

    def on_open(icon, item):
        open_dashboard()

    # Create a Premium Multi-Petal Flower Icon
    image = Image.new('RGBA', (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    
    # Draw petals
    center = (32, 32)
    petal_len = 22
    for angle in range(0, 360, 45):
        import math
        rad = math.radians(angle)
        ex = center[0] + math.cos(rad) * petal_len
        ey = center[1] + math.sin(rad) * petal_len
        d.line([center, (ex, ey)], fill=(0,0,0,255), width=8)
    
    d.ellipse((20, 20, 44, 44), fill=(0,0,0,255))
    d.ellipse((26, 26, 38, 38), fill=(255, 255, 255, 255))
    
    menu = pystray.Menu(
        pystray.MenuItem('Open Dashboard', on_open),
        pystray.MenuItem('Exit', on_exit)
    )
    
    icon = pystray.Icon("ShoutIt", image, "ShoutIt Free Flow", menu)
    icon.run()

if os.path.exists(DIST_DIR):
    app.mount("/", SafeStaticFiles(directory=DIST_DIR, html=True), name="static")

if __name__ == "__main__":
    import atexit
    atexit.register(engine.cleanup)
    
    threading.Thread(target=run_hotkey_listener, daemon=True).start()
    threading.Thread(target=create_tray_icon, daemon=True).start()
    
    # Cleanup any old orphaned overlays
    for proc in psutil.process_iter(['name', 'cmdline']):
        try:
            cmdline = str(proc.info['cmdline'])
            if 'overlay.py' in cmdline or '--overlay' in cmdline:
                # Ensure we don't kill our own running process
                if proc.pid != os.getpid():
                    proc.terminate()
        except: pass

    # Launch the floating overlay
    if IS_FROZEN:
        # Launch another instance of this compiled exe with the --overlay argument
        engine.overlay_process = subprocess.Popen([sys.executable, "--overlay"], creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        overlay_script = os.path.join(current_dir, "overlay.py")
        engine.overlay_process = subprocess.Popen([sys.executable, overlay_script], creationflags=subprocess.CREATE_NO_WINDOW)
    
    engine.start_audio_stream()
    try:
        print(f"Starting server on http://localhost:8000")
        
        # Auto-open the UI in "App Mode" (borderless window)
        def delayed_open_browser():
            time.sleep(3) # Give server a moment to warm up
            open_dashboard()
        
        threading.Thread(target=delayed_open_browser, daemon=True).start()
        
        uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
    finally:
        engine.stop_audio_stream()
