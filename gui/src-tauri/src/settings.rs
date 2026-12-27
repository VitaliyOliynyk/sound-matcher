//! Ustawienia widoku w pliku JSON. Program nie zna ich znaczenia, tylko je przechowuje.
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use serde_json::Value;

pub struct Settings {
    path: PathBuf,
    /// Zapisy nie wchodzą sobie w drogę (wspólny plik `.new`); kolejności pilnuje widok.
    writing: Mutex<()>,
}

impl Settings {
    pub fn new(folder: &Path) -> Self {
        Self { path: folder.join("gui-tauri.json"), writing: Mutex::default() }
    }

    /// Brak pliku albo uszkodzony plik to po prostu brak ustawień.
    pub fn load(&self) -> Value {
        fs::read(&self.path).ok().and_then(|raw| serde_json::from_slice(&raw).ok()).unwrap_or_default()
    }

    /// Najpierw nowy plik, potem podmiana: przerwany zapis nie niszczy poprzednich ustawień.
    pub fn save(&self, value: &Value) -> io::Result<()> {
        let _turn = self.writing.lock().unwrap();
        if let Some(folder) = self.path.parent() {
            fs::create_dir_all(folder)?;
        }
        let fresh = self.path.with_extension("json.new");
        fs::write(&fresh, serde_json::to_vec_pretty(value)?)?;
        fs::rename(fresh, &self.path)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn round_trip_and_damaged_file() {
        let folder = std::env::temp_dir().join(format!("sound-matcher-ustawienia-{}", std::process::id()));
        let settings = Settings::new(&folder.join("ą"));
        assert_eq!(settings.load(), Value::Null);
        for value in [json!({ "options": { "out_dir": "/filmy/ż" } }), json!({ "split": 0.5 })] {
            settings.save(&value).unwrap();
            assert_eq!(settings.load(), value);
        }
        fs::write(&settings.path, "{zepsute").unwrap();
        assert_eq!(settings.load(), Value::Null);
        fs::remove_dir_all(folder).unwrap();
    }
}
