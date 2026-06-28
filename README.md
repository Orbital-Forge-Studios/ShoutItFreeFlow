# ShoutIt Free Flow

A powerful, open-source, fully offline dictation and transcription engine powered by local AI models. ShoutIt Free Flow provides a private, zero-setup, and high-performance alternative to online voice-to-text tools.

---

## 🚀 Key Features

*   **100% Offline & Private:** No voice data ever leaves your computer.
*   **High-Parameter Local Models:**
    *   **Gemma 4B (E4B-it):** Pre-bundled for high-quality semantic formatting, editing, and reasoning.
    *   **Whisper Small:** Pre-bundled for professional-grade, high-accuracy dictation.
*   **Ghost Bar Overlay:** A sleek, minimal on-screen overlay (Ghost Bar) that lets you toggle recording, view current dictation status, and paste text dynamically.
*   **Zero-Setup GPU Acceleration:** Includes pre-bundled CUDA 12.4 binaries in `backend/bin` for out-of-the-box NVIDIA GPU acceleration.
*   **Windows Integration:** Automatic typing/pasting of dictations directly into active text fields, complete with sound cue indicators (`assets/start.wav`, `assets/success.wav`).

---

## 📂 Project Structure

```
├── backend/                  # Python FastAPI core, model loader, & speech engine
│   ├── assets/               # Sound cues (start, success, error)
│   ├── bin/                  # Pre-compiled external binaries (llama-server, CUDA DLLs)
│   ├── models/               # Offline model storage (Gemma-4B, Whisper-Small)
│   ├── build_exe.py          # PyInstaller compilation script
│   └── engine.py             # Dictation server engine
├── frontend/                 # React & Vite control dashboard
└── Install.cmd               # Dependency bootstrap script
```

---

## 🛠️ Quick Start (Installation & Run)

### 1. Requirements
*   **Operating System:** Windows 10/11
*   **NVIDIA GPU:** Required with at least **8GB VRAM** (e.g., RTX 3060/4060) for fast offline inference.
*   **Python:** Python 3.10+ (must be added to PATH).

### 2. Setup
1.  **Extract** this directory to a folder on your drive.
2.  Double-click **`Install.cmd`**. This automatically:
    *   Creates a Python virtual environment (`backend/venv/`).
    *   Upgrades pip and installs backend dependencies.
    *   Registers Windows pywin32 COM integration.
    *   Installs frontend dependencies (`npm install`).

### 3. Launching
*   Double-click **`Local_Whisper_Flow.cmd`**.
*   This starts the backend engine, launches the dashboard in your browser, and shows the Ghost Bar overlay on your screen.

---

## 🔧 Compiling the Standalone App

If you want to package the app into a single standalone `.exe`, run the build script:
```bash
.\build.bat
```
*Note: Due to the 4GB limits of single-file executables, heavy AI models and CUDA DLLs remain external in the `backend/` directory, while web static assets are compiled into the `.exe`.*

---

## ⚙️ Troubleshooting

*   **No Sound Cues:** Ensure "Dictation Sounds" is toggled **ON** in the settings. The engine implements a 0.5s audio cue buffer to prevent Windows from cutting off start/success sound clips.
*   **Port 8000/8080 Error:** Ensure no other local development server or application is using ports `8000` or `8080`.
*   **GPU Acceleration Not Working:** Verify your CUDA drivers are up to date and that you have a compatible NVIDIA graphics card.

---
*Created with ❤️ by Orbital Forge Studios*
