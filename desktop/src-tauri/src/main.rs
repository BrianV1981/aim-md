#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod daemon;

use std::sync::Mutex;
use tauri::Manager;

fn main() {
    let managed = daemon::ManagedDaemon::ensure_running();
    let target_url = format!("http://127.0.0.1:{}", managed.port);
    let daemon_state = Mutex::new(managed);

    let app = tauri::Builder::default()
        .manage(daemon_state)
        .setup(move |app| {
            if let Some(win) = app.get_webview_window("main") {
                if let Ok(parsed) = target_url.parse() {
                    let _ = win.navigate(parsed);
                }
            }
            Ok(())
        })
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
