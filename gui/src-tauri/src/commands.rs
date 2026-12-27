//! Polecenia dla widoku: cienka warstwa nad modułami programu. Widok nie ma innego dostępu do systemu.
use std::path::PathBuf;

use serde::Deserialize;
use serde_json::Value;
use tauri::ipc::Channel;
use tauri::{AppHandle, Manager, State, WebviewWindow, async_runtime};
use tauri_plugin_dialog::{DialogExt, FileDialogBuilder};
use tauri_plugin_opener::{open_path, reveal_item_in_dir};

use crate::paths::{PathInfo, nearest_folder};
use crate::service::Service;
use crate::settings::Settings;
use crate::worker::{Jobs, Message};

/// Poza wątkiem okna: pytanie o plik z sieci albo otwarte okno wyboru nie może zatrzymać widoku.
async fn in_background<T: Send + 'static>(work: impl FnOnce() -> T + Send + 'static) -> Result<T, String> {
    async_runtime::spawn_blocking(work).await.map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn ask(app: AppHandle, method: String, params: Value) -> Result<Value, String> {
    in_background(move || app.state::<Service>().ask(&method, params)).await?
}

#[tauri::command(async)]
pub fn start_job(jobs: State<'_, Jobs>, args: Vec<String>, messages: Channel<Message>) -> Result<u32, String> {
    jobs.start(&args, move |message| {
        let _ = messages.send(message);                 // okno mogło się już zamknąć
    })
}

#[tauri::command]
pub fn cancel_job(jobs: State<'_, Jobs>, job: u32) {
    jobs.cancel(job);
}

#[tauri::command(async)]
pub fn remove_part(path: PathBuf) -> Result<(), String> {
    crate::paths::remove_part(&path)
}

#[tauri::command]
pub async fn path_info(paths: Vec<String>) -> Result<Vec<PathInfo>, String> {
    in_background(move || paths.iter().map(|p| PathInfo::read(p)).collect()).await
}

#[derive(Deserialize)]
pub struct Filter {
    name: String,
    extensions: Vec<String>,
}

fn chooser(window: &WebviewWindow, title: &str, start: &str) -> FileDialogBuilder<tauri::Wry> {
    let dialog = window.dialog().file().set_parent(window).set_title(title);
    match nearest_folder(start) {
        Some(folder) => dialog.set_directory(folder),
        None => dialog,
    }
}

#[tauri::command]
pub async fn pick_file(window: WebviewWindow, title: String, start: String, filter: Filter) -> Result<Option<String>, String> {
    in_background(move || {
        let extensions: Vec<&str> = filter.extensions.iter().map(String::as_str).collect();
        let dialog = chooser(&window, &title, &start)
            .add_filter(filter.name, &extensions)
            .add_filter("Wszystkie pliki", &["*"]);
        dialog.blocking_pick_file().map(|p| p.to_string())
    }).await
}

#[tauri::command]
pub async fn pick_folder(window: WebviewWindow, title: String, start: String) -> Result<Option<String>, String> {
    in_background(move || chooser(&window, &title, &start).blocking_pick_folder().map(|p| p.to_string())).await
}

#[tauri::command(async)]
pub fn open_file(path: PathBuf) -> Result<(), String> {
    if !path.exists() {
        return Err(format!("Tego pliku już nie ma:\n{}", path.display()));
    }
    open_path(&path, None::<&str>).map_err(|e| e.to_string())
}

/// Folder z zaznaczonym plikiem; gdy pliku już nie ma, sam folder.
#[tauri::command(async)]
pub fn reveal_file(path: PathBuf) -> Result<(), String> {
    let folder = path.parent().unwrap_or(&path);
    let opened = if path.exists() { reveal_item_in_dir(&path) } else { open_path(folder, None::<&str>) };
    opened.map_err(|e| e.to_string())
}

#[tauri::command(async)]
pub fn load_settings(settings: State<'_, Settings>) -> Value {
    settings.load()
}

#[tauri::command(async)]
pub fn save_settings(settings: State<'_, Settings>, value: Value) -> Result<(), String> {
    settings.save(&value).map_err(|e| e.to_string())
}
