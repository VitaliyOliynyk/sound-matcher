# Sound Matcher

Dopasowuje ścieżkę dźwiękową z jednego pliku (np. polski dubbing z wersji 720p) do obrazu z innego pliku
(np. wydania 4K). Program sam ustala, jak przesunąć, przyspieszyć albo pociąć dźwięk, żeby zgadzał się
z obrazem. Wynikiem jest plik MKV:

- obraz jest skopiowany bez ponownej kompresji (zwykły mux; zachowane HDR10 i Dolby Vision);
- dopasowana ścieżka staje się **audio #1** i ścieżką domyślną;
- pozostałe ścieżki audio, napisy, rozdziały i okładka zostają, przesunięte o jedno miejsce dalej.

Ma okno i wersję konsolową; obie robią to samo. Działa na Windows i Linuksie. Obsługuje MKV, MP4, AVI
i wszystko inne, co czyta ffmpeg, w tym dźwięk wielokanałowy (5.1, 7.1).

## Szybki start: program z oknem, bez Pythona

Dla użytkownika, który dostał gotową paczkę `sound-matcher-0.3.1-tauri-windows-x64.zip`
(Linux: `sound-matcher-0.3.1-tauri-linux-x64.tar.gz`). Python i uv nie są potrzebne.

1. **Rozpakuj całe archiwum** do wybranego katalogu, np. na Pulpit.
2. **Zainstaluj ffmpeg**, jeśli go nie masz. W programie Terminal albo PowerShell:

   ```
   winget install --id Gyan.FFmpeg -e
   ```

   W Ubuntu i Debianie razem z biblioteką okna: `sudo apt install ffmpeg libwebkit2gtk-4.1-0`.
   Jeśli ffmpeg leży w zwykłym katalogu, program przy pierwszym uruchomieniu pozwoli ten katalog wskazać.
3. **Uruchom `sound-matcher-gui.exe`** (Linux: `./sound-matcher-gui`). Windows może pokazać okno „System Windows
   ochronił ten komputer”, bo program nie ma podpisu cyfrowego: „Więcej informacji”, potem „Uruchom mimo to”.
4. **Przeciągnij do okna dwa pliki**, kliknij „Dodaj parę”, a potem „Start”. Wynik trafia do katalogu `out`
   obok pliku z obrazem.

Ta sama instrukcja jest w paczce jako `INSTRUKCJA.txt`. Jak zbudować paczkę: [krok 2](#2-paczki-w-dist-opcjonalnie).

Okno rysuje przeglądarka wbudowana w system. Na Windows to WebView2: ma go Windows 11 i aktualny Windows 10
(gdyby go brakowało, [instaluje się osobno](https://developer.microsoft.com/microsoft-edge/webview2)). Paczka dla Linuksa
działa od Ubuntu 22.04 i Debiana 12 (glibc 2.35, WebKitGTK 4.1).

Dalsza część dotyczy uruchamiania z kodu.

## Wymagania

- [uv](https://docs.astral.sh/uv/getting-started/installation/), menedżer projektów Pythona. Python
  (3.11 lub nowszy) i biblioteki (`numpy`, `scipy`) uv pobiera sam, w wersjach zapisanych w `uv.lock`.
- ffmpeg i ffprobe. Program szuka ich w tej kolejności:
  1. opcja `--ffmpeg-dir` (w oknie: pole „Katalog z ffmpeg”);
  2. zmienna środowiskowa `SOUND_MATCHER_FFMPEG`;
  3. `c:\soft-bez-instalacji\ffmpeg-full\bin`;
  4. `PATH`.
- git, jeśli program pobierasz z repozytorium.
- [Docker](https://docs.docker.com/get-started/get-docker/), tylko do zbudowania okna.

## Instalacja

Kroki wykonuje się po kolei. Polecenia można wklejać bez zmian (PowerShell, cmd, Linux).

### 1. Kod programu

Z repozytorium:

```
git clone https://github.com/VitaliyOliynyk/sound-matcher.git
cd sound-matcher
```

albo z paczki `sound-matcher-0.3.1.zip` (powstaje w kroku 2): rozpakować i wejść do katalogu
`sound-matcher-0.3.1`.

W tym katalogu konsola działa od razu:

```
.\sound-matcher.bat --version
```

Na Linuksie: `./sound-matcher --version`. Przy pierwszym uruchomieniu uv tworzy obok `.venv` i instaluje
wszystko, czego program potrzebuje. Kolejne uruchomienia startują od razu.

To wystarczy, żeby korzystać z [konsoli](#konsola). [Okno](#okno) trzeba najpierw zbudować (krok 2).

### 2. Paczki w `dist/` (opcjonalnie)

Katalogu `dist/` nie ma w repozytorium. Paczki buduje się w katalogu repozytorium (w paczce ZIP nie ma
skryptów `build_*.py` ani kodu okna).

**Gotowy program dla użytkownika bez Pythona** (potrzebny uruchomiony Docker):

```
uv run --group app build_app.py
```

Na Windows powstaje `sound-matcher-0.3.1-tauri-windows-x64.zip` z katalogiem, w którym są `sound-matcher-gui.exe` (okno),
`sound-matcher.exe` (konsola), biblioteki i `INSTRUKCJA.txt`. ffmpeg nie wchodzi do paczki.
Okno kompiluje Docker, więc Rust, Node ani Visual Studio nie są potrzebne. Pierwsza budowa pobiera od Microsoftu
biblioteki Windows SDK (jej uruchomienie oznacza zgodę na [ich licencję](https://go.microsoft.com/fwlink/?LinkId=2086102))
i trwa kilkanaście minut; następne 1–3 minuty. Docker trzyma w tym celu kilka GB pamięci podręcznej
(podgląd: `docker system df`, usunięcie całej, także innych projektów: `docker builder prune -a`).

Po tej budowie okno działa też wprost z kodu, z bieżącą wersją konsoli:

```
.\sound-matcher-gui.bat
```

Na Linuksie: `./sound-matcher-gui`.

Skrypt robi paczkę dla systemu, na którym działa. Paczkę dla Linuksa buduje też sam Docker, także na Windows:

```
docker build --target app --output dist .
```

**Konsola do uruchamiania przez uv:**

```
uv run build_dist.py
```

Skrypt tworzy w `dist/` dwa pliki i na końcu wypisuje polecenie instalacji z kroku 3:

- **`sound-matcher-0.3.1.zip`**: katalog `sound-matcher-0.3.1/` z tym, co potrzebne do uruchomienia:
  kod konsoli (`sound_matcher/`), jej launchery, `pyproject.toml`, `uv.lock` i ten README. Bez okna, testów i plików
  deweloperskich. Końce linii są ujednolicone (CRLF dla `.bat`, LF dla reszty), a skrypty dla Linuksa mają
  w archiwum prawo do wykonywania. Tę paczkę przekazuje się komuś, kto ma uv, ale nie klonuje repozytorium.
- **`sound_matcher-0.3.1-py3-none-any.whl`**: paczka do `uv tool install` (krok 3).

0.3.1 to wersja z `pyproject.toml`. Paczki powstają z kopii roboczej: jeśli pliki, które do nich trafiają,
mają niezacommitowane zmiany, skrypt to zaznacza.

### 3. Polecenie w całym systemie (opcjonalnie)

Z pliku wheel z kroku 2:

```
uv tool install dist/sound_matcher-0.3.1-py3-none-any.whl
```

albo bez budowania paczek, w katalogu z kodem (repozytorium albo rozpakowany ZIP):

```
uv tool install .
```

Potem `sound-matcher` działa z dowolnego katalogu:

```
sound-matcher --version
```

Jeśli system nie znajduje polecenia, `uv tool update-shell` dopisuje katalog narzędzi uv do `PATH`.
Potem trzeba otworzyć nowe okno terminala.

## Okno

1. **Dodaj parę.** Przeciągnij do okna dwa pliki naraz albo kliknij „Dodaj parę”. Większy plik jest uznawany
   za obraz; można je zamienić. W tym samym oknie wybiera się ścieżkę audio i nazwę wyniku. Kilka par naraz
   dodaje lista CSV (przycisk albo przeciągnięcie), taka sama jak w [trybie wsadowym](#tryb-wsadowy-lista-csv).
2. **Ustaw opcje** w panelu po prawej, jeśli domyślne nie pasują. Dotyczą wszystkich par i są pamiętane.
   Katalog wynikowy to domyślnie `out` obok pliku z obrazem.
3. **Start** uruchamia po kolei pary, które nie mają jeszcze wyniku. „Tylko analiza” pokazuje dopasowanie
   bez zapisywania pliku. Menu pod prawym przyciskiem myszy uruchamia same zaznaczone pary, dwuklik edytuje parę.
4. **Przerwij** kończy bieżącą parę i usuwa niedokończony plik. Pozostałe pary czekają na następny „Start”.

Pod listą są szczegóły zaznaczonej pary. **Oś czasu** pokazuje dwa paski: obraz i użyty dźwięk, połączone tak,
jak zostały dopasowane. Szare fragmenty to luki (zostaje w nich oryginalny dźwięk), kreskowane mają niską pewność,
a czerwona linia oznacza rozjazd powyżej 40 ms zmierzony w gotowym pliku. Kółko myszy przybliża, przeciąganie
przesuwa, kliknięcie zaznacza fragment w tabeli. Zakładka „Dziennik” ma pełny raport, taki jak w konsoli.

Jeśli wynik już istnieje, program pyta raz przed startem, czy go nadpisać, czy pominąć.
Pary „Do sprawdzenia” znaczą to samo co w [podsumowaniu listy](#tryb-wsadowy-lista-csv).

## Konsola

Składnia:

```
.\sound-matcher.bat <źródło dźwięku> <plik z obrazem> [katalog wynikowy] [opcje]   (Windows)
./sound-matcher     <źródło dźwięku> <plik z obrazem> [katalog wynikowy] [opcje]   (Linux)
.\sound-matcher.bat <lista.csv> [katalog wynikowy] [opcje]                         (tryb wsadowy)
sound-matcher <…>                                                                  (po instalacji z kroku 3)
uv run sound-matcher <…>                                                           (w katalogu repozytorium)
```

Przykład:

```
.\sound-matcher.bat "in\Film PL.720p.mkv" "in\Film.2160p.DV.mkv"
```

Wynik dostaje nazwę pliku z obrazem (z rozszerzeniem `.mkv`) i trafia do katalogu wynikowego
(domyślnie `out` w katalogu bieżącym; powstaje sam). Gdyby nazwa pokryła się z plikiem wejściowym,
dostaje końcówkę `.matched.mkv`.

**Menu.** Uruchomienie bez argumentów otwiera menu. Pozycja 1 przełącza tryb: pojedynczy plik albo
lista CSV.

```
 1. Tryb: pojedynczy plik                     1. Tryb: lista CSV
 2. Źródło audio                              2. Lista CSV: in\lista.csv (5 par)
 3. Plik z obrazem                            3. Katalog wynikowy
 4. Katalog wynikowy                          4. Force
 5. Force (pomiń skrót „równa długość”)       5. Kodek, gdy trzeba kodować
 6. Kodek, gdy trzeba kodować                 6. Tylko analiza (raport)
 7. Tylko analiza (raport)                    7. Uruchom
 8. Uruchom                                   0. Wyjście
 0. Wyjście
```

Pliki (także listę CSV) można wskazać numerem z listy (bieżący katalog i `in\`) albo wkleić ścieżkę.

### Tryb wsadowy (lista CSV)

Wiele par plików naraz. Każdy wiersz listy to jedna para: **kolumna 1 to źródło dźwięku, kolumna 2 to
plik z obrazem**. Separator: przecinek albo średnik.

```
źródło;obraz
in\Film PL.720p.mkv;in\Film.2160p.DV.mkv
in\Serial S01E01 PL.mp4;in\Serial.S01E01.2160p.mkv
# wiersze zaczynające się od # są pomijane
```

```
.\sound-matcher.bat lista.csv out
```

- Separator jest rozpoznawany sam. Przy średniku nazwy z przecinkami (`Film, The.mkv`) nie wymagają
  cudzysłowu; przy przecinku trzeba je ująć w `"…"`.
- Nagłówek jest opcjonalny: pierwszy wiersz bez nazw plików (np. `źródło;obraz`) jest pomijany.
  Puste wiersze też.
- Lista może pochodzić z Excela: działa zarówno „CSV UTF-8”, jak i zwykły „CSV” (kodowanie Windows-1250).
- Ścieżki względne są liczone od katalogu, w którym leży lista, a gdy tam pliku nie ma, od katalogu bieżącego.
- Przed startem program sprawdza całą listę: brakujące pliki, złą liczbę kolumn i dwie pary, które
  zapisałyby ten sam plik wynikowy. Wszystkie problemy wypisuje naraz, z numerami wierszy.
- Opcje (`--force`, `--codec`, `--analyze-only` itd.) dotyczą wszystkich par. `-o/--name` nie działa
  z listą: nazwy wyników pochodzą od plików z obrazem.
- **Gotowe wyniki są pomijane.** Ponowne uruchomienie tej samej listy (np. po przerwaniu) robi tylko
  to, czego jeszcze nie ma. `-y` nadpisuje wszystko; menu pyta o to raz dla całej listy.
- Błąd jednej pary nie zatrzymuje listy. Ctrl+C kończy listę na bieżącej pozycji.
- Na końcu jest podsumowanie: każda para ze statusem, trybem zapisu, czasem i wynikiem pomiaru
  synchronizacji. Pary z fragmentami o niskiej pewności albo z rozjazdem powyżej 40 ms są oznaczone
  **DO SPRAWDZENIA**.
- Kod wyjścia: 0, gdy nie było błędów (pominięte pary to nie błąd), 1 przy błędzie którejkolwiek pary,
  130 po Ctrl+C.

### Opcje

| Opcja | Znaczenie |
|---|---|
| `-o, --name NAZWA` | nazwa pliku wynikowego |
| `--force` | zawsze analizuj, nawet gdy długości plików są równe |
| `--analyze-only` | tylko raport dopasowania, bez zapisu |
| `--codec auto\|aac\|ac3\|eac3\|flac` | kodek, gdy trzeba kodować (domyślnie `auto`) |
| `--bitrate 640k` | bitrate kodowania (domyślnie wg kodeka i liczby kanałów) |
| `--reencode` | koduj nawet wtedy, gdy wystarczyłoby kopiowanie |
| `--fill-gaps original\|silence` | czym wypełnić fragmenty obrazu, których nie ma w źródle (domyślnie oryginalnym dźwiękiem) |
| `--src-track N` | która ścieżka audio źródła (domyślnie 0) |
| `--ref-track N` | która ścieżka pliku z obrazem służy za wzorzec (domyślnie wybór automatyczny) |
| `--lang`, `--title` | język i tytuł nowej ścieżki (język domyślnie ze źródła, a gdy nieokreślony: `pol`) |
| `--keep-sub-defaults` | nie zdejmuj flagi „domyślne” z napisów |
| `--tolerance S` | próg równości długości plików w sekundach (domyślnie 0.5) |
| `--max-shift S` | największa zmiana przesunięcia między fragmentami (domyślnie 300 s) |
| `--no-verify` | pomiń końcową weryfikację synchronizacji |
| `-y, --overwrite` | nadpisz istniejący plik wynikowy (lista CSV: bez `-y` gotowe wyniki są pomijane) |
| `--ffmpeg-dir` | katalog z ffmpeg i ffprobe |
| `--events json` | zdarzenia w JSON zamiast raportu ([opis](#dane-dla-innych-programów---events-json)) |
| `--serve json` | odpowiedzi na pytania innego programu ([opis](#pytania-innych-programów---serve-json)) |

### Dane dla innych programów (`--events json`)

Z tym przełącznikiem program zamiast raportu wypisuje na stdout zdarzenia, po jednym obiekcie JSON w linii.
Z tego samego trybu korzysta okno. Działa dla jednej pary, nie dla listy CSV.

```
.\sound-matcher.bat "in\Film PL.720p.mkv" "in\Film.2160p.DV.mkv" --events json
```

| `event` | Kiedy | Pola |
|---|---|---|
| `hello` | zawsze pierwsza linia | `protocol` (wersja protokołu, teraz 1), `version` |
| `progress` | w trakcie | `stage`: `probe`, `decode_source`, `decode_target`, `scan`, `match`, `mux`, `verify`; `fraction` od 0 do 1 albo `null` |
| `log` | w trakcie | `text`: linia raportu |
| `analysis` | po dopasowaniu | `speed`, `ref_track`, `reliable_ratio`, czasy trwania i `pieces`: odcinki z czasem w obrazie i w źródle |
| `verified` | po pomiarze wyniku | `median_ms`, `p95_ms`, `drifts`: odcinki z rozjazdem powyżej 40 ms |
| `finished`, `failed`, `cancelled` | zawsze ostatnia linia | `mode` (`shortcut`, `copy`, `encode`, `analysis`) i `output`; `message`; brak |

Linia `cancel` na stdin przerywa pracę i usuwa niedokończony plik. Tak samo działa zamknięcie potoku stdin,
czyli zniknięcie programu, który uruchomił zadanie. Kody wyjścia są takie jak zwykle (0, 1, 130).

### Pytania innych programów (`--serve json`)

W tym trybie konsola jest stałym procesem, który odpowiada na pytania z stdin. Okno dowiaduje się od niego,
co jest w pliku i jakich argumentów użyć, więc nie powtarza reguł programu u siebie. Jedna linia to jedno pytanie
`{"id": 1, "method": "probe", "params": {"path": "…"}}` i jedna odpowiedź: `{"id": 1, "result": …}` albo
`{"id": 1, "error": "…"}`. Odpowiedzi mogą przyjść w innej kolejności. Koniec stdin kończy program.

| `method` | Parametry | Odpowiedź |
|---|---|---|
| `hello` | brak | `version`, opcje domyślne, kodeki, rozszerzenia plików, progi ostrzeżeń |
| `tools` | `ffmpeg_dir` | katalog, z którego program weźmie ffmpeg, albo `null` |
| `probe` | `path`, `ffmpeg_dir` | czas trwania, rozmiar, wideo, HDR i ścieżki audio pliku |
| `read_csv` | `path` | lista par z pliku CSV |
| `plan` | `pairs`, `options` | dla każdej pary ścieżka wyniku, czy już istnieje, i argumenty dla `--events json` |

## Tryby zapisu

1. **Skrót: równe długości.** Gdy pliki mają tę samą długość (różnica ≤ 0.5 s), program robi zwykły mux
   i nie analizuje dźwięku. `--force` (albo punkt 4 w menu) wymusza pełną analizę.
2. **Kopiowanie.** Gdy wystarczy samo przesunięcie, dźwięk jest kopiowany bez żadnej zmiany, także DTS,
   DTS-HD MA, TrueHD i Atmos.
3. **Kodowanie.** Gdy potrzebne są cięcia, luki albo zmiana prędkości, nowa ścieżka jest kodowana.
   Tryb `auto` zostaje przy rodzinie kodeka źródła:

| Źródło | `auto` koduje do |
|---|---|
| AC3 | AC3 (5.1: 640k, 2.0: 384k) |
| E-AC3 | E-AC3 (5.1: 768k, 2.0: 256k) |
| DTS | AC3 640k (ffmpeg nie ma dobrego kodera DTS) |
| bezstratne (TrueHD, DTS-HD MA, FLAC, PCM) | FLAC |
| pozostałe (AAC, MP3, …) | AAC (2.0: 256k, 5.1: 512k) |

Kodery AC3 i E-AC3 obsługują najwyżej 5.1, więc źródło 7.1 jest wtedy miksowane do 5.1. Program ostrzega,
gdy kodowanie usuwa Dolby Atmos albo zamienia dźwięk bezstratny na stratny. Liczba kanałów źródła
zostaje zachowana; stereo nie jest sztucznie rozkładane na 5.1.

## Co trafia do pliku wynikowego

- Główne wideo celu (kopia), potem nowa ścieżka jako audio #1 (domyślna), potem oryginalne ścieżki audio
  w dotychczasowej kolejności, napisy, załączniki i okładka.
- Napisy z formatów, których MKV nie przyjmuje (`mov_text` z MP4), są zamieniane na SRT.
- Z napisów zdejmowana jest flaga „domyślne” (flaga „forced” zostaje), bo napisy domyślne w innym języku
  włączałyby się same przy polskiej ścieżce.
- Okładka zostaje załącznikiem MKV, a nie drugą ścieżką wideo.
- Dźwięk leży w pliku tuż obok obrazu z tej samej chwili, więc odtwarzacz sieciowy (Plex, Chromecast, telewizor)
  nie musi wczytywać filmu daleko naprzód. Wyjątek: plik z obrazem `.ts`, `.m2ts`, `.mpg` lub `.ogm`, w którym
  napisy mają przerwę dłuższą niż 5 minut. Taki plik najlepiej najpierw przepakować do MKV.
- Po zapisie program sprawdza, czy zachowały się HDR10 i Dolby Vision.
- Zapis idzie do pliku `.part.mkv`, który na końcu zastępuje wynik. Jeśli stary wynik jest otwarty
  w innym programie (np. odtwarzaczu), nowy zostaje zapisany jako `.new.mkv`.

## Raport i weryfikacja

Raport pokazuje mapę dopasowania: dla każdego fragmentu obrazu, skąd w źródle pochodzi dźwięk,
z jakim przesunięciem i jaką pewnością. Fragmenty o niskiej pewności są oznaczone do ręcznego sprawdzenia.
Luki, czyli fragmenty obrazu bez odpowiednika w źródle, są wypisane osobno.

Na końcu program mierzy synchronizację gotowego pliku i podaje medianę oraz 95. percentyl rozjazdu.
Wskazuje też konkretne odcinki, w których rozjazd przekracza 40 ms.

## Dla deweloperów

Polecenia uruchamia się w katalogu repozytorium:

| Polecenie | Co robi |
|---|---|
| `uv sync` | tworzy `.venv` z konsolą (tryb edytowalny), bibliotekami i narzędziami testowymi |
| `uv run sound-matcher …` | uruchamia konsolę z kodu w repozytorium |
| `uv run pytest` | uruchamia testy konsoli |
| `docker build --target window-tests .` | testy okna: typy i testy widoku, `clippy` i testy programu w Rust |
| `docker build --target app-tests .` | buduje paczkę dla Linuksa i sprawdza ją w prawdziwym oknie: pełny przebieg, przerwanie, ustawienia |
| `uv run build_dist.py`, `uv run --group app build_app.py` | budują paczki w `dist/` (opis: [Instalacja](#instalacja), krok 2) |
| `uv version --bump minor` | podnosi wersję w `pyproject.toml` (`patch`, `minor`, `major`); potem trzeba ją poprawić w README, `gui/package.json` i `gui/src-tauri/Cargo.toml` (pilnuje tego test) |
| `uv lock --upgrade` | aktualizuje wersje bibliotek w `uv.lock` |

Z Node (24 lub nowszy) nad widokiem okna pracuje się bez Dockera, w katalogu `gui/`: `npm ci`, potem `npm run dev`
(podgląd w przeglądarce na danych przykładowych), `npm test` i `npm run check`.

### Budowa kodu

Okno i konsola to osobne programy, które rozmawiają tylko liniami JSON. Rdzeń nie wie o oknie.

```
gui/src/ui  →  gui/src/core  →  port Backend  →  gui/src/backend  →  gui/src-tauri  →  sound-matcher
 (Svelte)      (TypeScript)     (interfejs)      (Tauri, atrapa)       (Rust)         (--events, --serve)
```

- `events.py`: zdarzenia zadania. `run_job(opts, log, emit)` zgłasza je funkcji `emit`, a kto słucha
  (konsola, proces roboczy, test), decyduje wywołujący. Słuchacz przerywa zadanie wyjątkiem `JobCancelled`.
- `worker.py`, `protocol.py`: tryb `--events json`, czyli zdarzenia zapisane jako linie JSON.
- `service.py`: tryb `--serve json`, czyli pytania okna do rdzenia.
- `gui/src/core/`: cała logika okna bez Svelte, Tauri i przeglądarki. `queue.ts` uruchamia pary po kolei,
  `controller.ts` łączy listę, kolejkę i ustawienia, a `app.ts` to polecenia, które woła widok. O zmianach
  powiadamia `observable.ts`.
- `gui/src/core/backend.ts`: porty, czyli wszystko, czego okno potrzebuje od systemu. `gui/src/backend/tauri.ts` je
  spełnia, a `fake.ts` zastępuje w testach i podglądzie.
- `gui/src/ui/`: komponenty, które tylko pokazują stan.
- `gui/src-tauri/`: procesy, okna wyboru plików i ustawienia. Nie zna reguł programu, tylko przekazuje linie.

Okno uruchamia konsolę jako osobny proces na każdą parę. Dzięki temu obliczenia go nie blokują, a błąd albo
przerwanie jednej pary nie wpływa na resztę.

### Testy

Testy generują sygnały i pliki testowe same (MKV, MP4, AVI, stereo i 5.1), więc nie potrzebują
żadnych materiałów z zewnątrz. Testy okna używają atrapy systemu (`gui/src/backend/fake.ts`), a testy programu
w Rust udawanych procesów.

### Docker (Linux)

```
docker build -t sound-matcher .
docker run --rm sound-matcher                                    # testy konsoli
docker build --target window-tests .                             # testy okna
docker run --rm -it -v "$PWD/in:/data/in" -v "$PWD/out:/data/out" -w /data sound-matcher \
    sound-matcher-run "in/zrodlo.mp4" "in/obraz.mkv" out
```

## Jak działa dopasowanie

### Pomysł

Dwie wersje tego samego filmu różnią się dialogami (inny język), ale mają wspólną muzykę i efekty dźwiękowe:
uderzenia, kroki, wybuchy, akordy. Program porównuje właśnie te zdarzenia. Robi więc to samo, co człowiek
w edytorze audio, gdy układa dwa spektrogramy jeden pod drugim i przesuwa je, aż charakterystyczne
„pionowe kreski” się pokryją.

### 1. Odcisk dźwięku

Oba dźwięki są dekodowane do mono, 16 kHz. Oś czasu zgadza się z kontenerem: jeśli dźwięk w pliku
zaczyna się później niż obraz, na początku jest cisza. Co 10 ms liczony jest spektrogram podzielony na
40 pasm częstotliwości (60–7000 Hz, gęściej w niskich, tak jak słyszy ucho).

Z energii w pasmach program wyciąga **onsety**, czyli miejsca, w których dźwięk w danym paśmie nagle
narasta: początek nuty, uderzenie, trzaśnięcie drzwi. Każde pasmo jest osobno normalizowane. Dzięki temu
nie ma znaczenia, że jedna wersja jest głośniejsza, ma inny korektor albo inny kodek. Liczy się tylko,
*kiedy* coś się dzieje.

Obok wersji dokładnej (10 ms, 40 pasm) powstaje wersja zgrubna (50 ms, 8 pasm). Służy do szybkiego
przeszukiwania dużych zakresów.

### 2. Prędkość i ścieżka wzorcowa

Wersje bywają odtwarzane z inną prędkością. Przy przeniesieniu z kina na telewizję PAL obraz i dźwięk
przyspiesza się o ok. 4%, a przy przejściu między 23.976 a 24 kl./s o 0.1%. Program sprawdza prędkości
od 0.93 do 1.07 co 0.1% oraz wartości standardowe. Dla każdej dopasowuje całe nagrania naraz i wybiera
tę, przy której zgodność jest najwyraźniejsza.

Sztuczka: żeby „przyspieszyć” źródło, nie trzeba go przeliczać. Wystarczy udawać, że ma inną
częstotliwość próbkowania, i odpowiednio przeskalować oś czasu i oś częstotliwości odcisku. To dokładnie
odpowiada temu, co później zrobi resampling.

Jeśli plik z obrazem ma kilka ścieżek audio, każda jest sprawdzana. Wzorcem zostaje ta, z którą źródło
pasuje najwyraźniej. Zwykle to oryginał, bo cudzy dubbing bywa sam nie najlepiej zsynchronizowany.

### 3. Dopasowanie kawałkami

Film nie musi być przesunięty o jedną wartość. Wersje różnią się czołówkami, napisami końcowymi,
pojedynczymi klatkami przy cięciach scen. Dlatego obraz dzielony jest na **okna po 12 s** (co 3 s).
Każde okno szuka swojego miejsca w źródle w zakresie ±5 minut. Miarą zgodności jest współczynnik
korelacji (0 = brak związku, 1 = identyczne).

Z każdego okna zostaje kilka najlepszych kandydatów na przesunięcie. Kandydaci powtarzający się
w wielu oknach tworzą listę możliwych przesunięć dla całego filmu.

### 4. Spójna trasa (algorytm Viterbiego)

Pojedyncze okno może się pomylić, np. gdy ten sam motyw muzyczny wraca kilka razy. Program nie wybiera
więc najlepszego kandydata dla każdego okna osobno. Szuka **całej trasy** przez film: każde okno dostaje
jedno przesunięcie, a każda zmiana przesunięcia między sąsiednimi oknami kosztuje „karę”.

Przypadkowe, pojedyncze dopasowanie nie opłaca się. Prawdziwa zmiana, potwierdzona przez kilka kolejnych
okien, już tak. Tak samo planuje się trasę z jak najmniejszą liczbą przesiadek.

### 5. Doprecyzowanie

Dla każdego okna przesunięcie jest liczone jeszcze raz, w pełnej rozdzielczości (10 ms), w zakresie
±0.4 s wokół wyniku zgrubnego. Wierzchołek dopasowania jest wyznaczany interpolacją, co daje dokładność
rzędu milisekund.

Okna o zbyt słabej zgodności (sam dialog, cisza) są pomijane. Nie psują wyniku, tylko nie biorą udziału
w decyzjach.

### 6. Korekta prędkości

Jeśli prędkość jest dobrana dobrze, przesunięcia w obrębie jednego fragmentu są stałe. Jeśli rosną albo
maleją, prędkość jest trochę nietrafiona. Program mierzy ten wspólny „spadek” we wszystkich fragmentach,
poprawia prędkość i powtarza dopasowanie (najwyżej 5 rund). Prędkość jest przyciągana do wartości
standardowej (np. dokładnie 24/23.976) tylko wtedy, gdy różnica dałaby mniej niż 4 ms rozjazdu na cały
film.

Ostatnia runda nigdy nie zmienia prędkości: przesunięcia fragmentów muszą pochodzić z pomiarów przy tej
samej prędkości, z którą dźwięk zostanie złożony.

### 7. Porządkowanie fragmentów

- **Za słabe fragmenty** (mało pewnych okien) są doklejane do sąsiadów.
- **Czas źródła nie może się cofać.** Fragment, który używałby drugi raz materiału wykorzystanego już
  wcześniej (np. powtórzona muzyka), jest odrzucany.
- **Schodki są rozdzielane.** Jeśli w obrębie fragmentu przesunięcie skacze o 20 ms lub więcej (np. jedna
  brakująca klatka), fragment dzielony jest na dwa. Zgrubne okna tego nie widzą, a 30–40 ms już psuje
  zgodność ruchu ust.

### 8. Granice

Między dwoma fragmentami program szuka dokładnego miejsca zmiany. Klatka po klatce sprawdza, czy pasuje
pierwsze, czy drugie przesunięcie, i wybiera punkt, który daje najwięcej wspólnych onsetów po obu stronach.
Liczą się tylko wspólne zdarzenia: cisza w obu plikach nie „pasuje” sama do siebie.

- **Obraz ma mniej materiału** (scena skrócona): w tym miejscu źródło przeskakuje do przodu.
- **Obraz ma więcej materiału** (dodatkowe klatki, scena): powstaje luka o długości równej różnicy
  przesunięć. Wypełnia ją oryginalny dźwięk pliku z obrazem albo cisza (`--fill-gaps`). Luki krótsze
  niż 50 ms są pomijane.
- **Początek i koniec:** pierwszy i ostatni fragment sięgają tak daleko, jak pozwala źródło. Dalej
  jest luka.

### 9. Składanie dźwięku

Każdy fragment jest wycinany ze źródła z dokładnością do próbki. Gdy prędkość się różni, dźwięk jest
przeliczany resamplerem wysokiej jakości (soxr): przyspiesza razem ze zmianą tonu, jak przy szybszym
odtwarzaniu taśmy. Nie ma rozciągania czasu, więc nie ma jego artefaktów, a zmiana tonu przy 0.1% to
niesłyszalne 2 centy.

Na łączeniach są 10-milisekundowe wyciszenia, żeby nie było trzasków. Długość każdego fragmentu jest
ustalana co do próbki, więc drobne błędy się nie sumują.

Przy samym przesunięciu dźwięk jest tylko kopiowany. Niektóre kodeki po przycięciu przesuwają się o kilka
lub kilkadziesiąt milisekund (np. AAC przez „priming” kodera), dlatego program mierzy wynik i w razie
potrzeby koryguje znaczniki czasu.

### 10. Weryfikacja

Gotowy plik jest sprawdzany tą samą metodą: nowa ścieżka jest porównywana z oryginalną ścieżką wzorcową
*w tym samym pliku*, okno po oknie. Dla orientacji, według zaleceń ITU (BT.1359) widzowie zauważają
dźwięk wyprzedzający obraz o ok. 45 ms i opóźniony o ok. 125 ms. Wyniki rzędu kilku milisekund są więc
z dużym zapasem.

### Przykłady z praktyki

- **Odcinek serialu (PL vs. EN):** prędkość ta sama, ale czołówka, plansza tytułowa i reszta odcinka mają
  różne przesunięcia (+0.37 s, +0.57 s, +1.08 s), a polska wersja ma dłuższą końcówkę. Zwykłe rozciągnięcie
  do długości obrazu rozjechałoby się pod koniec o pół minuty.
- **Film 720p PL vs. 2160p:** prędkość różna o 0.1% (24 vs. 23.976 kl./s), a wersja 4K ma przy cięciach scen
  kilkanaście krótkich fragmentów (zwykle 0.6–1.8 s), których brak w polskiej.
- **Film 1080p PL vs. 2160p:** prędkość ta sama, ponad 30 krótkich różnic przy cięciach scen; 95% pomiarów
  końcowej weryfikacji w granicach 1.5 ms.

### Ograniczenia

- Potrzebna jest wspólna muzyka lub efekty. Fragmenty, w których obie wersje się różnią (inne napisy
  końcowe, inna piosenka), nie mają czego porównać i są oznaczane jako niepewne.
- W bardzo cichych scenach z samym dialogiem pomiar jest słabszy; tam program opiera się na sąsiednich,
  pewnych fragmentach.
- Przy dźwięku rozciągniętym w czasie bez zmiany tonu (time-stretch) dopasowanie działa, ale składanie
  zawsze zmienia prędkość razem z tonem.
