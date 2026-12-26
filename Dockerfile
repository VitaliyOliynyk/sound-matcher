# Test i uruchamianie na Linuksie.
#   docker build -t sound-matcher .
#   docker run --rm sound-matcher                                   # testy
#   docker run --rm -it -v "$PWD/in:/data/in" -v "$PWD/out:/data/out" -w /data sound-matcher \
#       sound-matcher-run "in/zrodlo.mp4" "in/obraz.mkv" out
#   docker build -t sound-matcher-gui --target gui .                # testy okna (bez ekranu)
#   docker run --rm sound-matcher-gui
#   docker build --target app --output dist .                       # paczka dla Linuksa w dist/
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
COPY README.md sound-matcher sound-matcher.bat sound-matcher-gui sound-matcher-gui.bat build_dist.py ./
RUN uv sync --locked \
 && chmod +x sound-matcher sound-matcher-gui \
 && ln -s /app/sound-matcher /usr/local/bin/sound-matcher-run

CMD ["uv", "run", "pytest", "-q"]


FROM base AS gui
RUN apt-get update \
 && apt-get install -y --no-install-recommends libegl1 libgl1 libglib2.0-0t64 libfontconfig1 libdbus-1-3 \
      libxkbcommon0 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*
RUN uv sync --locked --no-install-project --extra gui --group gui-dev
COPY sound_matcher ./sound_matcher
COPY tests ./tests
COPY README.md ./
RUN uv sync --locked --extra gui --group gui-dev
ENV QT_QPA_PLATFORM=offscreen
CMD ["uv", "run", "--no-sync", "pytest", "-q", "tests/gui"]


# Najstarszy wspierany system: paczka zbudowana na nim działa też na nowszych (glibc 2.35+)
FROM ubuntu:22.04 AS app-build
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /uvx /bin/
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates binutils libegl1 libgl1 libglib2.0-0 libfontconfig1 \
      libdbus-1-3 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
      libxcb-render-util0 libxcb-shape0 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libwayland-client0 \
      libwayland-cursor0 libwayland-egl1 \
 && rm -rf /var/lib/apt/lists/*
ENV UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PYTHON=3.13
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --extra gui --group gui-dev
COPY sound_matcher ./sound_matcher
COPY desktop ./desktop
COPY README.md build_dist.py build_app.py ./
RUN uv sync --locked --extra gui --group gui-dev && uv run --no-sync python build_app.py && rm -rf build

FROM scratch AS app
COPY --from=app-build /app/dist/ /


FROM cli
