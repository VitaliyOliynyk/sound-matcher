/** Adapter: porty okna jako polecenia programu Tauri (`src-tauri/src/commands.rs`). */
import { Channel, invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWebview } from "@tauri-apps/api/webview";
import { getCurrentWindow, UserAttentionType } from "@tauri-apps/api/window";
import type { Backend, FileFilter, ProcessExit } from "../core/backend";
import { MEDIA } from "../core/options";

type ProcessMessage = { line: string } | { exit: ProcessExit };

const FILTERS: Record<FileFilter, { name: string; extensions: readonly string[] }> = {
  media: { name: "Pliki wideo i audio", extensions: MEDIA },
  csv: { name: "Lista par", extensions: ["csv"] },
};

const ask = <T>(method: string, params: Record<string, unknown>): Promise<T> => invoke("ask", { method, params });

export function tauriBackend(): Backend {
  const window = getCurrentWindow();
  return {
    core: {
      ffmpegFolder: (dir) => ask("tools", { ffmpeg_dir: dir }),
      probe: (path, dir) => ask("probe", { path, ffmpeg_dir: dir }),
      readCsv: (path) => ask("read_csv", { path }),
      plan: (pairs, { source, target, ...options }) => ask("plan", {
        pairs: pairs.map((p) => ({ source: p.source, target: p.target, src_track: p.srcTrack, ref_track: p.refTrack, name: p.name })),
        options,
      }),
    },

    processes: {
      start(args, listener) {
        const messages = new Channel<ProcessMessage>((m) => ("line" in m ? listener.line(m.line) : listener.exit(m.exit)));
        const id = invoke<number>("start_job", { args, messages });
        id.catch((error) => listener.exit({ code: null, stderr: "", error: String(error) }));
        return () => void id.then((job) => invoke("cancel_job", { job })).catch(() => {});
      },
      removePart: (path) => invoke("remove_part", { path }),
    },

    files: {
      info: (paths) => invoke("path_info", { paths }),
      pickFile: (title, start, filter) => invoke("pick_file", { title, start, filter: FILTERS[filter] }),
      pickFolder: (title, start) => invoke("pick_folder", { title, start }),
      open: (path) => invoke("open_file", { path }),
      reveal: (path) => invoke("reveal_file", { path }),
    },

    store: {
      load: () => invoke("load_settings"),
      save: (value) => invoke("save_settings", { value }),
    },

    shell: {
      show: () => window.show(),
      close: () => window.destroy(),
      attention: () => window.requestUserAttention(UserAttentionType.Informational),
      onClose: (handler) => void listen("close-requested", () => handler() && void window.destroy()),
      onDrop: (handler) => void getCurrentWebview().onDragDropEvent(({ payload }) => {
        if (payload.type !== "drop") return;
        const { x, y } = payload.position;              // piksele ekranu, a strona liczy w pikselach CSS
        handler({ x: x / devicePixelRatio, y: y / devicePixelRatio, paths: payload.paths });
      }),
      onFocus: (handler) => void window.onFocusChanged(({ payload }) => payload && handler()),
    },
  };
}
