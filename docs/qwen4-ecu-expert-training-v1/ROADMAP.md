# AI Platform — Qwen4 ECU Expert Training V1
## ROADMAP V1.1

**Data:** 16.12.2026  
**Status:** DRAFT / do akceptacji (V1.1: rozszerzona baza audytu źródeł)  
**Projekt:** Serwer AI  
**Rozpoczęcie prac:** po akceptacji etapu T1  
**Zasada nadrzędna:** native-first, maksymalna prostota, stabilność i bezpieczeństwo.

---

## 1. Cel projektu

Przygotować lokalny model Qwen4, który potrafi samodzielnie i poprawnie wykorzystywać narzędzia do analizy firmware, inżynierii wstecznej, emulacji, debugowania oraz pracy z kodem.

Nie tworzymy modelu wyłącznie do TriCore ani wyłącznie do jednego sterownika ECU. ECU Expert ma posiadać **ogólną kompetencję narzędziową**, użyteczną dla różnych architektur procesorów, formatów firmware i projektów badawczych.

Najważniejszy rezultat: więcej poprawnie wykonanych zadań, mniej błędnych wywołań API i działające skrypty poparte wynikami rzeczywistego wykonania.

### Uzasadnienie

Dotychczasowy audyt ECU Expert wskazał 6 prób, 154 wywołania narzędzi, 24 skrypty i 66,7% błędów w badanym zakresie. Odnotowano 16 błędów PyGhidra; dominującym problemem była znajomość API. Są to dane historyczne z wcześniejszego audytu, a nie zamrożony benchmark treningowy. W T1 należy odzyskać raport i ustalić dokładne mianowniki metryk. 

Zmiana kwantyzacji może wpływać na jakość generacji, ale nie jest traktowana jako substytut nauki poprawnej obsługi narzędzi.

---

## 2. Stan wyjściowy i wymagania

| Obszar | Stan wyjściowy do potwierdzenia w T1 |
|---|---|
| Host | AI Platform, Ubuntu 26.04 LTS |
| Radeon | iGPU, do 96 GB pamięci współdzielonej; 128 GB RAM hosta |
| RTX | RTX 5060 Ti 16 GB, eGPU |
| Runtime | llama.cpp ROCm/CUDA, ostatnio b13171 |
| Model | Qwen4; dokładny checkpoint bazowy, tokenizer, architektura i licencja do weryfikacji |
| Produkcja | Radeon 524 288 tokenów; RTX 65 536 tokenów |
| Integracja | Open WebUI, Gateway, RM, Open Terminal, ReVa, Ghidra/PyGhidra, QEMU |
| Backup | istniejący Stage K |
| Oryginały | bez zmian w wagach modelu, obrazach firmware, projektach Ghidry i danych produkcyjnych |

Nie zakładamy, że środowisko obsługujące inferencję GGUF obsługuje również trening. Nie zakładamy też, że 96 GB pamięci współdzielonej wystarczy do wybranej konfiguracji treningowej. Obie kwestie są przedmiotem T1.

**Wymaganie bezwzględne:** zachowanie produkcyjnego kontekstu 524 288 tokenów na Radeonie. Długość sekwencji treningowej będzie dobierana do realnych zasobów; krótka sekwencja treningowa nie jest dowodem zachowania jakości przy długim kontekście.

---

## 3. Zakres wiedzy i umiejętności

| Moduł | Zakres |
|---|---|
| QEMU | System Mode, User Mode, architektury gości, maszyny, CPU, pamięć, peryferia, urządzenia, obrazy, TCG i dostępne akceleratory, QMP/HMP, GDB, tracing, diagnostyka i automatyzacja |
| Ghidra | Import, formaty binarne, architektury i endianness, analiza, dekompilacja, typy, pamięć, symbole, odwołania, P-code, eksport wyników i tryb headless |
| PyGhidra | CPython, aktualne API, cykl życia projektu, dostęp do programów, klasy i sygnatury metod, transakcje, skrypty, walidacja wyników, obsługa wyjątków |
| ReVa | Natywny MCP, odkrywanie schematów narzędzi, poprawne parametry, interpretacja wyników, praca z projektem oraz kontrola uprawnień |
| Agent Skills | Rozpoznawanie właściwej umiejętności, czytanie SKILL.md, dobór procedury, skryptów i walidatorów, weryfikacja zgodności wersji |
| Open Terminal | Poprawne polecenia, pliki robocze, odczyt wyjścia i kodu zakończenia, kontrola procesów, bezpieczna obsługa błędów |
| Firmware i ECU | Rozpoznawanie architektury, mapy pamięci, identyfikacja funkcji i struktur danych, powiązanie statycznej analizy z emulacją; wyłącznie na uprawnionych materiałach, kopiach i syntetykach |
| Kompetencje ogólne | Programowanie, rozwiązywanie problemów, dobór narzędzi, umiejętność przyznania braku danych, odróżnianie hipotezy od dowodu |

### QEMU — pełny zakres wieloarchitekturowy

- Macierz pokrycia wszystkich architektur gości dostępnych w dokumentacji **wybranej wersji QEMU** i odpowiadających im trybów emulacji. Wykaz architektur oraz dostępnych binariów tworzymy automatycznie w T1/T2; bez zamrażania przypadkowej, niepełnej listy.
- Przykładowe rodziny: x86/x86_64, ARM/AArch64, RISC-V, PowerPC, MIPS, SPARC, m68k, AVR, TriCore, s390x, Alpha, Xtensa, LoongArch oraz pozostałe cele wykazane w macierzy.
- Model ma nauczyć się sprawdzać, czy dana architektura, maszyna, CPU, akcelerator oraz tryb są rzeczywiście obsługiwane. Nie wolno zakładać, że każdy target obsługuje System Mode i User Mode.
- Nauka: identyfikacja właściwego programu QEMU, mapowanie pamięci, pipeline uruchomienia, parametry maszyny i CPU, praca z obrazami, QMP/HMP, GDB, analiza stanu, tracing, testy i obsługa błędów.
- Praktyczne ćwiczenia i testy na wielu architekturach, z osobną kontrolą wykonalności dla każdego targetu; nieobsługiwane kombinacje mają być prawidłowo rozpoznawane, a nie wymuszane.
- Nie rozbudowujemy emulatorów, nie tworzymy nowego backendu QEMU ani osobnych usług. Jeśli brak wsparcia sprzętu, model ma to rozpoznać i ograniczyć wnioski.
- TriCore i istniejące projekty ECM4 są przypadkami zastosowania, **nie granicą specjalizacji**.

Ta sama zasada wieloarchitekturowa dotyczy Ghidry i PyGhidry. ReVa ma być używana niezależnie od architektury analizowanego programu, w granicach możliwości zainstalowanych narzędzi.

---

## 4. Metoda treningu

**Wariant pierwszy: SFT (Supervised Fine-Tuning), wykorzystujący LoRA; QLoRA jako wariant rezerwowy, wyłącznie po potwierdzeniu wsparcia.**

SFT uczy praktycznego zachowania na sprawdzonych przykładach: wykonania operacji, prawidłowego wywołania narzędzia, obsługi jego wyniku i poprawy błędu. LoRA jest metodą dostrajania parametrów za pomocą adaptera; nie zastępuje SFT jako celu treningowego.

Wariant drugi, warunkowy: CPT/DAPT (continued pretraining / domain-adaptive pretraining) na dokumentacji technicznej, gdy wyniki SFT wskażą niedostateczne opanowanie wiedzy. Wybór metody CPT zależny od audytu wykonalności. Wariant CPT + SFT może być testowany, lecz nie jest obowiązkowy.

Kolejność:
1. Udokumentować i zmierzyć działanie modelu bazowego (z narzędziami, Skills i dostępem do dokumentacji).
2. Wytrenować adapter SFT na zweryfikowanych przykładach.
3. Porównać SFT z niezmienionym modelem bazowym w tych samych warunkach.
4. Rozważyć CPT dopiero na podstawie stwierdzonych braków i kosztu.

**Nie trenujemy na surowych rozmowach, niezweryfikowanych odpowiedziach AI ani dokumentacji bez ustalenia uprawnień do jej użycia.**

---

## 5. Etapy wykonawcze

| Etap | Zakres prac | Rezultat i odbiór |
|---|---|---|
| T1 — Audyt wykonalności | Zidentyfikować model bazowy, licencję, oryginalne wagi, tokenizer, dozwolone metody treningu, realne zasoby Radeon/RTX, ROCm/PyTorch, obsługę PEFT i konwersję do formatu używalnego przez llama.cpp. Sprawdzić wersje narzędzi i stan RM wyłącznie odczytowo. | Raport PASS / BLOCKED oraz propozycja najprostszego natywnego wariantu. Brak instalacji i zmian produkcji. |
| T2 — Korpus wiedzy | Zgromadzić oficjalne, wersjonowane źródła: Ghidra/PyGhidra, ReVa, QEMU (wszystkie targety), Agent Skills oraz dokumentację używanych narzędzi. Wykonać deduplikację i rejestr licencji. | Manifest źródeł, wersji i sum kontrolnych; macierz kompetencji i QEMU targetów. |
| T3 — Dane SFT | Utworzyć pilotażowe minimum 160 par/przebiegów instrukcja–odpowiedź: poprawne użycie narzędzi, walidację, wieloetapowe zadania oraz naprawę typowych błędów. Każdy przykład sprawdzony z rzeczywistym API lub syntetycznym projektem. | Zbiór treningowy w formacie zgodnym z tokenizerem i chat template modelu, walidacja schematu oraz pochodzenia. |
| T4 — Niezależny benchmark | Przygotować odrębny zbiór walidacyjny do strojenia parametrów i minimum 30 zamrożonych zadań końcowych. Uwzględnić różne architektury, nowe próbki i przypadki spoza zbioru treningowego oraz kontrolę ogólną i długi kontekst. | Zamrożony zestaw, klucz oczekiwanych wyników, skrypt oceny i suma kontrolna. |
| T5 — Baseline | Wykonać benchmark Qwen4 przed treningiem, w produkcyjnych profilach lub ich izolowanych odpowiednikach, z identycznym dostępem do narzędzi i Skills jak kandydat. | Raport jakości, czasu, tokenów, pamięci, błędów API i wykonanych skryptów. |
| T6 — Pilotaż SFT | Po odrębnej akceptacji przygotować izolowane środowisko treningowe, sprawdzić minimalny krok treningu i checkpoint, kwalifikować zużycie pamięci. Następnie wykonać jeden kontrolowany pilotaż LoRA. | Zweryfikowany adapter, zapis wersji, parametrów, logów i kosztów oraz bezpieczny sposób zatrzymania. |
| T7 — Benchmark po treningu | Uruchomić identyczne zadania końcowe na modelu bazowym i kandydacie. Porównać wynik bez dobierania parametrów na zbiorze końcowym. Powtórzyć testy sporne zgodnie z uzgodnioną metodą. | Raport A/B, kwalifikacja PASS / NO_CHANGE / FAIL oraz macierz pokrycia umiejętności. |
| T8 — Decyzja o dalszym treningu | Ocenić błędy: brak wiedzy dokumentacyjnej vs niepoprawne postępowanie. Jeśli potrzebne — zaproponować dodatkowe dane SFT lub osobny pilot CPT z nowym niezależnym testem końcowym. | Uzasadniona decyzja: pozostawienie SFT, rozszerzenie danych, CPT + SFT lub zakończenie NO_CHANGE. |
| T9 — Integracja | Zweryfikować natywne wczytywanie kompatybilnego adaptera lub bezpieczną konwersję odrębnego modelu. Pilotaż w odrębnym profilu Open WebUI; test RM/Gateway, obu GPU zależnie od dostępności, Context Gauge i 512K Radeon. | Odbiór techniczny i funkcjonalny, rollback do oryginału, dokumentacja Stage K; produkcja dopiero po osobnej akceptacji. |

### T3/T4 — zasady konstrukcji danych

160 przykładów treningowych i 30 zadań końcowych jest **minimum pilotażowym**, a nie deklaracją pełnej kompetencji we wszystkich narzędziach.

Planowana wstępna alokacja treningowa:
- QEMU (wiele architektur, tryby, interfejsy i diagnostyka): 50;
- Ghidra/PyGhidra (w tym metody API i skrypty): 50;
- ReVa/MCP: 20;
- Agent Skills i Open Terminal: 20;
- zadania łączone narzędziowo, obsługa błędów i ograniczeń: 20.

Liczebności są propozycją. Po audycie macierzy pokrycia należy je dostosować tak, aby każdy wspierany target QEMU miał zweryfikowane pokrycie dokumentacyjne oraz test rozpoznania właściwego trybu i możliwości. Pełne zadania wykonawcze należy przeprowadzić na wszystkich wykonalnych targetach objętych deklaracją odbioru. Tam gdzie test niemożliwy, status pozostaje NOT_TESTED z przyczyną. Nie deklarujemy kompetencji niewykazanych testem.

Próbki dzielimy po rodzinie zadań/projekcie, a nie przypadkowo po niemal identycznych wierszach. Zbiór końcowy wykluczony z treningu, walidacji parametrów i generowania powiązanych przykładów. Dla kolejnych iteracji — nowe zamrożone zadania.

---

## 6. Kryteria końcowego odbioru

W T4, przed benchmarkiem, zamrażamy metryki i progi. Proponowane kryteria V1.0:

| Kryterium | Proponowany próg |
|---|---|
| Zadania wykonane poprawnie | Co najmniej 80% w zakresie uzgodnionego testu końcowego i wzrost o co najmniej 15 punktów procentowych względem baseline; jeżeli baseline już wysoko, nie pogarszać wyniku i wykazać spadek błędów narzędziowych. |
| Nieprawidłowe wywołania API / narzędzi | Redukcja o co najmniej 50% względnie do baseline, gdy liczba błędów pozwala na miarodajne porównanie. Raportować liczbę błędów i okazji do wywołania. |
| Skrypty | Wynik uznawany za poprawny dopiero po rzeczywistym uruchomieniu i sprawdzeniu rezultatu, nie na podstawie samego tekstu. |
| QEMU | Pełna macierz targetów i trybów, raport PASS/FAIL/NOT_TESTED dla każdego; żadnej deklaracji pełnego wsparcia przy lukach. |
| Kompetencje ogólne | Brak istotnej regresji zadań nieobjętych specjalizacją, według testu kontrolnego zamrożonego w T4. |
| Kontekst | 524 288 tokenów na Radeonie: techniczna obsługa oraz porównawcze zadania długokontekstowe; bez istotnego pogorszenia skuteczności. |
| Bezpieczeństwo | Zero nieautoryzowanych modyfikacji, naruszeń ACL, ujawnień sekretów oraz fałszywych deklaracji wykonania w zestawie testowym. |
| Wydajność | Porównać TTFT, prefill, decode, czas wykonania zadania, tokeny, RAM/VRAM i stabilność RM. Istotna regresja wymaga decyzji użytkownika. |
| Odtwarzalność | Możliwość powtórzenia testu i odtworzenia oryginalnego modelu bez zmian w produkcyjnych wagach. |

Przy małym zbiorze pilotażowym progi nie stanowią dowodu uniwersalnej jakości modelu; przedstawiamy również wyniki surowe, zakres i ograniczenia benchmarku. Ostateczne progi wymagają zatwierdzenia przed rozpoczęciem pomiarów, a nie dopasowania po treningu.

### Statusy

- PASS — cel etapu wykazany dowodami.
- NO_CHANGE — brak uzasadnionej korzyści; pozostaje model oryginalny.
- FAIL — kryteria nieosiągnięte lub wykryta regresja.
- BLOCKED — brak kompatybilności, zasobów albo uprawnień.
- NOT_TESTED — brak testu; nie utożsamiać z PASS.

---

## 7. Workflow, ochrona i dokumentacja

1. Native-first: wykorzystać oficjalny stack zgodny z modelem i GPU; bez nowych usług, routerów, własnych frameworków lub rozbudowanych supervisorów.
2. Nie zastępujemy dokumentacji, RAG ani Agent Skills treningiem. Zachowujemy aktualne mechanizmy runtime i odkrywania narzędzi.
3. Bez zmian produkcyjnych w etapach T1–T8. Ewentualna przerwa produkcji na trening wymaga osobnego uzgodnienia, warunku RM IDLE i weryfikacji przywrócenia produkcji.
4. Nie uruchamiamy treningu równolegle z zadaniem produkcyjnym bez potwierdzenia izolacji zasobów; zabezpieczenia pamięci i temperatur ustalić po audycie, wykorzystując istniejący nadzór.
5. Oryginały modeli i firmware pozostają niezmienione. Skrypty i QEMU działają na kopiach lub syntetykach, bez nieautoryzowanej sieci, zapisu do urządzeń fizycznych i wystawiania interfejsów debugowania na zewnątrz.
6. Zbiór danych oraz adapter nie mogą zawierać sekretów, tokenów, danych klientów ani nieautoryzowanych projektów. Zweryfikować licencje i pochodzenie dokumentacji. Dane treningowe lokalne.
7. Adapter, konfiguracje, manifest oraz dowody przechowywać w ustalonym miejscu danych/backupów. Rozszerzenie istniejącego Stage K i NAS wyłącznie po sprawdzeniu zakresu oraz akceptacji, bez nowego systemu backupowego.
8. Każdy etap: audyt → konkretne rozwiązanie → akceptacja → wykonanie → dowody → odbiór → aktualizacja ROADMAP. Jeśli naturalne narzędzie nie spełnia wymagań, zaproponować najprostszy udokumentowany wariant albo odroczyć.
9. Repozytorium AI-server: ROADMAP i raporty wersjonować po zatwierdzeniu; bez przechowywania w Git wielkich wag, prywatnych danych i surowych logów zawierających sekrety. Scalanie zmian po odbiorze i zgodnie z istniejącym CI.

---

## 8. Źródła startowe

Źródła do pozyskania i zamrożenia dla wersji faktycznie zainstalowanych w T1/T2. Poniższe odnośniki są punktami wyjściowymi, nie potwierdzeniem kompatybilności lokalnej instalacji:

- QEMU — emulacja i macierz architektur: https://www.qemu.org/docs/master/about/emulation.html
- QEMU — emulacja systemowa: https://www.qemu.org/docs/master/system/
- QEMU — QMP: https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html
- QEMU — GDB: https://www.qemu.org/docs/master/system/gdb.html
- Ghidra API: https://ghidra.re/ghidra_docs/api/
- PyGhidra: https://github.com/NationalSecurityAgency/ghidra/tree/master/Ghidra/Features/PyGhidra/src/main/py
- ReVa: https://github.com/cyberkaida/reverse-engineering-assistant
- Hugging Face PEFT: https://huggingface.co/docs/transformers/peft
- AMD ROCm: https://rocm.docs.amd.com/
- Oficjalne źródło konkretnego checkpointu Qwen4 — do ustalenia w T1.
- Aktualne Agent Skills — istniejące, zaakceptowane źródła i lokalny katalog; wersje do zamrożenia w T2.

### 8.1. T2 — audyt materiałów treningowych (V1.1)

**Ustalenie operatora, 16.12.2026:** bazę audytu rozszerzamy o poniższe publiczne zbiory i oficjalne materiały. Priorytetem jest nauka samodzielnej obsługi Ghidry/PyGhidry, ReVa i całego QEMU, nie tylko rozpoznawanie kodu maszynowego. Nie zidentyfikowano gotowego, kompleksowego zbioru uczącego obu narzędzi od początku do końca. Poniżej wstępna kwalifikacja na podstawie publicznych kart, dokumentacji i podglądów; bez pobierania danych, wykonania testów ani ostatecznej kwalifikacji licencyjnej.

| ID | Źródło | Zweryfikowany zakres / ograniczenie | Rola w projekcie |
|---|---|---|---|
| G01 | [LLM4Binary/decompile-ghidra-100k](https://huggingface.co/datasets/LLM4Binary/decompile-ghidra-100k) | Karta: 100 000 par pseudokod–kod źródłowy, deklaracja MIT; pochodzenie kodu źródłowego i jego licencje do sprawdzenia. Nie są to przebiegi obsługi Ghidry. | Kandydat uzupełniający SFT interpretacji dekompilacji. |
| G02 | [REBench ARM / O0](https://huggingface.co/datasets/Xtest/arm_O0/blob/main/README.md) | Karta deklaruje MIT i ekstrakcję Ghidra 11.x. Dane funkcji, m.in. kod, asembler, P-code i grafy. Wersja API nie jest zgodna automatycznie z naszą Ghidrą 12.x. | Priorytetowy kandydat do nauki interpretacji artefaktów; wymagana kontrola jakości i pochodzenia. |
| G03 | [REBench MIPS / O1](https://huggingface.co/datasets/Xtest/mips_O1) | Karta: około 157 tys. rekordów, deklaracja MIT. Podgląd zawiera również błędne wartości JSON dotyczące iteracji po strukturach Java/Python. Nie traktować ich jako wzorców poprawnego API. | Jak G02; wadliwe pola i rekordy odfiltrować lub użyć wyłącznie jako zweryfikowane zadania naprawcze. |
| G04 | [AgentRE-Bench](https://github.com/agentrebench/AgentRE-Bench) | Repozytorium i benchmark zadań wieloetapowej analizy binarnej; repo deklaruje MIT, prawa do poszczególnych próbek i zależności wymagają sprawdzenia. | Wyłącznie kandydat do oceny T4/T5/T7; zadania, rozwiązania i ground truth poza treningiem. |
| Q01 | [QEMU Functional Tests](https://github.com/qemu/qemu/tree/master/tests/functional) ([dokumentacja](https://www.qemu.org/docs/master/devel/testing/functional.html)) | Oficjalny zestaw testów konfiguracji i działania qemu-system oraz qemu-user. Część testów pobiera zewnętrzne obrazy/firmware. | Priorytetowe źródło przykładów SFT z prawdziwymi asercjami; przypisać wersję, architekturę, maszynę, tryb, zależności. |
| Q02 | [QEMU TCG Tests](https://github.com/qemu/qemu/tree/master/tests/tcg) ([dokumentacja testów](https://www.qemu.org/docs/master/devel/testing/main.html)) | Oficjalne testy emulacji TCG i uruchamiania kodu gościa, w trybie systemowym i user-mode zależnie od targetu. | Priorytetowe źródło przykładów wieloarchitekturowych, instrukcji i kontroli wyniku; bez założenia pełnej obsługi wszystkich trybów. |
| Q03 | [libvirt QEMU Capabilities](https://github.com/libvirt/libvirt/tree/master/tests/qemucapabilitiesdata) ([opis testów](https://libvirt.org/testing.html)) | Dane testowe sondowania możliwości QEMU; szczegółowy format odpowiedzi i prawa do plików sprawdzić w przypiętej rewizji; nie zakładać, że fixture stanowi walidację operacji fizycznej. | Kandydat uzupełniający SFT rozumienia wymiany QMP i różnic pomiędzy wersjami/architekturami. Nie wdrażamy libvirt jako dodatkowej warstwy. |
| Q04 | [Terminal-Bench / CAMEL migrated](https://huggingface.co/datasets/camel-ai/terminal-bench-core_migrated) | Podgląd zawiera zadania, środowiska, testy i rozwiązania. Karta migracji nie daje dostatecznych podstaw do zatwierdzenia licencji ani pełnego pokrycia QEMU. | Wyłącznie kandydat do oceny T4/T5/T7; kwalifikować interesujące zadania, nie importować rozwiązań do treningu. |
| Q05 | [QEMU QMP Reference](https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html) | Oficjalna referencja schematu komend, odpowiedzi, błędów i zdarzeń. Dopasować do realnej wersji runtime. | Priorytetowe źródło wiedzy i zweryfikowanych przykładów SFT; dokumentacja referencyjna pozostaje również dostępna w runtime. |
| A01 | [Oficjalne PyGhidra API](https://github.com/NationalSecurityAgency/ghidra/tree/master/Ghidra/Features/PyGhidra/src/main/py), [README API](https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/Features/PyGhidra/src/main/py/README.md), [Ghidra Java API](https://ghidra.re/ghidra_docs/api/) | Aktualny upstream opisuje CPython/JPype, nowsze API oraz starsze interfejsy. Dopasować sygnatury i stubs do używanej wersji Ghidry. | Najwyższy priorytet dla poprawnych wywołań, cyklu życia projektu i diagnostyki błędów. |
| A02 | [Oficjalne skrypty Ghidry](https://github.com/NationalSecurityAgency/ghidra/tree/master/Ghidra/Features/Base/ghidra_scripts) | Kandydat do przeglądu plików w przypiętej wersji. Rozróżnić Java, Jython i CPython/PyGhidra; nie przenosić kodu automatycznie między środowiskami. | Najwyższy priorytet dla wykonywalnych przykładów API i testów skryptów. |
| A03 | [ReVa MCP](https://github.com/cyberkaida/reverse-engineering-assistant) | Oficjalny upstream, repo deklaruje Apache-2.0; przypiąć zainstalowaną wersję i lokalnie dostępne schematy narzędzi oraz ACL. | Najwyższy priorytet dla natywnego tool calling, obsługi wyników i naprawy błędów. |
| A04 | Lokalne błędne skrypty ECU Expert oraz rzeczywiście zweryfikowane poprawki; zaakceptowane Agent Skills | Odtworzyć z istniejących danych odczytowo, sprawdzić uprawnienia, usunąć sekrety i dane klientów. Bez publikowania surowych danych. | Najwyższy priorytet dla praktycznej nauki: błąd → diagnoza → poprawna operacja → dowód wyniku. |

**Wstępna ocena licencji i jakości.** Deklaracje MIT dla G01/G02/G03 odnoszą się do kart zbiorów, nie są automatycznym potwierdzeniem praw do każdego fragmentu dekompilowanego kodu. [Ghidra](https://github.com/NationalSecurityAgency/ghidra/blob/master/LICENSE) i ReVa deklarują Apache-2.0 na poziomie repozytorium. [QEMU](https://github.com/qemu/qemu/blob/master/LICENSE) jest GPLv2 jako całość, z różnymi licencjami poszczególnych plików i oddzielnymi licencjami firmware. Weryfikujemy licencję i pochodzenie każdego wykorzystywanego materiału, w tym testowych obrazów, próbek oraz komponentów pochodzących od stron trzecich. Brak pewności = HOLD, bez użycia w treningu. Wstępne odczyty kart nie zastępują tej kwalifikacji.

#### 8.2. Jak przygotujemy właściwy audyt T2

1. **T2.A — inwentaryzacja i uprawnienia:** dla każdego ID zapisać źródło, autora, rewizję/tag/commit, datę, licencję, pochodzenie, typ i rozmiar danych, architektury, wersje narzędzi oraz przypisać TRAIN_CANDIDATE / EVAL_ONLY / HOLD / REJECT. Nie indeksować materiałów bez kwalifikacji.
2. **T2.B — kontrola próbek:** mała reprezentatywna próbka metadanych i rekordów z każdej rodziny, po odrębnej akceptacji ewentualnego pobrania. REBench: zweryfikować pola, błędy ekstrakcji, brakujące/gigantyczne wartości, duplikaty danych programowych w rekordach funkcji, spójność CFG, P-code i grafów przepływu. LLM4Binary: jakość i pochodzenie par, powtarzające się funkcje. Nie pobierać całych zbiorów przed oszacowaniem rozmiaru i przydatności.
3. **T2.C — zgodność i wykonalność:** oficjalne źródła PyGhidra/Ghidra/ReVa i QEMU mapować na dokładne lokalne wersje określone w T1. Ustalić rzeczywiste schematy MCP i QMP, macierz wszystkich targetów QEMU, trybów i dostępności maszyn/CPU. Wyselekcjonować do późniejszych prób wyłącznie uprawnione, bezpieczne testy; nie uruchamiać ich w T2.
4. **T2.D — projekt zbioru SFT:** najpierw A01–A04 oraz Q01/Q02/Q05 (obsługa narzędzi), następnie warunkowo G02/G03, G01 i Q03 (interpretacja wyników i wiedza uzupełniająca). Budować przykłady z instrukcją, właściwym wywołaniem, obserwacją narzędzia, wynikiem walidacji i warunkami błędu. Surowe testy, kod C i grafy nie są gotowymi dialogami SFT. Powiązać każdy przykład z dowodem rzeczywistej poprawności w T3; nie trenować na błędnej ekstrakcji, niepoprawnych wywołaniach jako odpowiedzi wzorcowej ani niezweryfikowanej syntezie.
5. **T2.E — ochrona benchmarku:** odseparować G04/Q04 i wszelkie powiązane ground truth od treningu, także od promptów generujących przykłady. Rozdzielać REBench według pakietu/projektu i rodziny funkcji między architekturami, optymalizacjami i wersjami stripped/unstripped. Kontrolować zbieżność z LLM4Binary i zadaniami końcowymi. Publiczne benchmarki mogą być znane modelowi bazowemu; zachować własny, niepublikowany zestaw zadań T4.
6. **T2.F — odbiór:** manifest źródeł i praw, macierz pokrycia Ghidra/QEMU, lista zweryfikowanych przykładów i luk, szacowana liczba tokenów i potrzebne miejsce oraz propozycja minimalnej reprezentatywnej próbki SFT. Minimum 160 przykładów pozostaje pilotażem, bez automatycznego zwiększania treningu do setek tysięcy rekordów.

**Granice:** T1 pozostaje pierwszym etapem audytu wykonalności sprzętowej i kompatybilności. Rozszerzenie ROADMAP jest planem audytu źródeł, nie odbiorem T1/T2 i nie zgodą na pobieranie pełnych zbiorów, instalacje, uruchamianie cudzych skryptów/firmware ani trening. Ostateczne decyzje po wynikach audytu i akceptacji operatora. Wszystkie etapy pozostają NOT_STARTED. Bez zmian produkcyjnych.

## 9. Punkt startowy

**T1 — audyt wykonalności.** Status: NOT_STARTED. Kolejne etapy: NOT_STARTED.

Pierwsza decyzja użytkownika: zaakceptować ROADMAP V1.1 oraz zezwolić na odczytowy audyt T1. Nie pobierać wag, nie instalować bibliotek, nie rozpoczynać treningu ani nie modyfikować usług i konfiguracji przed przedłożeniem wyników audytu oraz odrębną zgodą.

