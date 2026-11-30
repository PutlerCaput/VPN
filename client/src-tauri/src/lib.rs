use std::{
    process::{Child, Command, Stdio},
    sync::Mutex,
};

/// Holds the running sing-box sidecar so a new ``connect`` can replace it.
pub struct Sidecar(pub Mutex<Option<Child>>);

fn singbox_binary() -> String {
    // Prefer a sidecar shipped next to the app; fall back to PATH.
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let name = if cfg!(windows) { "sing-box.exe" } else { "sing-box" };
            let candidate = dir.join(name);
            if candidate.exists() {
                return candidate.to_string_lossy().into_owned();
            }
        }
    }
    "sing-box".to_string()
}

/// Install a sing-box client config and (re)start the sidecar.
#[tauri::command]
pub fn connect(config: String, state: tauri::State<Sidecar>) -> Result<(), String> {
    let mut guard = state.0.lock().map_err(|error| error.to_string())?;
    if let Some(mut child) = guard.take() {
        let _ = child.kill();
    }
    let path = std::env::temp_dir().join("vpn-client-singbox.json");
    std::fs::write(&path, &config).map_err(|error| error.to_string())?;
    let child = Child::spawn(
        Command::new(singbox_binary())
            .args(["run", "-c"])
            .arg(&path)
            .stdout(Stdio::null())
            .stderr(Stdio::null()),
    )
    .map_err(|error| format!("sing-box not found: {error}"))?;
    *guard = Some(child);
    Ok(())
}

pub fn run() {
    tauri::Builder::default()
        .manage(Sidecar(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![connect])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
