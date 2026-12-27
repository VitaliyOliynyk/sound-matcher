//! Ścieżki wpisane albo upuszczone przez użytkownika.
use std::fs;
use std::path::{Path, PathBuf};

use serde::Serialize;

#[derive(Serialize, Debug, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Kind {
    File,
    Folder,
    Missing,
}

#[derive(Serialize)]
pub struct PathInfo {
    pub kind: Kind,
    pub size: u64,
    /// Dwa zapisy tego samego pliku dają tę samą ścieżkę.
    pub canonical: PathBuf,
}

impl PathInfo {
    pub fn read(path: &str) -> Self {
        let path = expand(path, std::env::home_dir());
        let canonical = fs::canonicalize(&path).unwrap_or_else(|_| path.clone());
        match fs::metadata(&path) {
            Ok(m) if m.is_dir() => Self { kind: Kind::Folder, size: 0, canonical },
            Ok(m) => Self { kind: Kind::File, size: m.len(), canonical },
            Err(_) => Self { kind: Kind::Missing, size: 0, canonical },
        }
    }
}

/// `~` na początku to katalog domowy, tak jak w programie konsolowym.
pub fn expand(path: &str, home: Option<PathBuf>) -> PathBuf {
    match (path.strip_prefix('~'), home) {
        (Some(rest), Some(home)) if rest.is_empty() || rest.starts_with(['/', '\\']) => {
            home.join(rest.trim_start_matches(['/', '\\']))
        }
        _ => path.into(),
    }
}

/// Najbliższy istniejący katalog: od niego zaczyna się wybór pliku.
pub fn nearest_folder(path: &str) -> Option<PathBuf> {
    let path = expand(path, std::env::home_dir());
    path.ancestors().find(|p| p.is_dir()).map(Path::to_path_buf)
}

/// Usuwa niedokończony wynik. Innych plików nie rusza, nawet poproszony.
pub fn remove_part(path: &Path) -> Result<(), String> {
    if !path.to_string_lossy().ends_with(".part.mkv") {
        return Err(format!("To nie jest plik częściowy: {}", path.display()));
    }
    match fs::remove_file(path) {
        Err(e) if e.kind() != std::io::ErrorKind::NotFound => Err(e.to_string()),
        _ => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn home_folder_shortcut() {
        let home = || Some(PathBuf::from("/dom"));
        assert_eq!(expand("~/Filmy", home()), PathBuf::from("/dom/Filmy"));
        assert_eq!(expand("~", home()), PathBuf::from("/dom"));
        assert_eq!(expand("~ala/x", home()), PathBuf::from("~ala/x"));
        assert_eq!(expand("/a/~/x", home()), PathBuf::from("/a/~/x"));
    }

    #[test]
    fn describes_and_removes_only_part_files() {
        let folder = std::env::temp_dir().join(format!("sound-matcher-ścieżki-{}", std::process::id()));
        fs::create_dir_all(&folder).unwrap();
        let (whole, part) = (folder.join("film.mkv"), folder.join("film.part.mkv"));
        fs::write(&whole, "12345").unwrap();
        fs::write(&part, "1").unwrap();

        let text = |p: &Path| p.to_string_lossy().into_owned();
        let info = PathInfo::read(&text(&whole));
        assert_eq!((info.kind, info.size), (Kind::File, 5));
        assert_eq!(PathInfo::read(&text(&folder.join(".").join("film.mkv"))).canonical, info.canonical);
        assert_eq!(PathInfo::read(&text(&folder)).kind, Kind::Folder);
        assert_eq!(PathInfo::read(&text(&folder.join("brak"))).kind, Kind::Missing);
        assert_eq!(nearest_folder(&text(&folder.join("nowy").join("film.mkv"))), Some(folder.clone()));

        assert!(remove_part(&whole).is_err());
        assert!(whole.exists());
        remove_part(&part).unwrap();
        remove_part(&part).unwrap();                    // drugi raz: nie ma czego usuwać
        assert!(!part.exists());
        fs::remove_dir_all(folder).unwrap();
    }
}
