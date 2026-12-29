# A.I.M. MD Desktop (`desktop/`) — Tauri v2 Native Shell

Thin native Windows / Linux desktop wrapper (`~10 MB` footprint vs Electron's `200+ MB`) around the A.I.M. MD React + CodeMirror 6 Emerald Matrix bundle (`../frontend/dist`).

## How It Works
1. On launch, `src-tauri/src/daemon.rs` probes `http://127.0.0.1:8765/api/health` (or `AIM_MD_PORT` / fallback `18765`).
2. If an `aim-md` FastAPI local vault daemon is already running, the native window attaches immediately.
3. Otherwise, `ManagedDaemon::ensure_running()` spawns the local Python `app.cli serve` daemon silently in the background (`CREATE_NO_WINDOW` on Windows) and shuts it down cleanly when the desktop window closes.

## Build & Verify
```powershell
# 1. Build the frontend bundle first
cd ..\frontend
npm run build

# 2. Run Rust unit tests & compile Tauri v2 desktop binary
cd ..\desktop\src-tauri
cargo test
cargo build --release
```
