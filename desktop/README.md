# A.I.M. MD Desktop (`desktop/`) — Tauri v2 Native Shell

Thin native Windows, Linux, and macOS desktop wrapper (`~10 MB` footprint vs Electron's `200+ MB`) around the A.I.M. MD React + CodeMirror 6 Emerald Matrix bundle (`../frontend/dist`).

## Architecture & Process Lifecycle
1. **Embedded `frontendDist` WebView (`tauri://localhost`):** The native window stays on Tauri's embedded `frontend/dist` bundle with strict CSP rather than redirecting onto raw HTTP. Before React boots, `main.rs` injects `window.__AIM_MD_DAEMON_URL__`, a per-session 256-bit `window.__AIM_MD_TOKEN__`, and `window.__AIM_MD_DAEMON_STATUS__` (including captured `stderr` ring-buffer diagnostics if startup ever fails).
2. **Service-Verified `HTTP/1.0` Health Handshake:** `daemon.rs` probes `/api/health` over `HTTP/1.0` and verifies `"service": "aim-md"` + `"status": "ok"` so foreign processes on `:8765` are never mistaken for A.I.M. MD.
3. **3-Tier Daemon Resolution:**
   - **Standalone Sidecar (`aim-md-daemon`):** Frozen PyInstaller binary staged via `python desktop/scripts/build_sidecar.py` (zero host Python installation required).
   - **Bundled `backend/aim_md` Resources:** Packaged automatically via `tauri.conf.json` `bundle.resources`.
   - **Dev Checkout Fallback:** Walks upward via `locate_repo_root()` during local development.
4. **Zero Orphan Daemons:** On Windows, spawned daemon trees are bound to a Win32 Job Object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (plus `taskkill /F /T` fallback) so `venv` launcher shims never leave orphaned `python.exe` processes behind on exit or crash; on Unix, daemons run in a dedicated process group (`-pgid`).

## Build & Verify
```bash
# 1. Optional: freeze standalone PyInstaller sidecar binary (for zero-Python installer bundles)
python desktop/scripts/build_sidecar.py

# 2. Run Rust unit tests (health identity, stderr ring buffer, & child-tree termination)
cargo test --manifest-path desktop/src-tauri/Cargo.toml

# 3. Build native Tauri v2 desktop application (automatically builds ../frontend first)
cd desktop
npm install
npx tauri build
```
