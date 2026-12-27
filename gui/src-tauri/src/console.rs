//! Program konsolowy `sound-matcher`: gdzie leży i jak go uruchomić z potokami.
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};

#[derive(Clone)]
pub struct Console {
    program: PathBuf,
    /// Stałe argumenty przed argumentami zadania (testy uruchamiają tak skrypt powłoki).
    prefix: Vec<String>,
}

impl Console {
    pub fn new(program: impl Into<PathBuf>, prefix: &[&str]) -> Self {
        Self { program: program.into(), prefix: prefix.iter().map(|s| s.to_string()).collect() }
    }

    /// Program obok okna; zmienna `SOUND_MATCHER_CONSOLE` wskazuje inny (praca z kodu źródłowego).
    pub fn locate() -> Self {
        let name = format!("sound-matcher{}", std::env::consts::EXE_SUFFIX);
        let beside = || std::env::current_exe().ok().map(|exe| exe.with_file_name(&name));
        let chosen = std::env::var_os("SOUND_MATCHER_CONSOLE").map(PathBuf::from);
        Self::new(chosen.or_else(beside).unwrap_or_else(|| PathBuf::from(&name)), &[])
    }

    pub fn start<I: AsRef<std::ffi::OsStr>>(&self, args: impl IntoIterator<Item = I>) -> Result<Child, String> {
        let mut command = Command::new(&self.program);
        command.args(&self.prefix).args(args);
        command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::piped());
        separate(&mut command);
        command.spawn().map_err(|e| format!("Nie mogę uruchomić programu {}\n{e}", self.program.display()))
    }
}

/// Bez migającej konsoli.
#[cfg(windows)]
fn separate(command: &mut Command) {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    command.creation_flags(CREATE_NO_WINDOW);
}

/// Własna grupa procesów, żeby dało się zamknąć konsolę razem z jej ffmpeg.
#[cfg(unix)]
fn separate(command: &mut Command) {
    use std::os::unix::process::CommandExt;
    command.process_group(0);
}

/// Zamyka siłą proces i wszystko, co uruchomił.
#[cfg(windows)]
pub fn kill_tree(pid: u32) {
    let mut command = Command::new("taskkill");
    command.args(["/T", "/F", "/PID", &pid.to_string()]).stdout(Stdio::null()).stderr(Stdio::null());
    separate(&mut command);
    let _ = command.status();
}

#[cfg(unix)]
pub fn kill_tree(pid: u32) {
    // SAFETY: zwykłe wywołanie systemowe; `pid` to numer grupy założonej w `separate`
    unsafe { libc::killpg(pid as libc::pid_t, libc::SIGKILL) };
}
