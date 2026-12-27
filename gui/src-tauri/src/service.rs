//! Pytania do rdzenia: jeden stały proces konsoli (`--serve json`). Uruchamia się przy pierwszym pytaniu
//! i ponownie, gdy padnie.
use std::collections::HashMap;
use std::io::Write;
use std::process::ChildStdin;
use std::sync::mpsc::{Receiver, Sender, channel};
use std::sync::{Arc, Mutex};
use std::thread;

use serde::Deserialize;
use serde_json::{Value, json};

use crate::console::Console;
use crate::worker::lines;

type Answer = Result<Value, String>;
/// Pytania czekające na odpowiedź; `None`, gdy proces już nie działa.
type Waiting = Arc<Mutex<Option<HashMap<u64, Sender<Answer>>>>>;

#[derive(Deserialize)]
struct Reply {
    id: u64,
    #[serde(default)]
    result: Value,
    error: Option<String>,
}

struct Connection {
    stdin: ChildStdin,
    waiting: Waiting,
}

#[derive(Default)]
struct State {
    connection: Option<Connection>,
    last_id: u64,
}

pub struct Service {
    console: Console,
    state: Mutex<State>,
}

impl Service {
    pub fn new(console: Console) -> Self {
        Self { console, state: Mutex::default() }
    }

    /// Czeka na odpowiedź; pytania z różnych wątków idą równolegle.
    pub fn ask(&self, method: &str, params: Value) -> Answer {
        let answer = self.post(method, params)?;
        answer.recv().unwrap_or_else(|_| Err("Program konsolowy przerwał pracę. Spróbuj ponownie.".into()))
    }

    fn post(&self, method: &str, params: Value) -> Result<Receiver<Answer>, String> {
        let mut state = self.state.lock().unwrap();
        state.last_id += 1;
        let id = state.last_id;
        let line = format!("{}\n", json!({ "id": id, "method": method, "params": params }));
        if let Some(answer) = state.connection.as_mut().and_then(|c| c.post(id, &line)) {
            return Ok(answer);
        }
        let fresh = state.connection.insert(Connection::open(&self.console)?);
        fresh.post(id, &line).ok_or_else(|| "Program konsolowy nie przyjmuje pytań.".into())
    }
}

impl Connection {
    fn open(console: &Console) -> Result<Self, String> {
        let mut child = console.start(["--serve", "json"])?;
        let (Some(stdin), Some(stdout), Some(stderr)) = (child.stdin.take(), child.stdout.take(), child.stderr.take()) else {
            return Err("Proces nie ma potoków".into());
        };
        let waiting: Waiting = Arc::new(Mutex::new(Some(HashMap::new())));
        let answers = Arc::clone(&waiting);
        thread::spawn(move || lines(stderr).for_each(drop));        // pełny potok zatrzymałby proces
        thread::spawn(move || {
            for reply in lines(stdout).filter_map(|line| serde_json::from_str::<Reply>(&line).ok()) {
                let asker = answers.lock().unwrap().as_mut().and_then(|w| w.remove(&reply.id));
                if let Some(asker) = asker {
                    let _ = asker.send(reply.error.map_or(Ok(reply.result), Err));
                }
            }
            answers.lock().unwrap().take();                         // czekający dostają błąd zamiast ciszy
            let _ = child.wait();
        });
        Ok(Self { stdin, waiting })
    }

    /// `None`, gdy proces już nie działa.
    fn post(&mut self, id: u64, line: &str) -> Option<Receiver<Answer>> {
        let (asker, answer) = channel();
        self.waiting.lock().unwrap().as_mut()?.insert(id, asker);
        self.stdin.write_all(line.as_bytes()).ok()?;
        Some(answer)
    }
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;

    fn service(script: &str) -> Service {
        Service::new(Console::new("sh", &["-c", script, "sh"]))
    }

    /// Odpowiada numerem procesu; pytanie „umrzyj” kończy go bez odpowiedzi.
    const PID: &str = r#"while read -r q; do
        case "$q" in *umrzyj*) exit 1;; esac
        id=${q#*\"id\":}; id=${id%%[,\}]*}
        echo "śmieć spoza protokołu"; echo "{\"id\": $id, \"result\": $$}"
    done"#;

    #[test]
    fn one_process_answers_all_questions() {
        let service = service(PID);
        let first = service.ask("a", json!({})).unwrap();
        assert_eq!(service.ask("b", json!({ "path": "zażółć" })).unwrap(), first);
    }

    #[test]
    fn error_reaches_the_user() {
        let service = service(r#"read -r q; echo '{"id": 1, "error": "Nie ma pliku ą"}'; read -r q"#);
        assert_eq!(service.ask("probe", json!({})), Err("Nie ma pliku ą".into()));
    }

    #[test]
    fn empty_result_is_an_answer() {
        assert_eq!(service(r#"read -r q; echo '{"id": 1, "result": null}'; read -r q"#).ask("tools", json!({})), Ok(Value::Null));
    }

    #[test]
    fn answers_may_come_in_another_order() {
        let service = service(r#"read -r a; read -r b
            for q in "$b" "$a"; do id=${q#*\"id\":}; id=${id%%[,\}]*}; m=${q#*\"method\":\"}; echo "{\"id\": $id, \"result\": \"${m%%\"*}\"}"; done; read -r q"#);
        thread::scope(|s| {
            let asked = ["raz", "dwa"].map(|m| (m, s.spawn(|| service.ask(m, json!({})))));
            for (method, answer) in asked {
                assert_eq!(answer.join().unwrap(), Ok(json!(method)));
            }
        });
    }

    #[test]
    fn dead_process_is_replaced() {
        let service = service(PID);
        let first = service.ask("a", json!({})).unwrap();
        assert!(service.ask("umrzyj", json!({})).unwrap_err().contains("przerwał pracę"));
        assert_ne!(service.ask("b", json!({})).unwrap(), first);
    }

    #[test]
    fn missing_program_is_an_error() {
        let error = Service::new(Console::new("/nie/ma/takiego", &[])).ask("hello", json!({})).unwrap_err();
        assert!(error.contains("/nie/ma/takiego"));
    }
}
