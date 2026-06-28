# ShoutIt Free Flow - Standalone Distribution (v2)

This package contains the fully stabilized "ShoutIt Free Flow" dictation engine, now pre-loaded with the high-parameter models for an out-of-the-box experience.

## What's in this Package?
- **Gemma 4 E4B (Effective 4B)**: Pre-bundled for much higher Reasoning and Instruction Following quality than the 2B model.
- **Whisper Small**: Pre-bundled for professional-grade transcription accuracy.
- **CUDA 12.4 Binaries**: Pre-bundled in `backend/bin` for zero-setup GPU acceleration.
- **Installer**: Refined `Install.cmd` that handles Python 3.13 bootstrap and DLL registration automatically.

## Quick Start (Fresh PC)
1.  **Extract** this folder to your drive.
2.  **Run `Install.cmd`**: This will set up the local Python "Island" (Virtual Environment) and link all the pre-bundled Windows and AI components.
3.  **Run `Local_Whisper_Flow.cmd`**: Launches the engine, the Ghost Bar overlay, and your Dashboard.

## Key Update: Offline Models
The core models (approx 6GB) are now located in `backend/models`. The application is configured to look here first. You do **not** need an internet connection to download model weights on the first run anymore.

## Troubleshooting
- **No Sound**: Ensure "Dictation Sounds" is ON in Settings. The app now uses a 0.5s delay to ensure cues aren't muted by the system.
- **Port 8000 Error**: If the app fails to start, ensure no other service is using port 8000 or 8080.
- **GPU Not Found**: This app requires an NVIDIA GPU with at least 8GB VRAM (e.g., RTX 3060/4060).

---
*Created by Orbital Forge Studios*
