use serde::Serialize;
use std::collections::VecDeque;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStderr, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub const DEFAULT_PORT: u16 = 8765;
pub const FALLBACK_PORT: u16 = 18765;
pub const MAX_STDERR_LINES: usize = 80;

#[derive(Debug, Clone, Serialize)]
pub struct DaemonStatusSnapshot {
    pub healthy: bool,
    pub port: u16,
    pub base_url: String,
    pub mode: String,
    pub error: Option<String>,
    pub stderr: Vec<String>,
}

/// Checks whether an A.I.M. MD FastAPI daemon is serving on `127.0.0.1:<port>`
/// using `HTTP/1.0` to avoid chunked transfer-encoding body framing ambiguities.
pub fn probe_aim_md_daemon(port: u16, timeout: Duration) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));

    let req = format!(
        "GET /api/health HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }

    let mut buf = String::new();
    if stream.read_to_string(&mut buf).is_err() {
        return false;
    }
    validate_health_http_response(&buf)
}

/// Verifies that an existing `aim-md` daemon accepts our session Bearer token.
pub fn probe_aim_md_authenticated(port: u16, token: &str, timeout: Duration) -> bool {
    if token.len() < 16 || !probe_aim_md_daemon(port, timeout) {
        return false;
    }
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));

    let req = format!(
        "GET /api/vaults HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nAuthorization: Bearer {token}\r\nConnection: close\r\n\r\n"
    );
    if stream.write_all(req.as_bytes()).is_err() {
        return false;
    }
    let mut buf = String::new();
    if stream.read_to_string(&mut buf).is_err() {
        return false;
    }
    buf.starts_with("HTTP/1.1 200") || buf.starts_with("HTTP/1.0 200")
}

pub fn validate_health_http_response(raw_http: &str) -> bool {
    let Some((headers, body)) = raw_http.split_once("\r\n\r\n") else {
        return false;
    };
    if !headers.starts_with("HTTP/1.1 200") && !headers.starts_with("HTTP/1.0 200") {
        return false;
    }
    let Ok(parsed) = serde_json::from_str::<serde_json::Value>(body.trim()) else {
        return false;
    };
    parsed.get("status").and_then(|v| v.as_str()) == Some("ok")
        && parsed.get("service").and_then(|v| v.as_str()) == Some("aim-md")
        && parsed.get("active_vault_id").is_some()
}

/// Returns `true` only if NOTHING (including WSL2 `wslrelay` localhost forwarding)
/// is already accepting TCP connections on `127.0.0.1:<port>` AND the OS allows binding it.
pub fn is_local_port_free(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    if TcpStream::connect_timeout(&addr, Duration::from_millis(80)).is_ok() {
        return false;
    }
    TcpListener::bind(("127.0.0.1", port)).is_ok()
}

pub fn choose_free_local_port(preferred: u16) -> u16 {
    if is_local_port_free(preferred) {
        return preferred;
    }
    if is_local_port_free(FALLBACK_PORT) {
        return FALLBACK_PORT;
    }
    TcpListener::bind(("127.0.0.1", 0))
        .and_then(|sock| sock.local_addr())
        .map(|a| a.port())
        .unwrap_or(FALLBACK_PORT)
}

pub fn generate_session_token() -> String {
    let mut raw = [0u8; 32];
    if fill_os_random(&mut raw) {
        return hex_encode(&raw);
    }
    // High-entropy fallback if OS CSPRNG call ever fails
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    let pid = std::process::id() as u128;
    let addr_entropy = (&raw as *const _ as usize) as u128;
    let mut state = nanos ^ (pid << 32) ^ (addr_entropy << 64) ^ 0x9E37_79B9_7F4A_7C15_u128;
    for chunk in raw.chunks_exact_mut(8) {
        state = state
            .wrapping_mul(0xBF58_476D_1CE4_E5B9_u128)
            .wrapping_add(0x94D0_49BB_1331_11EB_u128);
        let word = ((state >> 64) as u64) ^ (state as u64);
        chunk.copy_from_slice(&word.to_le_bytes());
    }
    hex_encode(&raw)
}

fn hex_encode(bytes: &[u8]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0F) as usize] as char);
    }
    out
}

#[cfg(windows)]
fn fill_os_random(buf: &mut [u8]) -> bool {
    #[link(name = "bcrypt")]
    extern "system" {
        fn BCryptGenRandom(
            h_algorithm: *mut core::ffi::c_void,
            pb_buffer: *mut u8,
            cb_buffer: u32,
            dw_flags: u32,
        ) -> i32;
    }
    const BCRYPT_USE_SYSTEM_PREFERRED_RNG: u32 = 0x0000_0002;
    let status = unsafe {
        BCryptGenRandom(
            std::ptr::null_mut(),
            buf.as_mut_ptr(),
            buf.len() as u32,
            BCRYPT_USE_SYSTEM_PREFERRED_RNG,
        )
    };
    status == 0
}

#[cfg(not(windows))]
fn fill_os_random(buf: &mut [u8]) -> bool {
    std::fs::File::open("/dev/urandom")
        .and_then(|mut f| f.read_exact(buf))
        .is_ok()
}

pub fn locate_repo_root(start_dir: &Path) -> Option<PathBuf> {
    let mut current = Some(start_dir);
    while let Some(dir) = current {
        // Require `backend/pyproject.toml` alongside `backend/aim_md/main.py` so Tauri's copied
        // `target/release/backend/aim_md` resource folder is never mistaken for the repo root.
        if dir.join("backend").join("pyproject.toml").is_file()
            && dir.join("backend").join("aim_md").join("main.py").is_file()
        {
            return Some(dir.to_path_buf());
        }
        current = dir.parent();
    }
    None
}

pub fn resolve_python_executable(search_root: &Path) -> PathBuf {
    if let Ok(explicit) = std::env::var("AIM_MD_PYTHON") {
        let p = PathBuf::from(explicit.trim());
        if p.is_file() {
            return p;
        }
    }

    // Walk all ancestor directories of `search_root` (and `current_dir`) so launching from
    // `desktop/src-tauri/target/release/aim-md-desktop.exe` (4 levels deep) finds `.venv` or `joshua_os/venv`.
    let cwd = std::env::current_dir().ok();
    let mut roots: Vec<&Path> = Vec::new();
    roots.extend(search_root.ancestors());
    if let Some(ref c) = cwd {
        for anc in c.ancestors() {
            if !roots.contains(&anc) {
                roots.push(anc);
            }
        }
    }

    for dir in roots {
        let candidates = [
            dir.join(".venv").join("Scripts").join("python.exe"),
            dir.join(".venv").join("bin").join("python3"),
            dir.join("joshua_os").join("venv").join("Scripts").join("python.exe"),
            dir.join("joshua_os").join("venv").join("bin").join("python3"),
        ];
        for cand in candidates {
            if cand.is_file() {
                return cand;
            }
        }
    }

    if let Some(home) = std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME")) {
        let home_dir = PathBuf::from(home);
        let global_candidates = [
            home_dir.join(".aim").join("engine").join("venv").join("Scripts").join("python.exe"),
            home_dir.join(".aim").join("engine").join("venv").join("bin").join("python3"),
            home_dir.join(".aim").join("venv").join("Scripts").join("python.exe"),
            home_dir.join(".aim").join("venv").join("bin").join("python3"),
        ];
        for cand in global_candidates {
            if cand.is_file() {
                return cand;
            }
        }
    }

    if cfg!(windows) {
        PathBuf::from("python")
    } else {
        PathBuf::from("python3")
    }
}

#[derive(Debug, Clone)]
pub enum LaunchStrategy {
    Sidecar { binary: PathBuf },
    BundledResources { python_bin: PathBuf, backend_dir: PathBuf },
    DevCheckout { python_bin: PathBuf, backend_dir: PathBuf },
}

impl LaunchStrategy {
    pub fn mode_label(&self) -> &'static str {
        match self {
            LaunchStrategy::Sidecar { .. } => "sidecar",
            LaunchStrategy::BundledResources { .. } => "bundled-resources",
            LaunchStrategy::DevCheckout { .. } => "dev-checkout",
        }
    }
}

pub fn resolve_launch_strategy(exe_dir: Option<&Path>, cwd: Option<&Path>) -> Option<LaunchStrategy> {
    if let Ok(explicit_bin) = std::env::var("AIM_MD_SIDECAR_BIN") {
        let p = PathBuf::from(explicit_bin.trim());
        if p.is_file() {
            return Some(LaunchStrategy::Sidecar { binary: p });
        }
    }

    let sidecar_name = if cfg!(windows) {
        "aim-md-daemon.exe"
    } else {
        "aim-md-daemon"
    };

    if let Some(ed) = exe_dir {
        let direct_sidecar = ed.join(sidecar_name);
        if direct_sidecar.is_file() {
            return Some(LaunchStrategy::Sidecar {
                binary: direct_sidecar,
            });
        }
        let bin_subdir = ed.join("binaries").join(sidecar_name);
        if bin_subdir.is_file() {
            return Some(LaunchStrategy::Sidecar { binary: bin_subdir });
        }
    }

    // Prefer live DevCheckout (or staged sidecar inside repo) when running inside a git checkout
    // (including `desktop/src-tauri/target/release/aim-md-desktop.exe`)
    if let Some(repo_root) = exe_dir
        .and_then(locate_repo_root)
        .or_else(|| cwd.and_then(locate_repo_root))
    {
        let staged_dev_sidecar = repo_root
            .join("desktop")
            .join("src-tauri")
            .join("binaries")
            .join(sidecar_name);
        if staged_dev_sidecar.is_file() {
            return Some(LaunchStrategy::Sidecar {
                binary: staged_dev_sidecar,
            });
        }

        let python_bin = resolve_python_executable(&repo_root);
        let backend_dir = repo_root.join("backend");
        return Some(LaunchStrategy::DevCheckout {
            python_bin,
            backend_dir,
        });
    }

    if let Some(ed) = exe_dir {
        // Check packaged Tauri v2 resource directories (Windows/Linux/macOS `.app/Contents/Resources`)
        let resource_candidates = [
            ed.join("backend"),
            ed.join("resources").join("backend"),
            ed.join("..").join("Resources").join("backend"),
            ed.join("..").join("lib").join("AIM MD").join("backend"),
        ];
        for backend_dir in resource_candidates {
            if backend_dir.join("aim_md").join("main.py").is_file() {
                let python_bin = resolve_python_executable(ed);
                return Some(LaunchStrategy::BundledResources {
                    python_bin,
                    backend_dir,
                });
            }
        }
    }

    None
}

pub fn spawn_stderr_collector(
    stderr: ChildStderr,
    buffer: Arc<Mutex<VecDeque<String>>>,
    secret_to_scrub: String,
    max_lines: usize,
) -> std::thread::JoinHandle<()> {
    std::thread::spawn(move || {
        let reader = BufReader::new(stderr);
        for line_res in reader.lines() {
            let Ok(mut line) = line_res else {
                break;
            };
            if !secret_to_scrub.is_empty() && line.contains(&secret_to_scrub) {
                line = line.replace(&secret_to_scrub, "[REDACTED]");
            }
            if line.len() > 512 {
                line.truncate(512);
                line.push('…');
            }
            if let Ok(mut guard) = buffer.lock() {
                if guard.len() >= max_lines {
                    guard.pop_front();
                }
                guard.push_back(line);
            }
        }
    })
}

#[cfg(windows)]
mod win_job {
    use core::ffi::c_void;
    use std::os::windows::io::AsRawHandle;
    use std::process::Child;

    type HANDLE = *mut c_void;
    type BOOL = i32;
    type DWORD = u32;

    const JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS: i32 = 9;
    const JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE: DWORD = 0x0000_2000;

    #[repr(C)]
    #[derive(Default)]
    struct JOBOBJECT_BASIC_LIMIT_INFORMATION {
        per_process_user_time_limit: i64,
        per_job_user_time_limit: i64,
        limit_flags: DWORD,
        minimum_working_set_size: usize,
        maximum_working_set_size: usize,
        active_process_limit: DWORD,
        affinity: usize,
        priority_class: DWORD,
        scheduling_class: DWORD,
    }

    #[repr(C)]
    #[derive(Default)]
    struct IO_COUNTERS {
        read_operation_count: u64,
        write_operation_count: u64,
        other_operation_count: u64,
        read_transfer_count: u64,
        write_transfer_count: u64,
        other_transfer_count: u64,
    }

    #[repr(C)]
    #[derive(Default)]
    struct JOBOBJECT_EXTENDED_LIMIT_INFORMATION {
        basic_limit_information: JOBOBJECT_BASIC_LIMIT_INFORMATION,
        io_info: IO_COUNTERS,
        process_memory_limit: usize,
        job_memory_limit: usize,
        peak_process_memory_used: usize,
        peak_job_memory_used: usize,
    }

    #[link(name = "kernel32")]
    extern "system" {
        fn CreateJobObjectW(lp_job_attributes: *const c_void, lp_name: *const u16) -> HANDLE;
        fn SetInformationJobObject(
            h_job: HANDLE,
            job_object_information_class: i32,
            lp_job_object_information: *const c_void,
            cb_job_object_information_length: DWORD,
        ) -> BOOL;
        fn AssignProcessToJobObject(h_job: HANDLE, h_process: HANDLE) -> BOOL;
        fn CloseHandle(h_object: HANDLE) -> BOOL;
    }

    pub struct WinJobHandle(HANDLE);

    // Win32 Job Object kernel handles are thread-safe across threads.
    unsafe impl Send for WinJobHandle {}

    impl WinJobHandle {
        pub fn bind_child(child: &Child) -> Option<Self> {
            unsafe {
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job.is_null() {
                    return None;
                }
                let mut info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
                info.basic_limit_information.limit_flags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let ok = SetInformationJobObject(
                    job,
                    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
                    (&info as *const JOBOBJECT_EXTENDED_LIMIT_INFORMATION).cast(),
                    std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as DWORD,
                );
                if ok == 0 {
                    CloseHandle(job);
                    return None;
                }
                let assigned = AssignProcessToJobObject(job, child.as_raw_handle() as HANDLE);
                if assigned == 0 {
                    CloseHandle(job);
                    return None;
                }
                Some(Self(job))
            }
        }
    }

    impl Drop for WinJobHandle {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe {
                    CloseHandle(self.0);
                }
                self.0 = std::ptr::null_mut();
            }
        }
    }
}

pub struct ManagedDaemon {
    pub port: u16,
    pub api_token: String,
    pub healthy: bool,
    pub mode: String,
    pub startup_error: Option<String>,
    stderr_lines: Arc<Mutex<VecDeque<String>>>,
    child: Option<Child>,
    #[cfg(windows)]
    job_handle: Option<win_job::WinJobHandle>,
}

impl ManagedDaemon {
    pub fn ensure_running() -> Self {
        let preferred = std::env::var("AIM_MD_PORT")
            .ok()
            .and_then(|s| s.parse::<u16>().ok())
            .unwrap_or(DEFAULT_PORT);

        let env_token = std::env::var("AIM_MD_API_TOKEN")
            .ok()
            .map(|t| t.trim().to_string())
            .filter(|t| t.len() >= 16);

        // Reuse an already-running daemon ONLY when we possess a verified valid token for it
        if let Some(ref tok) = env_token {
            if probe_aim_md_authenticated(preferred, tok, Duration::from_millis(300)) {
                return Self {
                    port: preferred,
                    api_token: tok.clone(),
                    healthy: true,
                    mode: "attached".to_string(),
                    startup_error: None,
                    stderr_lines: Arc::new(Mutex::new(VecDeque::new())),
                    child: None,
                    #[cfg(windows)]
                    job_handle: None,
                };
            }
        }

        let api_token = env_token.unwrap_or_else(generate_session_token);
        let port = choose_free_local_port(preferred);
        let stderr_lines = Arc::new(Mutex::new(VecDeque::new()));

        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(|d| d.to_path_buf()));
        let cwd = std::env::current_dir().ok();

        let Some(strategy) = resolve_launch_strategy(exe_dir.as_deref(), cwd.as_deref()) else {
            return Self {
                port,
                api_token,
                healthy: false,
                mode: "failed".to_string(),
                startup_error: Some(
                    "Unable to locate bundled aim-md-daemon sidecar or backend/aim_md package resources."
                        .to_string(),
                ),
                stderr_lines,
                child: None,
                #[cfg(windows)]
                job_handle: None,
            };
        };

        let mode = strategy.mode_label().to_string();
        let mut cmd = match &strategy {
            LaunchStrategy::Sidecar { binary } => {
                let mut c = Command::new(binary);
                c.args(["serve", "--host", "127.0.0.1", "--port", &port.to_string()]);
                c
            }
            LaunchStrategy::BundledResources {
                python_bin,
                backend_dir,
            }
            | LaunchStrategy::DevCheckout {
                python_bin,
                backend_dir,
            } => {
                let mut c = Command::new(python_bin);
                c.current_dir(backend_dir)
                    .env("PYTHONPATH", backend_dir)
                    .args([
                        "-m",
                        "aim_md.cli",
                        "serve",
                        "--host",
                        "127.0.0.1",
                        "--port",
                        &port.to_string(),
                    ]);
                c
            }
        };

        cmd.env("PYTHONUTF8", "1")
            .env("AIM_MD_API_TOKEN", &api_token)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::piped());

        Self::configure_platform_command(&mut cmd);

        match cmd.spawn() {
            Ok(mut child) => {
                #[cfg(windows)]
                let job_handle = win_job::WinJobHandle::bind_child(&child);

                if let Some(stderr) = child.stderr.take() {
                    let _ = spawn_stderr_collector(
                        stderr,
                        Arc::clone(&stderr_lines),
                        api_token.clone(),
                        MAX_STDERR_LINES,
                    );
                }

                let mut healthy = false;
                let mut startup_error = None;
                let deadline = Instant::now() + Duration::from_secs(10);
                while Instant::now() < deadline {
                    if probe_aim_md_daemon(port, Duration::from_millis(250)) {
                        healthy = true;
                        break;
                    }
                    if let Ok(Some(status)) = child.try_wait() {
                        startup_error = Some(format!(
                            "A.I.M. MD daemon exited prematurely during startup ({status})."
                        ));
                        break;
                    }
                    std::thread::sleep(Duration::from_millis(120));
                }

                if !healthy && startup_error.is_none() {
                    startup_error = Some(format!(
                        "Timed out waiting for A.I.M. MD daemon health check on 127.0.0.1:{port}."
                    ));
                }

                Self {
                    port,
                    api_token,
                    healthy,
                    mode,
                    startup_error,
                    stderr_lines,
                    child: Some(child),
                    #[cfg(windows)]
                    job_handle,
                }
            }
            Err(err) => Self {
                port,
                api_token,
                healthy: false,
                mode: "failed".to_string(),
                startup_error: Some(format!("Failed to launch A.I.M. MD daemon process: {err}")),
                stderr_lines,
                child: None,
                #[cfg(windows)]
                job_handle: None,
            },
        }
    }

    #[cfg(test)]
    pub fn wrap_child_for_test(mut child: Child, port: u16, token: String) -> Self {
        #[cfg(windows)]
        let job_handle = win_job::WinJobHandle::bind_child(&child);

        let stderr_lines = Arc::new(Mutex::new(VecDeque::new()));
        if let Some(stderr) = child.stderr.take() {
            let _ = spawn_stderr_collector(
                stderr,
                Arc::clone(&stderr_lines),
                token.clone(),
                MAX_STDERR_LINES,
            );
        }

        Self {
            port,
            api_token: token,
            healthy: true,
            mode: "test".to_string(),
            startup_error: None,
            stderr_lines,
            child: Some(child),
            #[cfg(windows)]
            job_handle,
        }
    }

    pub fn configure_platform_command(cmd: &mut Command) {
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            cmd.process_group(0);
        }
    }

    pub fn stderr_snapshot(&self) -> Vec<String> {
        self.stderr_lines
            .lock()
            .map(|g| g.iter().cloned().collect())
            .unwrap_or_default()
    }

    pub fn status_snapshot(&self) -> DaemonStatusSnapshot {
        DaemonStatusSnapshot {
            healthy: self.healthy,
            port: self.port,
            base_url: format!("http://127.0.0.1:{}", self.port),
            mode: self.mode.clone(),
            error: self.startup_error.clone(),
            stderr: self.stderr_snapshot(),
        }
    }

    pub fn build_webview_init_script(&self) -> String {
        let base_url = format!("http://127.0.0.1:{}", self.port);
        let url_json = serde_json::to_string(&base_url).unwrap_or_else(|_| "\"\"".to_string());
        let tok_json =
            serde_json::to_string(&self.api_token).unwrap_or_else(|_| "\"\"".to_string());
        let status_json =
            serde_json::to_string(&self.status_snapshot()).unwrap_or_else(|_| "null".to_string());
        format!(
            "window.__AIM_MD_DAEMON_URL__ = {url_json};\n\
             window.__AIM_MD_TOKEN__ = {tok_json};\n\
             window.__AIM_MD_DAEMON_STATUS__ = {status_json};\n"
        )
    }

    pub fn shutdown(&mut self) {
        if let Some(mut child) = self.child.take() {
            let pid = child.id();

            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                const CREATE_NO_WINDOW: u32 = 0x0800_0000;
                // Run `taskkill /F /T` FIRST while parent PID still anchors the descendant tree,
                // covering any grandchild spawned in the microsecond window before Job assignment.
                let _ = Command::new("taskkill")
                    .args(["/F", "/T", "/PID", &pid.to_string()])
                    .creation_flags(CREATE_NO_WINDOW)
                    .stdin(Stdio::null())
                    .stdout(Stdio::null())
                    .stderr(Stdio::null())
                    .status();
            }

            #[cfg(unix)]
            {
                extern "C" {
                    fn kill(pid: i32, sig: i32) -> i32;
                }
                const SIGTERM: i32 = 15;
                const SIGKILL: i32 = 9;
                // Terminate the entire process group (-pgid) created by process_group(0)
                if pid > 0 && pid <= i32::MAX as u32 {
                    let pgid = -(pid as i32);
                    unsafe {
                        let _ = kill(pgid, SIGTERM);
                        std::thread::sleep(Duration::from_millis(40));
                        let _ = kill(pgid, SIGKILL);
                    }
                }
            }

            #[cfg(windows)]
            {
                // Also close the Win32 Job Object handle (JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
                self.job_handle.take();
            }

            let _ = child.kill();
            let _ = child.wait();
        } else {
            #[cfg(windows)]
            {
                self.job_handle.take();
            }
        }
    }
}

impl Drop for ManagedDaemon {
    fn drop(&mut self) {
        self.shutdown();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_validate_health_http_response_enforces_aim_md_service_identity() {
        let valid_http10 = "HTTP/1.0 200 OK\r\nContent-Type: application/json\r\n\r\n{\"status\":\"ok\",\"service\":\"aim-md\",\"version\":\"0.4.0\",\"active_vault_id\":\"demo\"}";
        assert!(validate_health_http_response(valid_http10));

        let valid_null_vault = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{\"status\":\"ok\",\"service\":\"aim-md\",\"version\":\"0.4.0\",\"active_vault_id\":null}";
        assert!(validate_health_http_response(valid_null_vault));

        // Reject foreign :8765 services even if they return status=="ok" and active_vault_id!
        let missing_service_field =
            "HTTP/1.1 200 OK\r\n\r\n{\"status\":\"ok\",\"active_vault_id\":\"demo\"}";
        assert!(!validate_health_http_response(missing_service_field));

        let wrong_service_field = "HTTP/1.0 200 OK\r\n\r\n{\"status\":\"ok\",\"service\":\"foreign-daemon\",\"active_vault_id\":\"demo\"}";
        assert!(!validate_health_http_response(wrong_service_field));

        let error_resp = "HTTP/1.0 500 Internal Server Error\r\n\r\n{}";
        assert!(!validate_health_http_response(error_resp));
    }

    #[test]
    fn test_choose_free_local_port_skips_occupied_or_wsl_forwarded_listener() {
        let listener = TcpListener::bind(("127.0.0.1", 0)).expect("bind ephemeral listener");
        let busy_port = listener.local_addr().expect("local addr").port();
        assert!(!is_local_port_free(busy_port));
        let chosen = choose_free_local_port(busy_port);
        assert_ne!(chosen, busy_port);
    }

    #[test]
    fn test_locate_repo_root_and_launch_strategy_resolution() {
        let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let found = locate_repo_root(&manifest_dir)
            .expect("should locate repo root above desktop/src-tauri");
        assert!(found.join("backend").join("aim_md").join("main.py").is_file());

        let strat = resolve_launch_strategy(None, Some(&manifest_dir))
            .expect("should resolve DevCheckout or staged Sidecar strategy");
        assert!(matches!(
            strat,
            LaunchStrategy::DevCheckout { .. } | LaunchStrategy::Sidecar { .. }
        ));

        // Hermetic sandbox test: simulate running 4 levels deep inside `desktop/src-tauri/target/release`
        // with a decoy `target/release/backend/aim_md/main.py` resource copy AND a root `.venv`.
        let unique = format!(
            "aim-md-tauri-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos())
                .unwrap_or(0)
        );
        let sandbox_root = std::env::temp_dir().join(unique);
        let sandbox_backend_pkg = sandbox_root.join("backend").join("aim_md");
        let sandbox_target_release = sandbox_root
            .join("desktop")
            .join("src-tauri")
            .join("target")
            .join("release");
        let decoy_resource_pkg = sandbox_target_release.join("backend").join("aim_md");
        let expected_venv_py = if cfg!(windows) {
            sandbox_root.join(".venv").join("Scripts").join("python.exe")
        } else {
            sandbox_root.join(".venv").join("bin").join("python3")
        };

        std::fs::create_dir_all(&sandbox_backend_pkg).expect("create sandbox backend");
        std::fs::create_dir_all(&decoy_resource_pkg).expect("create decoy resource backend");
        std::fs::create_dir_all(expected_venv_py.parent().expect("venv parent"))
            .expect("create sandbox venv dir");
        std::fs::write(
            sandbox_root.join("backend").join("pyproject.toml"),
            "[project]\nname = \"aim-md\"\n",
        )
        .expect("write pyproject.toml");
        std::fs::write(sandbox_backend_pkg.join("main.py"), "# root main\n")
            .expect("write root main.py");
        std::fs::write(decoy_resource_pkg.join("main.py"), "# decoy resource copy\n")
            .expect("write decoy main.py");
        std::fs::write(&expected_venv_py, b"").expect("write mock venv python");

        let found_from_target = locate_repo_root(&sandbox_target_release)
            .expect("locate_repo_root must walk past target/release/backend decoy copy");
        assert_eq!(found_from_target, sandbox_root);
        let py_from_target = resolve_python_executable(&sandbox_target_release);
        assert_eq!(py_from_target, expected_venv_py);

        let _ = std::fs::remove_dir_all(&sandbox_root);
    }

    #[test]
    fn test_stderr_ring_buffer_captures_bounded_lines_and_scrubs_token() {
        let secret = "secret-session-token-1234567890abcdef".to_string();
        let buffer = Arc::new(Mutex::new(VecDeque::new()));

        let mut cmd = if cfg!(windows) {
            let mut c = Command::new("cmd");
            c.args([
                "/C",
                "echo line1>&2 & echo token=secret-session-token-1234567890abcdef>&2 & echo line3>&2 & echo line4>&2",
            ]);
            c
        } else {
            let mut c = Command::new("sh");
            c.args([
                "-c",
                "printf 'line1\\ntoken=secret-session-token-1234567890abcdef\\nline3\\nline4\\n' >&2",
            ]);
            c
        };
        cmd.stderr(Stdio::piped()).stdout(Stdio::null());

        let mut child = cmd.spawn().expect("spawn stderr emitter");
        let stderr = child.stderr.take().expect("piped stderr");
        let handle = spawn_stderr_collector(stderr, Arc::clone(&buffer), secret.clone(), 3);
        let _ = child.wait();
        let _ = handle.join();

        let lines: Vec<String> = buffer.lock().unwrap().iter().cloned().collect();
        // Bounded to max_lines == 3 (oldest line1 evicted) and secret token scrubbed!
        assert_eq!(lines.len(), 3);
        assert!(lines[0].contains("token=[REDACTED]"));
        assert!(!lines.iter().any(|l| l.contains(&secret)));
    }

    #[cfg(windows)]
    fn is_pid_alive(pid: u32) -> bool {
        use core::ffi::c_void;
        #[link(name = "kernel32")]
        extern "system" {
            fn OpenProcess(desired_access: u32, inherit_handle: i32, process_id: u32) -> *mut c_void;
            fn GetExitCodeProcess(h_process: *mut c_void, lp_exit_code: *mut u32) -> i32;
            fn CloseHandle(h_object: *mut c_void) -> i32;
        }
        const PROCESS_QUERY_LIMITED_INFORMATION: u32 = 0x1000;
        const STILL_ACTIVE: u32 = 259;

        unsafe {
            let handle = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid);
            if handle.is_null() {
                return false;
            }
            let mut exit_code: u32 = 0;
            let ok = GetExitCodeProcess(handle, &mut exit_code);
            CloseHandle(handle);
            ok != 0 && exit_code == STILL_ACTIVE
        }
    }

    #[cfg(not(windows))]
    fn is_pid_alive(pid: u32) -> bool {
        extern "C" {
            fn kill(pid: i32, sig: i32) -> i32;
        }
        if pid == 0 || pid > i32::MAX as u32 {
            return false;
        }
        let exists = unsafe { kill(pid as i32, 0) == 0 };
        if !exists {
            return false;
        }
        // On Linux containers without an immediate subreaper wait, a killed process may briefly sit in 'Z' (zombie)
        if let Ok(stat) = std::fs::read_to_string(format!("/proc/{pid}/stat")) {
            if let Some((_, after_comm)) = stat.rsplit_once(") ") {
                if after_comm.starts_with('Z') || after_comm.starts_with('X') {
                    return false;
                }
            }
        }
        true
    }

    #[test]
    fn test_managed_daemon_shutdown_terminates_grandchild_process_tree() {
        let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let root = locate_repo_root(&manifest_dir).expect("repo root");
        let py = resolve_python_executable(&root);

        // Parent Python spawns a grandchild Python sleeper (simulating venvlauncher.exe -> python.exe)
        let parent_script = concat!(
            "import subprocess, sys, time\n",
            "time.sleep(0.05)\n",
            "gc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n",
            "print(gc.pid, flush=True)\n",
            "time.sleep(30)\n"
        );

        let mut cmd = Command::new(&py);
        cmd.args(["-c", parent_script])
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        ManagedDaemon::configure_platform_command(&mut cmd);

        let mut child = cmd.spawn().expect("spawn parent python");
        let stdout = child.stdout.take().expect("piped stdout");
        let mut managed =
            ManagedDaemon::wrap_child_for_test(child, 18765, generate_session_token());

        let mut reader = BufReader::new(stdout);
        let mut pid_line = String::new();
        reader
            .read_line(&mut pid_line)
            .expect("read grandchild pid from stdout");
        let grandchild_pid: u32 = pid_line
            .trim()
            .parse()
            .expect("valid numeric grandchild PID");

        assert!(
            is_pid_alive(grandchild_pid),
            "grandchild process {grandchild_pid} should be alive before shutdown"
        );

        managed.shutdown();

        // Poll briefly for OS process-table reap after Job Object / PGID termination
        let deadline = Instant::now() + Duration::from_secs(3);
        while Instant::now() < deadline && is_pid_alive(grandchild_pid) {
            std::thread::sleep(Duration::from_millis(50));
        }

        assert!(
            !is_pid_alive(grandchild_pid),
            "grandchild process {grandchild_pid} must be terminated when ManagedDaemon shuts down"
        );
    }
}
