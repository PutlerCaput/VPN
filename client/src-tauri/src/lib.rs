mod commands;

use std::sync::Mutex;

pub fn run() {
    tauri::Builder::default()
        .manage(commands::Sidecar(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![commands::start_vpn, commands::fetch_subscription])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
