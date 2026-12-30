#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod daemon;

use std::sync::Mutex;
use tauri::Manager;

#[tauri::command]
fn aim_md_daemon_status(
    state: tauri::State<'_, Mutex<daemon::ManagedDaemon>>,
) -> Result<daemon::DaemonStatusSnapshot, String> {
    let guard = state.lock().map_err(|_| "Daemon state mutex poisoned".to_string())?;
    Ok(guard.status_snapshot())
}

fn main() {
    let managed = daemon::ManagedDaemon::ensure_running();
    let init_script = managed.build_webview_init_script();
    let daemon_state = Mutex::new(managed);

    // Keep the Tauri v2 WebView on embedded `frontendDist` (`tauri://localhost`) rather than
    // navigating away onto raw HTTP (`ERR_CONNECTION_REFUSED` if startup fails). The init script
    // injects `__AIM_MD_DAEMON_URL__`, `__AIM_MD_TOKEN__`, and `__AIM_MD_DAEMON_STATUS__` before
    // the React bundle executes.
    let app = tauri::Builder::default()
        .manage(daemon_state)
        .append_invoke_initialization_script(init_script)
        .invoke_handler(tauri::generate_handler![aim_md_daemon_status])
        .build(tauri::generate_context!())
        .expect("error while building A.I.M. MD Tauri v2 desktop shell");

    app.run(|app_handle, event| {
        if matches!(event, tauri::RunEvent::Exit) {
            if let Some(state) = app_handle.try_state::<Mutex<daemon::ManagedDaemon>>() {
                if let Ok(mut guard) = state.lock() {
                    guard.shutdown();
                }
            }
        }
    });
}
