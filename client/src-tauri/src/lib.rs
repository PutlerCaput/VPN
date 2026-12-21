mod commands;
mod dns_tunnel;

use std::sync::{atomic::AtomicBool, Mutex};

use tauri::{
    menu::{Menu, MenuItem},
    tray::TrayIconBuilder,
    Manager, RunEvent,
};

pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            // Self-healing: a crashed run must never leave the outbound policy
            // blocked. The kill switch is re-applied only after a successful
            // connection, when the UI toggles it on.
            commands::release_kill_switch();
            app.manage(commands::AppState {
                sidecar: Mutex::new(None),
                kill_switch: AtomicBool::new(false),
                handle: app.handle().clone(),
            });
            let show = MenuItem::with_id(
                app,
                "show",
                "Показать Cyberdefency",
                true,
                None::<&str>,
            )?;
            let quit = MenuItem::with_id(app, "quit", "Выход", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show, &quit])?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().expect("icon.ico").clone())
                .menu(&menu)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "show" => {
                        if let Some(window) = app.get_webview_window("main") {
                            let _ = window.show();
                            let _ = window.unminimize();
                            let _ = window.set_focus();
                        }
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .build(app)?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::start_vpn,
            commands::stop_vpn,
            commands::vpn_status,
            commands::set_kill_switch,
            commands::set_autostart,
            commands::autostart_status,
            commands::check_ip,
            commands::check_update,
            commands::download_update,
            commands::install_update,
            commands::app_version,
            commands::dns_tunnel,
            commands::start_dns_socks
        ])
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .build(tauri::generate_context!())
        .expect("error while running tauri application")
        .run(|_app, event| {
            if let RunEvent::ExitRequested { .. } = event {
                commands::release_kill_switch();
            }
        });
}
