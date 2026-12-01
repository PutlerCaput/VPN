use std::{
    process::{Child, Command, Stdio},
    sync::Mutex,
};

/// Holds the running sing-box sidecar so a new start replaces it.
pub struct Sidecar(pub Mutex<Option<Child>>);

fn singbox_binary() -> String {
    // Prefer a sidecar shipped next to the app (Tauri externalBin adds the
    // target-triple suffix), then a plain name, then PATH.
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let names = [
                "sing-box.exe",
                "sing-box-x86_64-pc-windows-gnu.exe",
                "sing-box-x86_64-pc-windows-msvc.exe",
            ];
            for name in names {
                let candidate = dir.join(name);
                if candidate.exists() {
                    return candidate.to_string_lossy().into_owned();
                }
            }
        }
    }
    "sing-box".to_string()
}

/// Install a sing-box client config and (re)start the sidecar.
#[tauri::command]
pub fn start_vpn(config: String, state: tauri::State<Sidecar>) -> Result<(), String> {
    let mut guard = state.0.lock().map_err(|error| error.to_string())?;
    if let Some(mut child) = guard.take() {
        let _ = child.kill();
    }
    let path = std::env::temp_dir().join("vpn-client-singbox.json");
    std::fs::write(&path, &config).map_err(|error| error.to_string())?;
    let child = Command::new(singbox_binary())
        .args(["run", "-c"])
        .arg(&path)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("sing-box not found: {error}"))?;
    *guard = Some(child);
    Ok(())
}
