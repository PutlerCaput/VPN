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

pub fn app_handle(handle: &AppHandle) -> AppHandle {
    handle.clone()
}
