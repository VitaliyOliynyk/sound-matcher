//! Okno programu Sound Matcher. Widok (`gui/src`) działa w systemowej przeglądarce, a ten program daje mu
//! dostęp do konsoli `sound-matcher`, plików i ustawień.
// program okienkowy: bez dodatkowej konsoli na Windows
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod commands;
mod console;
mod paths;
mod service;
mod settings;
mod worker;

use tauri::{Emitter, Manager, Window, WindowEvent};
use tauri_plugin_window_state::StateFlags;

/// Pyta widok o zgodę tylko w trakcie zadania. Bezczynne okno zamyka się samo, nawet gdy strona przestała działać.
fn ask_before_closing(window: &Window, event: &WindowEvent) {
    if let WindowEvent::CloseRequested { api, .. } = event
        && window.state::<worker::Jobs>().busy()
    {
        api.prevent_close();
        let _ = window.emit("close-requested", ());
    }
}

fn main() {
    // widoczność ustala widok, gdy ma już co pokazać
    let window_state = tauri_plugin_window_state::Builder::default()
        .with_state_flags(StateFlags::SIZE | StateFlags::POSITION | StateFlags::MAXIMIZED)
        .with_filename("gui-tauri-window.json")
        .build();
    tauri::Builder::default()
        .plugin(window_state)
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let console = console::Console::locate();
            app.manage(service::Service::new(console.clone()));
            app.manage(worker::Jobs::new(console));
            app.manage(settings::Settings::new(&app.path().app_config_dir()?));
            Ok(())
        })
        .on_window_event(ask_before_closing)
        .invoke_handler(tauri::generate_handler![
            commands::ask,
            commands::start_job,
            commands::cancel_job,
            commands::remove_part,
            commands::path_info,
            commands::pick_file,
            commands::pick_folder,
            commands::open_file,
            commands::reveal_file,
            commands::load_settings,
            commands::save_settings,
        ])
        .run(tauri::generate_context!())
        .expect("nie mogę otworzyć okna");
}
