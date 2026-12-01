use tauri::Manager;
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
pub fn start_vpn(
    config: String,
    app: tauri::AppHandle,
    state: tauri::State<Sidecar>,
) -> Result<(), String> {
    let mut guard = state.0.lock().map_err(|error| error.to_string())?;
    if let Some(mut child) = guard.take() {
        let _ = child.kill();
    }
    // Local rule-sets travel with the app: downloading them at startup fails
    // on networks where GitHub is unreachable.
    let config = match app.path().resource_dir() {
        Ok(dir) => config.replace(
            "__RULESETS__",
            &dir.join("rulesets").to_string_lossy().replace('\\', "/"),
        ),
        Err(_) => config,
    };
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

/// Fetch a subscription URL from Rust: the webview fetch is blocked by CORS
/// because panels do not send Access-Control-Allow-Origin.
#[tauri::command]
pub fn fetch_subscription(url: String) -> Result<String, String> {
    let response = ureq::get(&url)
        .timeout(std::time::Duration::from_secs(30))
        .call()
        .map_err(|error| format!("subscription request failed: {error}"))?;
    response
        .into_string()
        .map_err(|error| format!("subscription read failed: {error}"))
}
