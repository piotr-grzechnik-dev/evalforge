# Styczeń: samodzielna konteneryzacja mcp-chartforge

To ćwiczenie wykonujesz sam, korzystając z wzorców chart-forge i evalforge. Ten dokument celowo nie zawiera gotowego Dockerfile, polecenia uruchomienia serwera ani konfiguracji klienta. W ramach przygotowania wzorców nie konteneryzowano mcp-chartforge.

## Cel

Klient MCP ma uruchomić serwer w kontenerze, połączyć się przez stdio i otrzymać poprawny wykres. Serwer nadal używa chart-forge jako zainstalowanej zależności. Nie kopiujesz kodu chart-forge do repo serwera i nie dodajesz transportu HTTP.

## 1. Najpierw przeczytaj kontrakt programu

- Przeczytaj README, pyproject.toml i istniejącego klienta demonstracyjnego mcp-chartforge.
- Ustal komendę startową, wymagane zależności i zasoby dołączane do pakietu.
- Zapisz, które narzędzie zwraca dane tekstowe, a które obraz. Kto zapisuje odebrany obraz na dysku: serwer czy klient?
- Narysuj przepływ: klient na hoście, stdin/stdout procesu kontenera, serwer MCP, renderer. Gdzie mają trafiać komunikaty diagnostyczne?

## 2. Zaplanuj obraz, zanim napiszesz plik

- Które czynności należą do buildera, a które do runtime? Czy do przygotowania zależności z repozytorium potrzebne jest dodatkowe narzędzie tylko w builderze?
- Jak zapewnisz obecność pakietu chart-forge i zasobów galerii bez montowania lokalnego repo?
- Które katalogi muszą być zapisywalne przez nieuprzywilejowanego użytkownika? Pamiętaj o cache renderera.
- Jak oddzielisz przygotowanie obrazu, które może wymagać sieci, od działania serwera wyłącznie na lokalnych danych?
- Co wykluczysz z kontekstu budowy, a co musi pozostać? Porównaj znaczenie `.gitignore` i `.dockerignore`.

## 3. Rozwiąż różnicę między CLI a stdio

Evalforge kończy pracę po raporcie. Serwer MCP musi utrzymywać połączenie z klientem przez strumienie procesu. Nie zakładaj, że uruchomienie programu z pomocą ekranową dowodzi poprawności integracji.

- Ustal, jak klient utrzyma otwarte wejście procesu i odbierze wyjście.
- Sprawdź różnicę między otwartym stdin a przydzieleniem terminala TTY. Czy klient protokołu potrzebuje terminala człowieka?
- Zadbaj, aby stdout zawierało wyłącznie komunikaty protokołu. Diagnostyka nie może zanieczyszczać tego strumienia.
- Sprawdź, co dzieje się po zamknięciu wejścia i po zatrzymaniu klienta. Nie zostawiaj osieroconych kontenerów.
- Uzasadnij brak mapowania portów. Lokalny transport stdio nie wymaga serwera HTTP.

## 4. Zaprojektuj test, który może wykryć błędny obraz

Zacznij od istniejącego klienta SDK i określ, jak zmienisz tylko sposób uruchomienia procesu serwera. Test ma używać zbudowanego obrazu, nie lokalnej instalacji Pythona w jego zastępstwie.

Przygotuj scenariusz: initialize, odczyt narzędzi i zasobów, wywołania wszystkich czterech narzędzi, odczyt galerii, odebranie oraz zapis PNG przez klienta. Osobno sprawdź niepoprawne wejście. Zaplanuj timeout i sprzątanie również wtedy, gdy test kończy się błędem.

## Kryteria „zrobione dobrze”

- [ ] Potrafię wyjaśnić każdą instrukcję własnego Dockerfile.
- [ ] Obraz jest multi-stage i domyślnie uruchamia proces bez roota.
- [ ] Runtime zawiera wymagane paczki oraz zasoby, bez lokalnego `.venv`, sekretów i niepotrzebnych plików budowy.
- [ ] Chart-forge jest konsumowany jako pakiet, jego kod nie został skopiowany do repo serwera.
- [ ] Serwer działa bez sieci w runtime, na danych syntetycznych lub inline.
- [ ] Renderowanie ma zapisywalny katalog tymczasowy i cache bez zwiększania uprawnień procesu.
- [ ] Klient SDK rzeczywiście inicjalizuje połączenie z procesem w kontenerze.
- [ ] Lista zawiera cztery wymagane narzędzia z poprawnymi schematami i oczekiwany zasób galerii.
- [ ] Wszystkie narzędzia i odczyt galerii działają bez montowania kodu źródłowego hosta.
- [ ] Odebrany obraz daje się zdekodować i ma poprawny format PNG. Zapis wyniku przez klienta jest sprawdzony.
- [ ] Błędne wejście daje czytelny błąd MCP, a nie zawieszone połączenie.
- [ ] Stdout nie zawiera dodatkowych logów, a zakończenie klienta zamyka proces i kontener.
- [ ] CI buduje obraz i wykonuje pełny test MCP z asercjami, nie tylko sprawdzenie `--help`.
- [ ] README opisuje wymagania, sposób użycia i ograniczenia, a SUMMARY oddziela wykonane testy od założeń.

## Pytania do obrony rozwiązania

1. Dlaczego działający obraz CLI nie wystarcza do potwierdzenia działania MCP przez stdio?
2. Jak wykryjesz, że test przypadkiem używa pakietu z hosta zamiast obrazu?
3. Czy usunięcie pliku w późniejszej warstwie naprawdę usuwa jego zawartość z obrazu?
4. Jak zmieniłbyś lokalizację zapisu bez uruchamiania procesu jako root?
5. Który wynik testu dowodzi poprawnego protokołu, a który tylko poprawnego renderera?

Zapisz odpowiedzi własnymi słowami. Jeśli nie potrafisz wyjaśnić któregoś ustawienia, wróć do lekcji i sprawdź je na małym, odizolowanym przykładzie.
