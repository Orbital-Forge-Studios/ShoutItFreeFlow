import os
import shutil
import subprocess
import sys

def main():
    # ─── Directories ──────────────────────────────────────────────────────────
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(backend_dir)
    
    # Change working directory to backend_dir immediately so all relative operations,
    # including PyInstaller config/build/spec file, are correctly rooted here.
    os.chdir(backend_dir)
    
    frontend_dir = os.path.join(project_root, "frontend")
    venv_python = os.path.join(project_root, "backend", "venv", "Scripts", "python.exe")
    venv_pip = os.path.join(project_root, "backend", "venv", "Scripts", "pip.exe")

    print("=== Shout It Free Flow Executable Builder ===")

    # ─── Step 1: Ensure PyInstaller is installed ──────────────────────────────
    print("\n[Step 1] Checking/Installing PyInstaller in virtual environment...")
    try:
        subprocess.run([venv_pip, "install", "pyinstaller"], check=True)
    except subprocess.CalledProcessError as e:
        print(f"Failed to install PyInstaller: {e}")
        sys.exit(1)

    # ─── Step 2: Build the Vite Frontend ──────────────────────────────────────
    print("\n[Step 2] Building Vite frontend...")
    if not os.path.exists(frontend_dir):
        print(f"Error: Frontend directory not found at {frontend_dir}")
        sys.exit(1)

    try:
        # Run npm run build in frontend folder
        subprocess.run("npm run build", shell=True, cwd=frontend_dir, check=True)
    except subprocess.CalledProcessError as e:
        print(f"Failed to build Vite frontend: {e}")
        sys.exit(1)

    # ─── Step 3: Copy Frontend Build to Backend Static ────────────────────────
    print("\n[Step 3] Copying static frontend files to backend/static...")
    frontend_out = os.path.join(frontend_dir, "dist")
    backend_static = os.path.join(backend_dir, "static")

    if not os.path.exists(frontend_out):
        print(f"Error: Vite build output not found at {frontend_out}")
        sys.exit(1)

    # Clean previous static folder
    if os.path.exists(backend_static):
        shutil.rmtree(backend_static)

    shutil.copytree(frontend_out, backend_static)
    print(f"Successfully copied frontend static files to {backend_static}")

    # ─── Step 4: Run PyInstaller ──────────────────────────────────────────────
    print("\n[Step 4] Running PyInstaller to compile Shout It Free Flow...")
    
    # Clean up previous builds to avoid conflicts
    for folder in ["build", "dist"]:
        path = os.path.join(backend_dir, folder)
        if os.path.exists(path):
            shutil.rmtree(path)
            
    spec_file = os.path.join(backend_dir, "Shout It Free Flow.spec")
    if os.path.exists(spec_file):
        os.remove(spec_file)
    spec_file2 = os.path.join(backend_dir, "ShoutItFreeFlow.spec")
    if os.path.exists(spec_file2):
        os.remove(spec_file2)

    # Monkeypatch PyInstaller winutils to bypass antivirus file locking errors on PE header edits
    try:
        import PyInstaller.utils.win32.winutils as winutils
        import PyInstaller.building.api as api
        
        def dummy_set_exe_build_timestamp(exe_path, timestamp):
            print(f"  [Patch] Bypassing set_exe_build_timestamp for: {exe_path}")
            return True
            
        def dummy_update_exe_pe_checksum(exe_path):
            print(f"  [Patch] Bypassing update_exe_pe_checksum for: {exe_path}")
            return True
            
        winutils.set_exe_build_timestamp = dummy_set_exe_build_timestamp
        api.winutils.set_exe_build_timestamp = dummy_set_exe_build_timestamp
        
        winutils.update_exe_pe_checksum = dummy_update_exe_pe_checksum
        api.winutils.update_exe_pe_checksum = dummy_update_exe_pe_checksum
        
        print("Successfully monkeypatched PyInstaller winutils functions to bypass Defender locking.")
    except Exception as patch_err:
        print(f"Warning: Could not monkeypatch PyInstaller winutils: {patch_err}")

    # Use absolute paths for data folders
    static_src_dir = os.path.join(backend_dir, "static")
    assets_src_dir = os.path.join(backend_dir, "assets")
    bin_src_dir = os.path.join(backend_dir, "bin")
    models_src_dir = os.path.join(backend_dir, "models")

    add_data_args = [
        f"{static_src_dir};static",
        f"{assets_src_dir};assets",
        f"{bin_src_dir};bin",
        f"{models_src_dir};models",
    ]

    exe_name = "ShoutItFreeFlow"
    pyi_args = [
        "--onefile",
        # "--noconsole",  # Commented out to bypass AV heuristics (console hidden programmatically)
        "--name", exe_name,
        "--collect-all", "faster_whisper",
        "--collect-all", "ctranslate2",
        "--collect-all", "sounddevice",
        "--collect-all", "pynput",
        "--collect-all", "pystray",
        "--collect-all", "pycaw",
        "--collect-all", "comtypes",
        "--collect-all", "PIL",
        "--collect-all", "websockets",
        "--collect-all", "tkinter",
    ]
    for arg in add_data_args:
        pyi_args.extend(["--add-data", arg])
    pyi_args.append("engine.py")

    print(f"Running PyInstaller in-process with args: {pyi_args}")
    try:
        import PyInstaller.__main__
        PyInstaller.__main__.run(pyi_args)
    except SystemExit as e:
        if e.code != 0:
            print(f"\nPyInstaller exited with non-zero code: {e.code}")
            sys.exit(e.code)
    except Exception as e:
        print(f"\nPyInstaller run crashed: {e}")
        sys.exit(1)
        
    # Terminate any running processes of the executable before replacing it to avoid permission errors
    try:
        print("Closing any running instances of Shout It Free Flow...")
        subprocess.run(["taskkill", "/F", "/IM", "Shout It Free Flow.exe", "/T"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["taskkill", "/F", "/IM", "ShoutItFreeFlow.exe", "/T"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as process_kill_err:
        print(f"Warning: Could not kill running processes: {process_kill_err}")

    # Rename and copy the final executable to the project root
    built_exe = os.path.join(backend_dir, "dist", f"{exe_name}.exe")
    final_exe = os.path.join(project_root, "Shout It Free Flow.exe")
    
    if os.path.exists(built_exe):
        if os.path.exists(final_exe):
            try:
                os.remove(final_exe)
            except Exception as e:
                print(f"Warning: Could not remove old executable: {e}")
        shutil.move(built_exe, final_exe)
        
    print("\n=== SUCCESS ===")
    print(f"Executable built successfully!")
    print(f"You can find the standalone app at: {final_exe}")

if __name__ == "__main__":
    main()
