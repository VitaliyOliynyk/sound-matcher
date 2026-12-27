# Okno w Qt i w Tauri: porównanie

Stan na 27.12.2026, wersja 0.3.0. Dwa warianty tego samego okna:

- **Qt** (PySide6): gałąź `feature/gui`, commit `1ef7f0e`;
- **Tauri** (Rust, Svelte, TypeScript): gałąź `feature/gui-tauri`, commit `24f3c17`.

Funkcje, teksty i układ są takie same. Dźwięk w obu wariantach liczy ten sam program konsolowy w Pythonie.

## Wniosek

**Rekomendacja: Qt.** Jeden język w całym projekcie, mniej pamięci i budowanie bez Dockera. Tauri jest lepsze,
jeśli ważniejsze są szybki start i mniejsza paczka. Decyzja jeszcze nie zapadła.

## Wyniki

| | Qt | Tauri |
|---|---|---|
| Paczka Windows (ZIP) | 60,9 MB | **35,7 MB** |
| Paczka Linux (tar.gz) | 89,5 MB | **44,4 MB** |
| Windows po rozpakowaniu | 144 MB | **90 MB** |
| Pierwszy start okna | 8,6 s | **1,0 s** |
| Kolejny start okna | 2,4 s | **0,8 s** |
| Pamięć w spoczynku, wszystkie procesy | **97 MB** | 156 MB |
| Pamięć okna podczas pracy, bez konsoli i ffmpeg | **ok. 100 MB** | ok. 250 MB |
| Czas zadania (mediana) | 16,7 s | 18,1 s |
| Kod okna, bez testów i pustych linii | **ok. 2300 linii** | ok. 3400 linii |
| Zależności samego okna | **PySide6** | 423 pakiety Rust i 132 npm (z pośrednimi) |
| Budowanie | uv i PyInstaller | uv, PyInstaller i Docker |
| Wymagania na Windows | ffmpeg | ffmpeg i WebView2 (ma go Windows 11 i aktualny Windows 10) |
| Wymagania na Linuksie | ffmpeg | ffmpeg i `libwebkit2gtk-4.1-0` |

- **Paczka:** Tauri usuwa z niej tylko Qt. Zostają Python, NumPy i SciPy, czyli ok. 85 MB po rozpakowaniu.
  Sam program okna w Tauri ma 3,6 MB.
- **Pamięć:** Tauri uruchamia procesy przeglądarki WebView2 oraz stały proces konsoli (ok. 38 MB), który odpowiada
  na pytania okna.
- **Czas zadania:** zakresy zachodzą na siebie (Qt 15,8–18,1 s, Tauri 17,7–18,9 s), więc trzy próby nie dowodzą
  różnicy.
- **Wynik:** na tej samej parze plików obraz i wszystkie ścieżki dźwięku mają identyczne sumy MD5.

## Różnice w działaniu

- Pytania („Nadpisać?”, „Przerwać?”) w Tauri pojawiają się wewnątrz okna, a nie jako osobne okienka.
- Tauri trzyma ustawienia w osobnym pliku `gui-tauri.json`, więc warianty się nie mieszają. WebView2 dokłada własny
  katalog danych w `%LOCALAPPDATA%\sound-matcher`.
- Z kodu okno Qt uruchamia się od razu. Okno Tauri trzeba najpierw zbudować (`uv run --group app build_app.py`).

## Budowanie Tauri

| Budowa paczki Windows | Czas |
|---|---|
| świeży klon, narzędzia już pobrane | 5 min 28 s |
| po zmianie w kodzie okna | 2 min 44 s |

Zupełnie pierwsza budowa pobiera jeszcze Windows SDK i kompiluje narzędzia, razem kilkanaście minut.

**Budowanie zajmuje dużo miejsca.** Pamięć podręczna Dockera po wszystkich próbach (oba systemy, testy na trzech
dystrybucjach) miała 30,7 GB. Plik dysku Dockera rośnie, ale sam się nie zmniejsza, nawet po usunięciu danych.

### Dokąd uciekło miejsce i jak je odzyskać

| | Plik `docker_data.vhdx` | Dane w środku |
|---|---|---|
| wieczór przed pracą nad Tauri | 25,5 GB | nie zmierzono |
| po wszystkich budowach i usunięciu pamięci podręcznej | 47,8 GB | 14,8 GB |
| po odzyskaniu miejsca | 16,9 GB | 14,8 GB |

Na dysku `C:` przed pracą było 22 GB wolnego, po budowach 8 GB, a po odzyskaniu 44,7 GB. Plik zmalał poniżej stanu
wyjściowego, bo oddał też wolne bloki sprzed tej pracy.

Przepis (PowerShell, bez uprawnień administratora, Ubuntu w WSL może dalej działać):

1. Opcjonalnie usuń zbędną pamięć podręczną: `docker builder prune` (dotyczy wszystkich projektów).
2. Oznacz wolne bloki w dysku Dockera:

   ```
   wsl -d docker-desktop fstrim -v /mnt/docker-desktop-disk
   ```

3. Zamknij Docker Desktop: ikona w zasobniku, „Quit Docker Desktop”. Po zamknięciu plik maleje sam.

Osobne kompaktowanie (`diskpart`, `CompactVirtualDisk`) nic już po tych krokach nie dodało.

## Jak mierzyłem

Windows 11, 8 wątków, 16 GB RAM. Obie paczki świeżo rozpakowane na tym samym komputerze.

- **Start:** od uruchomienia programu do widocznego okna, po 5 uruchomień. „Pierwszy start” to pojedynczy pomiar,
  „kolejny” to mediana wszystkich pięciu.
- **Pamięć:** pamięć prywatna okna i jego procesów potomnych. W spoczynku po 5 s bezczynności, mediana. Pierwszy
  pomiar Tauri odrzuciłem, bo objął przypadkiem procesy Dockera.
- **Zadanie:** po 3 próby na przemian na sztucznej parze plików ok. 4 min, z 2 lukami i kodowaniem dźwięku.
  Oknem sterował automat.

## Czego nie zmierzono

- Prawdziwych filmów. Wszystkie próby są na sztucznych plikach.
- Płynności osi czasu i czasu odczytu pliku w Qt. W Tauri oś czasu trzyma 60 klatek na sekundę, a odczyt wybranego
  pliku trwa 0,1–0,3 s.
- Czasu budowania paczki Qt.
- Zużycia pamięci na Linuksie.
