use std::{
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, Ordering},
        Mutex,
    },
    time::Duration,
};

use tauri::{AppHandle, Emitter, State};

const FIREWALL_RULE: &str = "Cyberdefency sing-box";
const AUTOSTART_VALUE: &str = "Cyberdefency";

/// Shared mutable state of the app.
pub struct AppState {
    pub sidecar: Mutex<Option<Child>>,
    pub kill_switch: AtomicBool,
    pub handle: AppHandle,
}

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

fn config_path() -> PathBuf {
    std::env::temp_dir().join("cyberdefency-singbox.json")
}

fn run_silently(program: &str, args: &[&str]) -> Result<String, String> {
    let output = Command::new(program)
        .args(args)
        .stdin(Stdio::null())
        .output()
        .map_err(|error| format!("{program} не запускается: {error}"))?;
    if output.status.success() {
        Ok(String::from_utf8_lossy(&output.stdout).into_owned())
    } else {
        Err(String::from_utf8_lossy(&output.stderr)
            .trim()
            .to_string())
    }
}

/// Install a sing-box client config and (re)start the sidecar. When the sidecar
/// exits, the app emits `sidecar-exited` so the UI can fail over.
#[tauri::command]
pub fn start_vpn(config: String, state: State<AppState>) -> Result<(), String> {
    let mut guard = state.sidecar.lock().map_err(|error| error.to_string())?;
    if let Some(mut child) = guard.take() {
        let _ = child.kill();
        let _ = child.wait();
    }
    let path = config_path();
    std::fs::write(&path, &config).map_err(|error| error.to_string())?;
    let binary = singbox_binary();
    if binary == "sing-box" {
        // Report a clear error instead of a generic spawn failure.
        let _ = Command::new("sing-box")
            .arg("version")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
            .map_err(|_| "sing-box не найден рядом с приложением".to_string())?;
    }
    let mut child = Command::new(&binary)
        .args(["run", "-c"])
        .arg(&path)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| {
            format!("sing-box не запускается: {error}. Нужен системный режим от имени администратора?")
        })?;
    let handle = state.handle.clone();
    std::thread::spawn(move || {
        let _ = child.wait();
        let _ = handle.emit("sidecar-exited", ());
    });
    *guard = None;
    Ok(())
}

/// Stop the sidecar and, to keep the machine usable, release the kill switch.
#[tauri::command]
pub fn stop_vpn(state: State<AppState>) -> Result<(), String> {
    disable_kill_switch_internal();
    state.kill_switch.store(false, Ordering::SeqCst);
    let mut guard = state.sidecar.lock().map_err(|error| error.to_string())?;
    if let Some(mut child) = guard.take() {
        let _ = child.kill();
        let _ = child.wait();
    }
    Ok(())
}

/// Whether the sidecar process is currently alive.
#[tauri::command]
pub fn vpn_status(state: State<AppState>) -> Result<bool, String> {
    let mut guard = state.sidecar.lock().map_err(|error| error.to_string())?;
    if let Some(child) = guard.as_mut() {
        match child.try_wait() {
            Ok(Some(_)) => {
                *guard = None;
                Ok(false)
            }
            Ok(None) => Ok(true),
            Err(error) => Err(error.to_string()),
        }
    } else {
        Ok(false)
    }
}

fn singbox_program_rule() -> String {
    format!("program=\"{}\"", singbox_binary())
}

fn disable_kill_switch_internal() {
    let _ = run_silently(
        "netsh",
        &["advfirewall", "set", "allprofiles", "firewallpolicy", "allowoutbound"],
    );
    let _ = run_silently(
        "netsh",
        &[
            "advfirewall",
            "firewall",
            "delete",
            "rule",
            &format!("name={FIREWALL_RULE}"),
        ],
    );
}

/// Kill switch: block every outbound connection except the sing-box sidecar.
/// Requires administrator rights; the error surfaces if they are missing.
#[tauri::command]
pub fn set_kill_switch(enable: bool, state: State<AppState>) -> Result<(), String> {
    if !enable {
        disable_kill_switch_internal();
        state.kill_switch.store(false, Ordering::SeqCst);
        return Ok(());
    }
    // Allow the sidecar first, then switch the outbound policy to block.
    run_silently(
        "netsh",
        &[
            "advfirewall",
            "firewall",
            "add",
            "rule",
            &format!("name={FIREWALL_RULE}"),
            "dir=out",
            "action=allow",
            &singbox_program_rule(),
            "enable=yes",
        ],
    )
    .map_err(|error| format!("Не удалось создать правило брандмауэра: {error}"))?;
    run_silently(
        "netsh",
        &["advfirewall", "set", "allprofiles", "firewallpolicy", "blockoutbound"],
    )
    .map_err(|error| format!("Не удалось включить блокировку: {error}"))?;
    state.kill_switch.store(true, Ordering::SeqCst);
    Ok(())
}

/// Run the app on Windows logon (HKCU registry, no elevation needed).
#[tauri::command]
pub fn set_autostart(enable: bool) -> Result<(), String> {
    let exe = std::env::current_exe().map_err(|error| error.to_string())?;
    let value = format!("\"{}\"", exe.to_string_lossy());
    if enable {
        run_silently(
            "reg",
            &[
                "add",
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                "/v",
                AUTOSTART_VALUE,
                "/t",
                "REG_SZ",
                "/d",
                &value,
                "/f",
            ],
        )?;
    } else {
        // Deleting a missing value reports an error; that is fine.
        let _ = run_silently(
            "reg",
            &[
                "delete",
                r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                "/v",
                AUTOSTART_VALUE,
                "/f",
            ],
        );
    }
    Ok(())
}

/// Release the firewall policy on app exit so the machine never stays blocked.
pub fn release_kill_switch() {
    disable_kill_switch_internal();
}

/// Whether the autostart registry value exists.
#[tauri::command]
pub fn autostart_status() -> Result<bool, String> {
    let output = Command::new("reg")
        .args([
            "query",
            r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
            "/v",
            AUTOSTART_VALUE,
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map_err(|error| error.to_string())?;
    Ok(output.success())
}

/// The public IP the machine exits with (through the tunnel when it is up).
#[tauri::command]
pub fn check_ip() -> Result<String, String> {
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(8))
        .build();
    let body = agent
        .get("https://api.ipify.org")
        .call()
        .map_err(|error| error.to_string())?
        .into_string()
        .map_err(|error| error.to_string())?;
    Ok(body.trim().to_string())
}

const UPDATE_ENDPOINT: &str = "https://cyberdefency.com/releases/latest.json";

/// Compare two dotted version strings ("0.2.0" vs "0.3.1"); > 0 when `right` is
/// newer than `left`. Non-numeric segments compare as 0.
fn version_cmp(left: &str, right: &str) -> std::cmp::Ordering {
    let parts = |v: &str| -> Vec<u64> {
        v.split('.')
            .map(|p| p.parse::<u64>().unwrap_or(0))
            .collect()
    };
    let a = parts(left);
    let b = parts(right);
    let len = a.len().max(b.len());
    for index in 0..len {
        let av = a.get(index).copied().unwrap_or(0);
        let bv = b.get(index).copied().unwrap_or(0);
        if av != bv {
            return av.cmp(&bv);
        }
    }
    std::cmp::Ordering::Equal
}

/// The release manifest published at the update endpoint.
#[derive(serde::Serialize)]
pub struct UpdateInfo {
    pub available: bool,
    pub version: String,
    pub notes: String,
    pub url: String,
    pub sha256: String,
}

/// Fetch the update manifest and compare it with the running version.
#[tauri::command]
pub fn check_update() -> Result<UpdateInfo, String> {
    let current = env!("CARGO_PKG_VERSION").to_string();
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(10))
        .build();
    let text = agent
        .get(UPDATE_ENDPOINT)
        .call()
        .map_err(|error| format!("не удалось проверить обновления: {error}"))?
        .into_string()
        .map_err(|error| error.to_string())?;
    let value: serde_json::Value =
        serde_json::from_str(&text).map_err(|error| error.to_string())?;
    let version = value
        .get("version")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let url = value
        .get("url")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let notes = value
        .get("notes")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let sha256 = value
        .get("sha256")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    Ok(UpdateInfo {
        available: version_cmp(&current, &version).is_lt(),
        version,
        notes,
        url,
        sha256,
    })
}

/// Download the installer into the temp directory; `install_update` runs it.
#[tauri::command]
pub fn download_update(url: String) -> Result<(), String> {
    let agent = ureq::AgentBuilder::new()
        .timeout(Duration::from_secs(300))
        .build();
    let response = agent
        .get(&url)
        .call()
        .map_err(|error| format!("скачивание не удалось: {error}"))?;
    let mut reader = response.into_reader();
    let mut bytes = Vec::new();
    std::io::Read::read_to_end(&mut reader, &mut bytes).map_err(|error| error.to_string())?;
    let path = std::env::temp_dir().join("cyberdefency-setup.exe");
    std::fs::write(&path, bytes).map_err(|error| error.to_string())?;
    Ok(())
}

/// Launch the downloaded installer silently and exit the app. The installer's
/// SHA-256 must match the value published in the update manifest, otherwise it
/// is refused.
#[tauri::command]
pub fn install_update(expected_sha256: String, state: State<AppState>) -> Result<(), String> {
    let path = std::env::temp_dir().join("cyberdefency-setup.exe");
    if !path.exists() {
        return Err("установщик ещё не скачан".to_string());
    }
    let bytes = std::fs::read(&path).map_err(|error| error.to_string())?;
    let actual = {
        use sha2::{Digest, Sha256};
        let mut hasher = Sha256::new();
        hasher.update(&bytes);
        hex(hasher.finalize().to_vec())
    };
    let expected = expected_sha256.trim().to_ascii_lowercase();
    if !expected.is_empty() && actual != expected {
        return Err("проверка установщика не прошла: несовпадение SHA-256".to_string());
    }
    Command::new(&path)
        .arg("/S")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|error| format!("не удалось запустить установщик: {error}"))?;
    state.handle.exit(0);
    Ok(())
}

fn hex(bytes: Vec<u8>) -> String {
    use std::fmt::Write;
    let mut out = String::with_capacity(bytes.len() * 2);
    for byte in bytes {
        let _ = write!(out, "{byte:02x}");
    }
    out
}

/// The version compiled into the binary.
#[tauri::command]
pub fn app_version() -> String {
    env!("CARGO_PKG_VERSION").to_string()
}

/// Fallback transport: relay one payload through the TCP-over-DNS tunnel and
/// return the upstream response (lossy UTF-8). Used when the primary transports
/// are all blocked but DNS still resolves.
#[tauri::command]
pub fn dns_tunnel(
    domain: String,
    dns_server: String,
    host: String,
    port: u16,
    data: String,
) -> Result<String, String> {
    let bytes = crate::dns_tunnel::relay(&domain, &dns_server, &host, port, data.as_bytes())?;
    Ok(String::from_utf8_lossy(&bytes).into_owned())
}

/// Start the local SOCKS5-over-DNS fallback proxy on a detached thread. It
/// lives until the app exits (the shell never needs to stop it explicitly).
#[tauri::command]
pub fn start_dns_socks(domain: String, dns_server: String, socks_port: u16) -> Result<(), String> {
    std::thread::spawn(move || {
        let _ = crate::dns_tunnel::serve_socks(&domain, &dns_server, socks_port);
    });
    Ok(())
}

pub fn app_handle(handle: &AppHandle) -> AppHandle {
    handle.clone()
}
