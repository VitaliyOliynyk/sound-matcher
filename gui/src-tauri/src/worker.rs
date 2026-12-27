//! Zadania: jedna para to jeden proces konsoli (`--events json`). Linie przechodzą do okna bez zmian,
//! ich znaczenie zna dopiero widok.
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Read, Write};
use std::process::ChildStdin;
use std::sync::{Arc, Condvar, Mutex};
use std::thread;
use std::time::Duration;

use serde::Serialize;

use crate::console::{Console, kill_tree};

/// Ile czasu ma proces na uprzejme zakończenie po `cancel`.
const PATIENCE: Duration = Duration::from_secs(5);
const STDERR_TAIL: usize = 4000;

#[derive(Serialize, Debug, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Message {
    Line(String),
    /// Zawsze ostatnia i dokładnie jedna.
    Exit { code: Option<i32>, stderr: String },
}

struct Job {
    pid: u32,
    stdin: Mutex<ChildStdin>,
    ended: Mutex<bool>,
    end: Condvar,
}

pub struct Jobs {
    console: Console,
    patience: Duration,
    running: Arc<Mutex<HashMap<u32, Arc<Job>>>>,
}

impl Jobs {
    pub fn new(console: Console) -> Self {
        Self { console, patience: PATIENCE, running: Arc::default() }
    }

    /// Uruchamia zadanie i zwraca jego numer; `send` dostaje kolejne linie, a na końcu wynik procesu.
    pub fn start(&self, args: &[String], send: impl Fn(Message) + Send + 'static) -> Result<u32, String> {
        let mut child = self.console.start(args)?;
        let (stdin, stdout, stderr) = (child.stdin.take(), child.stdout.take(), child.stderr.take());
        let (Some(stdin), Some(stdout), Some(stderr)) = (stdin, stdout, stderr) else {
            return Err("Proces nie ma potoków".into());
        };
        let pid = child.id();
        let job = Arc::new(Job { pid, stdin: Mutex::new(stdin), ended: Mutex::new(false), end: Condvar::new() });
        let running = Arc::clone(&self.running);
        running.lock().unwrap().insert(pid, Arc::clone(&job));

        let errors = thread::spawn(move || tail(stderr));
        thread::spawn(move || {
            for line in lines(stdout) {
                send(Message::Line(line));
            }
            let code = child.wait().ok().and_then(|status| status.code());
            *job.ended.lock().unwrap() = true;
            job.end.notify_all();
            running.lock().unwrap().remove(&pid);
            send(Message::Exit { code, stderr: errors.join().unwrap_or_default() });
        });
        Ok(pid)
    }

    /// Czy jakieś zadanie jeszcze pracuje.
    pub fn busy(&self) -> bool {
        !self.running.lock().unwrap().is_empty()
    }

    /// Prosi zadanie o przerwanie; proces, który nie słucha, zostanie zamknięty siłą.
    pub fn cancel(&self, id: u32) {
        let Some(job) = self.running.lock().unwrap().get(&id).cloned() else { return };
        let _ = job.stdin.lock().unwrap().write_all(b"cancel\n");
        let patience = self.patience;
        thread::spawn(move || {
            let ended = job.ended.lock().unwrap();
            let (ended, _) = job.end.wait_timeout_while(ended, patience, |ended| !*ended).unwrap();
            if !*ended {
                kill_tree(job.pid);
            }
        });
    }
}

/// Linie UTF-8; uszkodzone znaki nie przerywają odczytu.
pub fn lines(stream: impl Read) -> impl Iterator<Item = String> {
    BufReader::new(stream).split(b'\n').map_while(Result::ok).map(|mut raw| {
        if raw.last() == Some(&b'\r') {
            raw.pop();
        }
        String::from_utf8_lossy(&raw).into_owned()
    })
}

/// Czyta do końca, a zostawia ostatnie bajty: przy awarii przyczyna jest na dole.
fn tail(mut stream: impl Read) -> String {
    let mut kept = Vec::new();
    let mut chunk = [0; 4096];
    while let Ok(n @ 1..) = stream.read(&mut chunk) {
        kept.extend_from_slice(&chunk[..n]);
        kept.drain(..kept.len().saturating_sub(STDERR_TAIL));
    }
    String::from_utf8_lossy(&kept).into_owned()
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;
    use std::sync::mpsc::{Receiver, channel};
    use std::time::Instant;

    fn jobs(script: &str, patience: Duration) -> Jobs {
        Jobs { patience, ..Jobs::new(Console::new("sh", &["-c", script, "sh"])) }
    }

    fn start(jobs: &Jobs, args: &[&str]) -> (u32, Receiver<Message>) {
        let (tx, rx) = channel();
        let args: Vec<String> = args.iter().map(|a| a.to_string()).collect();
        (jobs.start(&args, move |m| tx.send(m).unwrap()).unwrap(), rx)
    }

    const LONG: Duration = Duration::from_secs(30);

    #[test]
    fn passes_lines_then_exactly_one_exit() {
        let jobs = jobs(r#"echo "$1"; printf 'dwa\r\nogon'; echo kłopot >&2; exit 7"#, LONG);
        let (_, rx) = start(&jobs, &["zażółć ze spacją"]);
        let line = |s: &str| Message::Line(s.into());
        assert_eq!(rx.iter().collect::<Vec<_>>(), [
            line("zażółć ze spacją"), line("dwa"), line("ogon"),
            Message::Exit { code: Some(7), stderr: "kłopot\n".into() },
        ]);
        assert!(!jobs.busy());
    }

    #[test]
    fn damaged_text_does_not_stop_reading() {
        let (_, rx) = start(&jobs(r"printf '\377\nok\n'", LONG), &[]);
        assert_eq!(rx.iter().take(2).last(), Some(Message::Line("ok".into())));
    }

    #[test]
    fn long_stderr_keeps_the_end() {
        let (_, rx) = start(&jobs("head -c 300000 /dev/zero | tr '\\0' x >&2; printf koniec >&2", LONG), &[]);
        let Some(Message::Exit { stderr, .. }) = rx.iter().last() else { panic!() };
        assert_eq!((stderr.len(), stderr.ends_with("xkoniec")), (STDERR_TAIL, true));
    }

    #[test]
    fn cancel_asks_first() {
        let jobs = jobs(r#"echo gotowy; read line; echo "$line"; exit 130"#, LONG);
        let (id, rx) = start(&jobs, &[]);
        assert_eq!(rx.recv().unwrap(), Message::Line("gotowy".into()));
        assert!(jobs.busy());
        jobs.cancel(id);
        assert_eq!(rx.recv().unwrap(), Message::Line("cancel".into()));
        assert!(matches!(rx.recv().unwrap(), Message::Exit { code: Some(130), .. }));
        jobs.cancel(id);                                // po zakończeniu nic już nie robi
    }

    #[test]
    fn deaf_process_is_killed_with_its_children() {
        let jobs = jobs("sleep 60 & echo $!; wait", Duration::from_millis(200));
        let (id, rx) = start(&jobs, &[]);
        let Message::Line(child) = rx.recv().unwrap() else { panic!() };
        let began = Instant::now();
        jobs.cancel(id);
        assert!(matches!(rx.recv().unwrap(), Message::Exit { code: None, .. }));
        assert!(began.elapsed() < Duration::from_secs(10));
        // proces potomny znika albo zostaje zombie, które sprzątnie system
        let state = std::fs::read_to_string(format!("/proc/{child}/stat")).unwrap_or_default();
        assert!(state.is_empty() || state.contains(") Z "), "{state}");
    }

    #[test]
    fn missing_program_is_an_error() {
        let error = Jobs::new(Console::new("/nie/ma/takiego", &[])).start(&[], |_| ()).unwrap_err();
        assert!(error.contains("/nie/ma/takiego"));
    }
}
