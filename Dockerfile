# Testy, budowanie okna i paczka dla Linuksa. BuildKit wykonuje tylko etapy potrzebne do wybranego celu.
#   docker build -t sound-matcher .
#   docker run --rm sound-matcher                                   # testy konsoli
#   docker run --rm -it -v "$PWD/in:/data/in" -v "$PWD/out:/data/out" -w /data sound-matcher \
#       sound-matcher-run "in/zrodlo.mp4" "in/obraz.mkv" out
#   docker build --target window-tests .                            # testy okna: widok i program
#   docker build --target app --output dist .                       # paczka dla Linuksa w dist/
#   docker build --target app-tests .                               # ta paczka w prawdziwym oknie
#   docker build --target window-windows --output build/window .    # okno dla Windows (woła to build_app.py)
FROM python:3.13-slim-trixie AS base
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /uvx /bin/

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

# bez pamięci podręcznej uv: w warstwie obrazu byłaby drugą kopią bibliotek
ENV UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
WORKDIR /app

# najpierw same zależności (osobna warstwa, nie przebudowuje się przy zmianach kodu)
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project


FROM base AS cli
COPY sound_matcher ./sound_matcher
COPY tests ./tests
# testy pilnują, że wersje i stałe okna są takie same jak w konsoli
COPY gui/package.json ./gui/
COPY gui/src-tauri/Cargo.toml ./gui/src-tauri/
COPY gui/src/core/console.json ./gui/src/core/
COPY README.md sound-matcher sound-matcher.bat build_dist.py ./
RUN uv sync --locked \
 && chmod +x sound-matcher \
 && ln -s /app/sound-matcher /usr/local/bin/sound-matcher-run

CMD ["uv", "run", "pytest", "-q"]


# ---------------------------------------------------------------- okno (Tauri)

FROM node:24-slim AS view
WORKDIR /gui
COPY gui/package.json gui/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY gui/index.html gui/tsconfig.json gui/vite.config.ts ./
COPY gui/src ./src
RUN npm run build

FROM view AS view-tests
COPY gui/tests ./tests
RUN npm run check && npm test && touch /passed


FROM rust:1.100-slim-trixie AS rust


# Najstarszy wspierany system: program zbudowany na nim działa też na nowszych (glibc 2.35+).
# W każdym etapie najpierw same biblioteki (z pustym programem): ta warstwa nie przebudowuje się przy zmianach kodu.
FROM ubuntu:22.04 AS window-base
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates gcc libc6-dev pkg-config libwebkit2gtk-4.1-dev \
 && rm -rf /var/lib/apt/lists/*
COPY --from=rust /usr/local/rustup /usr/local/rustup
COPY --from=rust /usr/local/cargo /usr/local/cargo
ENV RUSTUP_HOME=/usr/local/rustup PATH=/usr/local/cargo/bin:$PATH CARGO_TARGET_DIR=/target
WORKDIR /gui/src-tauri
COPY gui/src-tauri/Cargo.toml gui/src-tauri/Cargo.lock ./
RUN mkdir src && echo 'fn main() {}' | tee build.rs > src/main.rs && cargo fetch --locked

FROM window-base AS window-tests-run
ENV CARGO_PROFILE_DEV_DEBUG=0
RUN rustup component add clippy && cargo clippy --locked --all-targets && cargo test --locked --no-run
COPY gui/src-tauri ./
COPY --from=view /gui/dist /gui/dist
COPY --from=view-tests /passed /view-passed
RUN touch build.rs src/main.rs && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked

# wynik testów to pusty obraz: liczy się tylko to, czy budowa się udała
FROM scratch AS window-tests
COPY --from=window-tests-run /view-passed /passed

FROM window-base AS window-linux-build
RUN cargo build --locked --release
COPY gui/src-tauri ./
COPY --from=view /gui/dist /gui/dist
RUN touch build.rs src/main.rs && cargo build --locked --release \
 && install -D /target/release/sound-matcher-gui /out/sound-matcher-gui

FROM scratch AS window-linux
COPY --from=window-linux-build /out /


# Kompilacja skrośna dla Windows. cargo-xwin pobiera od Microsoftu biblioteki CRT i Windows SDK; użycie oznacza zgodę
# na ich licencję: https://go.microsoft.com/fwlink/?LinkId=2086102
FROM rust AS window-windows-build
RUN apt-get update && apt-get install -y --no-install-recommends clang lld llvm && rm -rf /var/lib/apt/lists/* \
 && rustup target add x86_64-pc-windows-msvc
# kompilowany tutaj, bo gotowy program (z pip) używa biblioteki musl i rozpakowuje SDK kilkadziesiąt minut
RUN cargo install cargo-xwin --locked --version '^0.25' && rm -rf /usr/local/cargo/registry
ENV XWIN_ARCH=x86_64 XWIN_CACHE_DIR=/xwin CARGO_TARGET_DIR=/target
RUN cargo xwin cache xwin && rm -rf /xwin/xwin/dl /xwin/xwin/unpack
WORKDIR /gui/src-tauri
COPY gui/src-tauri/Cargo.toml gui/src-tauri/Cargo.lock ./
RUN mkdir src && echo 'fn main() {}' | tee build.rs > src/main.rs \
 && cargo xwin build --locked --release --target x86_64-pc-windows-msvc
COPY gui/src-tauri ./
COPY --from=view /gui/dist /gui/dist
RUN touch build.rs src/main.rs && cargo xwin build --locked --release --target x86_64-pc-windows-msvc \
 && install -D /target/x86_64-pc-windows-msvc/release/sound-matcher-gui.exe /out/sound-matcher-gui.exe

FROM scratch AS window-windows
COPY --from=window-windows-build /out /


# ---------------------------------------------------------------- paczka dla Linuksa

FROM ubuntu:22.04 AS app-build
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /uvx /bin/
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates binutils \
 && rm -rf /var/lib/apt/lists/*
ENV UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PYTHON=3.13
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --group app
COPY sound_matcher ./sound_matcher
COPY desktop ./desktop
COPY README.md build_dist.py build_app.py ./
COPY --from=window-linux-build /out ./build/window
RUN uv sync --locked --group app && uv run --no-sync python build_app.py --window build/window/sound-matcher-gui

FROM scratch AS app
COPY --from=app-build /app/dist/ /


# Gotowa paczka w prawdziwym oknie: ekran udaje Xvfb, klika WebDriver
FROM cli AS app-tests-run
RUN apt-get update \
 && apt-get install -y --no-install-recommends libwebkit2gtk-4.1-0 webkit2gtk-driver xvfb xauth dbus procps fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
COPY --from=app-build /app/dist/ /dist/
RUN mkdir "/opt/z paczki" && tar xzf /dist/*.tar.gz -C "/opt/z paczki" --strip-components=1
ENV SOUND_MATCHER_APP="/opt/z paczki/sound-matcher-gui"
RUN dbus-run-session xvfb-run -a -s "-screen 0 1400x1000x24" uv run --no-sync pytest -q -p no:cacheprovider tests/window && touch /passed

FROM scratch AS app-tests
COPY --from=app-tests-run /passed /


FROM cli
