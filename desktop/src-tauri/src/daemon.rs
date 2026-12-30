use std::io::{Read, Write};
use std::net::{SocketAddr, TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

pub const DEFAULT_PORT: u16 = 8765;
pub const FALLBACK_PORT: u16 = 18765;

/// Checks whether an A.I.M. MD FastAPI daemon is already serving on `127.0.0.1:<port>`.
pub fn probe_aim_md_daemon(port: u16, timeout: Duration) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    let Ok(mut stream) = TcpStream::connect_timeout(&addr, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));

    let req = format!(
        "GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n"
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
        && parsed.get("active_vault_id").is_some()
}

pub fn choose_daemon_port(preferred: u16) -> u16 {
    if probe_aim_md_daemon(preferred, Duration::from_millis(250)) {
        return preferred;
    }
    if TcpListener::bind(("127.0.0.1", preferred)).is_ok() {
        return preferred;
    }
    if probe_aim_md_daemon(FALLBACK_PORT, Duration::from_millis(250)) {
        return FALLBACK_PORT;
    }
    if TcpListener::bind(("127.0.0.1", FALLBACK_PORT)).is_ok() {
        return FALLBACK_PORT;
    }
    TcpListener::bind(("127.0.0.1", 0))
        .and_then(|sock| sock.local_addr())
        .map(|a| a.port())
        .unwrap_or(FALLBACK_PORT)
}

pub fn locate_repo_root(start_dir: &Path) -> Option<PathBuf> {
    let mut current = Some(start_dir);
    while let Some(dir) = current {
        if dir.join("backend").join("aim_md").join("main.py").is_file() {
            return Some(dir.to_path_buf());
        }
        current = dir.parent();
    }
    None
}

pub fn resolve_python_executable(repo_root: &Path) -> PathBuf {
    let candidates = [
        repo_root.join("joshua_os").join("venv").join("Scripts").join("python.exe"),
        repo_root.join("..").join("..").join("joshua_os").join("venv").join("Scripts").join("python.exe"),
        repo_root.join("joshua_os").join("venv").join("bin").join("python3"),
        repo_root.join("..").join("..").join("joshua_os").join("venv").join("bin").join("python3"),
        repo_root.join(".venv").join("Scripts").join("python.exe"),
        repo_root.join(".venv").join("bin").join("python3"),
    ];
    for cand in candidates {
        if cand.is_file() {
            return cand;
        }
    }
    if cfg!(windows) {
        PathBuf::from("python")
    } else {
        PathBuf::from("python3")
    }
}

pub struct ManagedDaemon {
    pub port: u16,
    child: Option<Child>,
}

impl ManagedDaemon {
    pub fn ensure_running() -> Self {
        let preferred = std::env::var("AIM_MD_PORT")
            .ok()
            .and_then(|s| s.parse::<u16>().ok())
            .unwrap_or(DEFAULT_PORT);

        let port = choose_daemon_port(preferred);
        if probe_aim_md_daemon(port, Duration::from_millis(250)) {
            return Self { port, child: None };
        }

        let exe_dir = std::env::current_exe()
            .ok()
            .and_then(|p| p.parent().map(|d| d.to_path_buf()));
        let cwd = std::env::current_dir().ok();

        let repo_root = cwd
            .as_deref()
            .and_then(locate_repo_root)
            .or_else(|| exe_dir.as_deref().and_then(locate_repo_root));

        let Some(root) = repo_root else {
            return Self { port, child: None };
        };

        let python_bin = resolve_python_executable(&root);
        let backend_dir = root.join("backend");

        let mut cmd = Command::new(python_bin);
        cmd.current_dir(&backend_dir)
            .env("PYTHONUTF8", "1")
            .env("PYTHONPATH", &backend_dir)
            .args([
                "-m",
                "aim_md.cli",
                "serve",
                "--host",
                "127.0.0.1",
                "--port",
                &port.to_string(),
            ])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());

        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x08000000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        let child = cmd.spawn().ok();
        if child.is_some() {
            let deadline = Instant::now() + Duration::from_secs(8);
            while Instant::now() < deadline {
                if probe_aim_md_daemon(port, Duration::from_millis(250)) {
                    break;
                }
                std::thread::sleep(Duration::from_millis(120));
            }
        }

        Self { port, child }
    }

    pub fn shutdown(&mut self) {
        if let Some(mut child) = self.child.take() {
            let _ = child.kill();
            let _ = child.wait();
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
    fn test_validate_health_http_response_accepts_valid_aim_md_payload() {
        let valid = "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n\r\n{\"status\":\"ok\",\"version\":\"0.2.0\",\"active_vault_id\":\"demo\"}";
        assert!(validate_health_http_response(valid));

        let foreign_service = "HTTP/1.1 200 OK\r\n\r\n{\"status\":\"ok\"}";
        assert!(!validate_health_http_response(foreign_service));

        let error_resp = "HTTP/1.1 500 Internal Server Error\r\n\r\n{}";
        assert!(!validate_health_http_response(error_resp));
    }

    #[test]
    fn test_locate_repo_root_finds_workspace_backend() {
        let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
        let found = locate_repo_root(&manifest_dir).expect("should locate repo root above desktop/src-tauri");
        assert!(found.join("backend").join("aim_md").join("main.py").is_file());
    }
}
