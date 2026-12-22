# AI Platform — rozliczenie prób 16–22 grudnia 2026

**Status:** audyt Git i dokumentacji; synchronizacja kodu produkcyjnego pozostaje do kwalifikacji.
**Baza:** main `80725773c81569434c18227ee47ee2d1874cfa93` (PR #228, 16.12.2026), AI Platform CI na push: success.

## Zasada odbioru

Rozdzielamy trzy poziomy dowodów: GIT/HOST — bezpośrednio odczytany stan repozytorium i inwentarz lokalny; DOK — przeczytane materiały historyczne; DECYZJA — decyzja operatora z przebiegu prac, bez ponownego pomiaru technicznego w tym audycie. Brak dowodu końcowego nie oznacza PASS. Ten dokument nie jest poleceniem instalacji ani uruchomienia testu.

## Rozliczenie etapów

| Obszar | Stan | Klasa | Podstawa i ograniczenie |
|---|---|---|---|
| Work Status V1/V10 | MERGED | KEEP | PR #223 obecny w historii main. Nie powtarzać synchronizacji. |
| Qwen4 Training V1 | DEFERRED / NO_CHANGE | ARCHIVE | PR #224–227: roadmapa V1.3. Raport SFT z 16.12 dokumentuje 160 kandydatów, niezatwierdzonych do treningu, 14 314 tokenów. Operator następnie zrezygnował z pełnego treningu z powodu czasu. Nie uznawać pilota za ukończone szkolenie lub wdrożony adapter. Potwierdzenie cleanupu danych i środowiska pozostaje otwarte. |
| WVC / Stage K | MERGED + RECONCILE | KEEP / REVIEW | PR #228 w main. Lokalny checkout na starszej gałęzi ma niezapisane zmiany w Stage K i Qdrant oraz nowe testy; konieczna osobna kontrola różnic względem aktualnej bazy i działającego wydania. Nie jest to dowód wdrożenia wszystkich zmian. |
| OpenCode, B3 COOP V2–V4.2 | TESTED / PARTIAL | ARCHIVE / REVIEW | Materiały V2/V3 dokumentują rozbieżność pliku przekazanego do wykonania, opóźnienie odbioru oraz skuteczny test STOP. V4.2 dokument jest specyfikacją, nie raportem końcowym. Końcowy wynik współpracy i zgodność wersji źródeł z produkcją nie zostały potwierdzone w tym audycie. |
| Alternatywne modele i kwantyzacje | NO_CHANGE (decyzja) | ARCHIVE | Eksperymenty jakościowe i wydajnościowe nie uzasadniły stałej wymiany bazowego modelu. Nie publikować wag ani wyników bez potwierdzonych warunków pomiaru. |
| FastFlowLM 1.0.16/1.0.17 / HIP EP | ROLLBACK / NO_CHANGE (decyzja) | ARCHIVE | Roadmapa V1.1 opisuje zachowanie jednego Gateway/RM i rozdzielenie pilota od innych funkcji. Krótkie testy nie kwalifikują 512K. Pilot 1.0.17 odrzucono po problemach z obsługą narzędzi i długością odpowiedzi; postanowiono wrócić do llama.cpp b13171. Powtórny odczyt stanu runtime i dowodów rollbacku poza zakresem tego audytu. |
| Porównanie HIP/Vulkan i innych runtime | DEFERRED | ARCHIVE | Inwentarz potwierdza pozostałe materiały A/B/C oraz pliki kwalifikacyjne. Nie ma podstawy do uznania pełnego porównania za odebrane. |
| NPU / d1:3b | EXPERIMENTAL / NOT_ADMITTED | ARCHIVE | Próby izolowane; brak decyzji o stałej integracji. Brak ponownej walidacji trafności i wpływu na pozostałe akceleratory w tym audycie. |
| LAB narzędziowe | NO_CHANGE (decyzja) | ARCHIVE / REVIEW | Wcześniejsze próby nie wykazały równoważności z produkcją. Nie aktywować konfiguracji historycznej na podstawie samych katalogów. |

## Rzeczywisty stan Git

- 203 gałęzie z trzech stron listy GitHub, 24 otwarte PR (stan 22.12.2026 przed utworzeniem tej gałęzi).
- Ostatni merge main #228 16.12; wcześniejsze #223–227 znajdują się w historii.
- Najnowszy wcześniejszy otwarty PR #215 (09.12). Starsze PR nie należy utożsamiać z zamkniętymi próbami grudniowymi.
- Lokalny główny checkout: starsza gałąź eksperymentalna, HEAD `cd902545`. Bezpośrednio zaobserwowano 15 zmodyfikowanych śledzonych plików (534 dodane, 99 usuniętych linii) i 5 nieśledzonych; część zmian dotyczy backupu/monitoringu Stage K. Nie wykonywano checkout, reset, stash, clean ani modyfikacji plików hosta.
- Uzupełnienie audytu: porównano 20 lokalnych plików przez Git blob SHA z pełnym drzewem main (bez odczytywania ich treści do PR). 14/20 jest identycznych z main, 5/20 różni się (Stage K README, monitor, wykonanie, walidacja odtworzenia i adapter WebUI), 1/20 nie istnieje w main. Te sześć nie odpowiada również stanowi sprzed #228. Nie przenosić ich w ciemno: różnica hash nie określa kierunku ani poprawności zmian. W osobnym PR kwalifikować wyłącznie tę faktyczną zaległość.
- Istnieją liczne historyczne worktree; co najmniej jedno oznaczone prunable. Żadne nie zostało usunięte bez kwalifikacji i potwierdzenia, że nie zawiera unikatowej pracy.

## Kolejka dalszego uporządkowania

1. **Stage K:** odrębna gałąź od aktualnego main; odczytowe porównanie lokalnych modyfikacji z zaakceptowanymi zmianami #228 i stanem wydania. Zachować tylko potwierdzone źródła i testy regresji, kwalifikować bez sekretów.
2. **OpenCode i B3:** porównać zaakceptowaną implementację integracji i interfejsu z Git; przypisać wersje kodu do faktycznych wyników. Otwarty problem: zgodność narzędzi, odbiór plików, cykl anulowania. Testy na syntetykach, bez publikacji materiałów klientów.
3. **Runtime:** uzgodnić stabilny stan llama.cpp/Gateway/RM z repozytorium; nie promować rollbackowanych konfiguracji FLM, Nemotron ani LAB. Zachować zagregowane pomiary z warunkami i statusem.
4. **Training:** zachować decyzje, licencje i zagregowane wyniki; nie uruchamiać ani wznawiać szkolenia bez nowej decyzji.
5. **Gałęzie i PR:** sprawdzić ancestry względem main, otwarte PR, worktree i unikatowe commity. Zamknąć jedynie potwierdzone zastąpione PR, usunąć tylko gałęzie bez wymaganej historii po osobnym zatwierdzeniu. PR #177–215 pozostają poza automatycznym cleanupem.
6. **Odbiór:** każdy logiczny zakres w oddzielnym małym PR, aktualny HEAD + zielone CI; merge i ew. wdrożenie to oddzielne decyzje.

## Materiały źródłowe (lokalne / prywatne)

Przeczytane: B3 COOP V3 karta porównania, lista punktów do poprawy (rewizja 1), specyfikacja V4.2, roadmapa Radeon FastFlowLM V1.1, raport przygotowania SFT 16.12. Repozytorium: historia main, lista otwartych PR i gałęzi, poprzedni raport porządkowania oraz Development Hygiene Policy. Host: odczyt statusu Git, worktree, statystyki diff i nazw materiałów. Pozostałe historyczne decyzje pochodzą z przebiegu prac. Do publicznego Git nie przeniesiono surowych logów, danych firmware, kopii, sekretów, prywatnych konfiguracji ani plików binarnych.

**Wniosek:** etap dokumentacyjny gotowy do przeglądu; nie deklaruje pełnego wyrównania kodu do produkcji.
