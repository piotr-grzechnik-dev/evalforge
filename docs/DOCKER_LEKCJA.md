# Docker na przykładzie evalforge

Czytaj tę lekcję obok Dockerfile i docker-compose.yml. Polecenia wykonuj na komputerze z działającym Dockerem. Podczas przygotowania wzorca nie budowano obrazu. Pierwszą rzeczywistą weryfikację zapewni zadanie `docker` w GitHub Actions po publikacji.

## Co właściwie uruchamiamy

**Obraz** to Python, zainstalowana aplikacja, jej zależności i przykładowe dane. **Kontener** to uruchomiony egzemplarz obrazu. **Dockerfile** opisuje budowę obrazu. **Compose** zapisuje ustawienia uruchomienia, które inaczej podawalibyśmy przy każdym `docker run`.

Evalforge jest programem CLI, nie serwerem. Czyta lokalne odpowiedzi demonstracyjne, sprawdza dziesięć przykładów, zapisuje raport i kończy pracę. HTML otwierasz z dysku. Nie potrzebujesz portu ani konta dostawcy modeli.

## Dockerfile, linia po linii

Numery dotyczą pierwszej wersji wzorca. Po zmianach kieruj się treścią instrukcji. Puste wiersze i zwykłe komentarze porządkują plik, nie wykonują poleceń.

| Linia | Fragment | Znaczenie |
|---|---|---|
| 1 | `# syntax=docker/dockerfile:1` | Wybiera frontend BuildKit potrzebny do montowania wheels. Builder może go pobrać. |
| 3 | Komentarz o wheels | Zapowiada osobny etap budowania paczek. |
| 4 | `FROM python:3.12-slim AS builder` | Rozpoczyna etap budowy na oficjalnym Pythonie 3.12. `builder` to nazwa etapu. |
| 5 | `WORKDIR /build` | Ustawia katalog roboczy wewnątrz tego etapu. |
| 6 | `COPY pyproject.toml README.md LICENSE ./` | Dostarcza metadane wymagane do spakowania aplikacji. |
| 7 | `COPY src/ ./src/` | Kopiuje kod i szablony HTML pakietu. |
| 8 | `pip wheel ... .` | Buduje wheel projektu i zbiera wheels zależności w `/wheels`. Kropka oznacza lokalny projekt. Ten etap może pobierać paczki. |
| 10 | Komentarz o runtime | Zapowiada świeżą bazę z aplikacją i fikcyjnymi wejściami. |
| 11 | `FROM python:3.12-slim AS runtime` | Zaczyna końcowy obraz od czystej bazy. Nie dziedziczy całego `/build`. |
| 12 | `LABEL ...source=...` | Zapisuje adres repo w metadanych OCI. Niczego tam nie wysyła. |
| 13 | `...licenses="MIT"` | Opisuje licencję projektu. Biblioteki zachowują własne licencje. |
| 14 | `...title="evalforge"` | Nadaje obrazowi czytelną nazwę w metadanych. |
| 15 | `PYTHONDONTWRITEBYTECODE=1` | Wyłącza dopisywanie `.pyc` obok kodu. |
| 16 | `PYTHONUNBUFFERED=1` | Udostępnia komunikaty programu bez zbędnego buforowania. |
| 17 | `PIP_NO_CACHE_DIR=1` | Pip nie zachowuje dodatkowego cache pobranych paczek. |
| 18 | `HOME=/tmp` | Daje zapisywalny katalog domowy również przy uruchomieniu z UID hosta. |
| 20 | Komentarz o montowaniu | Wheels będą udostępnione chwilowo, bez kopiowania do warstwy końcowej. |
| 21 | `RUN --network=none --mount=...from=builder...` | Montuje wheels z pierwszego etapu, domyślnie tylko do odczytu. Wyłącza sieć dla tego kroku. |
| 22 | `pip install --no-cache-dir --no-index --find-links=/wheels evalforge` | Instaluje wyłącznie lokalne wheels. Brakująca zależność ma spowodować błąd. |
| 23 | `pip check` | Sprawdza zgodność zainstalowanych zależności. Nie dowodzi jeszcze, że raport działa. |
| 24 | `groupadd --gid 10001 app` | Tworzy grupę dla aplikacji. |
| 25 | `useradd --uid 10001 ...` | Tworzy użytkownika bez powłoki logowania i osobnego katalogu domowego. |
| 26 | `mkdir -p /app /out` | Tworzy katalog roboczy i katalog wyników. |
| 27 | `chown app:app /out` | Pozwala zapisywać do `/out` obrazu. Nie zmienia uprawnień katalogu hosta później zamontowanego w tym miejscu. |
| 28 | `WORKDIR /app` | Ustala podstawę ścieżek względnych, np. `examples/vectors.yaml`. |
| 30 | Komentarz o danych | Wyjaśnia, dlaczego kopiujemy tylko wybrane wejścia demonstracyjne. |
| 31 | `COPY examples/vectors.yaml ...` | Dodaje zestaw przykładów i fikcyjne odpowiedzi. |
| 32 | `examples/a.yaml ... ./examples/` | Dokończenie tej samej instrukcji COPY: konfiguracje porównania i cennik przykładowy. Ukośnik odwrotny przedłuża instrukcję. |
| 33 | `USER 10001:10001` | Ustawia użytkownika i grupę bez uprawnień roota. |
| 34 | `ENTRYPOINT ["evalforge"]` | Wskazuje zainstalowany CLI. Argumenty przekazywane są bez dodatkowej powłoki. |
| 35 | `CMD ["--help"]` | Domyślne argumenty. Polecenie po nazwie obrazu zastępuje CMD. |

## Dlaczego dwa etapy

Pierwszy etap przygotowuje paczki. Drugi zawiera tylko to, co potrzebne do uruchomienia: bazowy Python, zainstalowane biblioteki i wybrane dane. Narzędzia oraz pliki utworzone wyłącznie w etapie budowy nie przechodzą automatycznie do runtime.

Wheel jest plikiem instalacyjnym pakietu. W evalforge musi zawierać także szablony HTML z `src/evalforge/templates`. Sam pomyślny import Pythona tego nie sprawdzi. Dlatego CI uruchamia pełną ewaluację i wymaga powstania raportu HTML.

Montowanie BuildKit udostępnia wheels tylko na czas instalacji. Kopiowanie ich do obrazu i usunięcie w późniejszym RUN zostawiłoby ich bajty w starszej warstwie. Instalacja nie korzysta z indeksu pakietów ani sieci, lecz wcześniejsza budowa wheels i pobranie bazowego obrazu mogą jej wymagać.

## Kontekst, warstwy i cache

Kropka w `docker build -t evalforge:local .` oznacza **kontekst budowy**. `.dockerignore` usuwa z tego kontekstu środowisko wirtualne, Git, cache, sekrety i wyniki. `.gitignore` służy innemu narzędziu, nie zastępuje `.dockerignore`.

Małe obrazki przykładów pozostają w kontekście. Do runtime trafiają tylko pliki wybrane przez COPY. Prywatne dane klienta przekazujesz przez montowanie katalogu, nie dokładasz ich do obrazu.

COPY i RUN mogą tworzyć warstwy zmian plików. Zmiana źródeł unieważnia cache późniejszych kroków. ENV, USER i ENTRYPOINT opisują też konfigurację obrazu, nie każda linia oznacza duży nowy zestaw plików. `docker history evalforge:local` pokazuje historię warstw.

Tag `python:3.12-slim` i zakresy wersji zależności mogą zmieniać zawartość kolejnych budów. Wzorzec nie gwarantuje identycznego bajtowo obrazu po roku. Ścisła odtwarzalność wymagałaby utrzymywanych digestów i blokady wersji paczek.

## Co dopisuje Compose

| Ustawienie | Po co jest |
|---|---|
| `build.context` i `build.target` | Wskazują lokalny projekt oraz końcowy etap budowy. |
| `image: evalforge:local` | Nazwa lokalnego obrazu, zgodna z poleceniem build z README. |
| `pull_policy: never` | Nie pobieraj gotowego obrazu z rejestru. Najpierw zbuduj go lokalnie. |
| `user` z `LOCAL_UID` i `LOCAL_GID` | Dopasowuje uprawnienia do katalogu wyników hosta. Domyślnie 10001:10001. |
| `command` | Podaje argumenty do ENTRYPOINT: uruchom zestaw mock i zapisz wyniki w `/out`. |
| `network_mode: none` | Demonstracja nie ma dostępu do sieci. |
| `read_only: true` | Główny system plików kontenera jest tylko do odczytu. |
| `tmpfs` | Daje zapisywalne, nietrwałe `/tmp` z limitem 64 MB. |
| `cap_drop` i `security_opt` | Usuwają dodatkowe capabilities Linuksa i blokują uzyskanie nowych uprawnień przez proces. |
| `restart: "no"` | Zakończenie zadania nie uruchamia kolejnej kopii ewaluacji. |
| `volumes` | Montuje `./out` hosta jako zapisywalne `/out` w kontenerze. |
| `create_host_path: false` | Brak katalogu hosta jest błędem. Utwórz go świadomie przed uruchomieniem. |

To **bind mount**, czyli udostępniony katalog hosta, nie wolumen zarządzany przez Dockera. Usunięcie kontenera nie usuwa raportów z tego katalogu.

Po zbudowaniu obrazu uruchomienie przez Compose wygląda tak:

```bash
mkdir -p out
LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" docker compose run --rm demo
```

Wykonuj z konta użytkownika, nie roota. Zmienne podane przed poleceniem dotyczą tego uruchomienia. Compose ma tu dodatkowe ograniczenia, których prosty przykład `docker run` niżej nie włącza automatycznie.

## Pięć komend na start

### 1. Build: utwórz obraz

```bash
docker build -t evalforge:local .
```

Pierwsza budowa potrzebuje obrazów i pakietów. Niczego nie publikuje.

### 2. Run: uruchom ewaluację

```bash
mkdir -p out
docker run --name evalforge-demo --network none --user "$(id -u):$(id -g)" \
  -v "$PWD/out:/out" evalforge:local run examples/vectors.yaml --provider mock --out /out
```

Oczekiwane pliki to `out/report.html` i `out/results.json`. Nie dodajemy `--rm`, aby zachować kontener do ćwiczenia logów. Przed ponownym użyciem tej samej nazwy usuń zakończony kontener przez `docker rm evalforge-demo` albo wybierz nową nazwę. Wyniki na hoście zostają.

### 3. Logs: zobacz wynik

```bash
docker logs evalforge-demo
```

Oczekiwany komunikat to `Golden vectors: 10/10`. Kod wyjścia 0 oznacza sukces, 1 oznacza niespełnione oczekiwania zestawu, a 2 błąd wejścia lub konfiguracji. „Exited (0)” jest normalnym zakończeniem tego programu.

### 4. Exec: obejrzyj działający kontener

Nie można wykonać exec w zakończonym CLI. Na potrzeby ćwiczenia uruchom osobny proces czekający:

```bash
docker run -d --name evalforge-debug --network none --entrypoint sleep evalforge:local 600
docker exec evalforge-debug id
docker rm -f evalforge-debug
```

Oczekiwany UID/GID to 10001. Ostatnie polecenie usuwa tylko nazwany kontener diagnostyczny. Zmiany wykonane przez exec nie poprawiają Dockerfile i znikają po usunięciu kontenera.

### 5. Prune: posprzątaj świadomie

```bash
docker image prune
```

Przeczytaj pytanie Dockera przed potwierdzeniem. Polecenie usuwa nieużywane obrazy bez tagu w całym lokalnym Dockerze, nie tylko tego projektu. Nie dopisuj bez zrozumienia `-a`, `--volumes` ani `-f`. Kolejna budowa po usunięciu cache może potrwać dłużej.

## Typowe błędy

- **Brak obrazu przy Compose:** `pull_policy: never` jest celowe. Najpierw wykonaj build z nazwą `evalforge:local`.
- **Brak `out` lub Permission denied:** utwórz katalog jako zwykły użytkownik, przekaż jego UID/GID. Nie rozwiązuj problemu rootem ani `chmod 777`.
- **Raport znika:** bez montowania zapisujesz wewnątrz kontenera, który może zostać usunięty.
- **`--out report.html` przy `run`:** tutaj `--out` oznacza katalog. Osobna komenda `report` przyjmuje ścieżkę pliku.
- **Brak odpowiedzi mock:** własny zestaw musi mieć także pliki odpowiedzi wskazane w konfiguracji. Montuj cały potrzebny katalog jako tylko do odczytu.
- **Brak szablonu HTML:** sprawdź zawartość wheel i deklarację package-data. Nie maskuj błędu montowaniem całego repo do `/app`.
- **Próba otwarcia portu:** raport jest plikiem. Kontener nie uruchamia przeglądarki ani serwera.
- **„Testy zielone, więc obraz działa”:** lokalny pytest nie dowodzi poprawności obrazu. CI ma zbudować obraz, sprawdzić użytkownika, uruchomić Compose bez sieci i potwierdzić HTML oraz wynik 10/10.

Kiedy potrafisz wyjaśnić los danych wejściowych, zależności i raportu na każdym etapie, przejdź do [zadania styczniowego](ZADANIE_STYCZEN.md).
