# AI Platform — Qwen4 ECU Expert Training V1
## ROADMAP V1.4 — rozliczenie po odroczeniu

**Data:** 22.12.2026 (aktualizacja statusu; zachowane historyczne ustalenia V1.3)

**Status:** DEFERRED / NO_CHANGE — operator zrezygnował z pełnego treningu ze względu na czas. Historyczne odbiory T1/T2.A i plan V1.3 zachowano; nie stanowią zgody na wznowienie.

**Projekt:** Serwer AI

**Decyzja operatora:** 16.12.2026 zatwierdzono rekomendacje T2.A, aktualizację do V1.3 i przygotowanie rozszerzonego T2.B.

**Zasada nadrzędna:** native-first, maksymalna prostota, stabilność i bezpieczeństwo.

---

## 1. Cel projektu

Przygotować lokalny model Qwen4, który potrafi samodzielnie i poprawnie wykorzystywać narzędzia do analizy firmware, inżynierii wstecznej, emulacji, debugowania oraz pracy z kodem.

Nie tworzymy modelu wyłącznie do TriCore ani wyłącznie do jednego sterownika ECU. ECU Expert ma posiadać **ogólną kompetencję narzędziową**, użyteczną dla różnych architektur procesorów, formatów firmware i projektów badawczych.

Najważniejszy rezultat: więcej poprawnie wykonanych zadań, mniej błędnych wywołań API i działające skrypty poparte wynikami rzeczywistego wykonania.

### Uzasadnienie

W lokalnym raporcie `ECU-Expert-Qwen4-H-20261216.md` próba G obejmuje 52 wywołania i 3 nieudane skrypty na 4, a H obejmuje 41 wywołań i 3 nieudane skrypty na 5. Łącznie to **93 wywołania z ukrytym katalogiem i 6 nieudanych skryptów na 9 (66,7%)**. Mianownikiem są uruchomienia skryptów. Raport koryguje wcześniejsze podsumowanie G/H (50%).

Dla szerszej serii historycznej (6 prób, 154 wywołania, 24 skrypty, 16 błędów PyGhidra) nie odzyskano pełnego zestawienia pozwalającego zweryfikować mianownik i zasady liczenia błędów. Zbieżność procentowa z G/H nie potwierdza tych danych. Obie serie pozostają poza pomiarem bazowym T5.

Zmiana kwantyzacji może wpływać na jakość generacji, ale nie jest traktowana jako substytut nauki poprawnej obsługi narzędzi.

---

## 2. Stan wyjściowy i wymagania

| Obszar | Stan po audycie T1 |
|---|---|
| Host | AI Platform, Ubuntu 26.04 LTS |
| Radeon | iGPU gfx1150, 96 GiB przydzielone z pamięci hosta (128 GB). Nie sumować obu wartości. |
| RTX | RTX 5060 Ti 16 GB, eGPU |
| Runtime | llama.cpp b13171, Radeon ROCm i RTX CUDA |
| Model | Qwen4-35B-A3B Q4_K_M, GGUF v3, `qwen4exp`, Apache-2.0 (§ 2.1) |
| Produkcja | Radeon 524 288 tokenów; RTX 65 536 tokenów |
| Integracja | Open WebUI, Gateway, RM, Open Terminal, ReVa, Ghidra/PyGhidra, QEMU |
| Backup | Stage K, dzienny przebieg i monitor w stanie FAIL (§ 2.1) |
| Oryginały | bez zmian w wagach modelu, obrazach firmware, projektach Ghidry i danych produkcyjnych |

Szczytowe zużycie pamięci przy obliczaniu gradientów pozostaje niezmierzone.

**Wymaganie bezwzględne:** zachowanie produkcyjnego kontekstu 524 288 tokenów na Radeonie. Długość sekwencji treningowej będzie dobierana do realnych zasobów; krótka sekwencja treningowa nie jest dowodem zachowania jakości przy długim kontekście.

### 2.1. Odbiór T1 — 16.12.2026

**PASS dla audytu odczytowego. Wykonanie treningu pozostaje BLOCKED.** Zakres obejmował metadane, dokumentację, dostępne środowiska i stan usług. Bez instalacji, pobierania wag, benchmarków, zmian konfiguracji i uruchamiania treningu.

| Sprawdzenie | Wynik | Dowód i ograniczenie |
|---|---|---|
| Baza i pochodzenie | PASS | [Qwen/Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) oraz lokalne metadane deklarują Apache-2.0. Skrypt pobierania wskazuje [ggml-org, rewizja 06c1bf24](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF/tree/06c1bf24df22f0045948928730f4ac8169a81f30). Odczyt nagłówków nie weryfikuje sum całych wag. Prawa do danych kwalifikujemy oddzielnie w T2. |
| GGUF i tokenizer | PASS | Trzy części 0–2, łącznie 30,64 GiB bez projektora obrazu. Zliczono 882/882 tensory, w tym 324 F32, 304 Q8_0, 133 BF16, 120 Q4_K i 1 IQ4_NL. Tokenizer GPT-2 z pretokenizerem Qwen4, 248 320 pozycji i osadzony szablon rozmowy. Zgodność tokenizacji w trenerze wymaga próby. |
| Pamięć | PASS dla inwentaryzacji | Radeon ma 96 GiB przydziału, system widzi ok. 30 GiB RAM. Same wagi w pełnym BF16 przy [ok. 56 mld parametrów z PLE](https://huggingface.co/blog/qwen4) to ok. 104 GiB przed aktywacjami. Pełna baza BF16 nie mieści się na jednym z tych GPU. RTX 16 GB nie pomieści również całego Q4_K_M. |
| Narzędzia | PASS dla identyfikacji | QEMU 10.0.13, Ghidra 12.1.4. Identyfikator uruchomionego obrazu ReVa odpowiada lokalnemu obrazowi oznaczonemu 7.3.2. W T2.C potwierdzić wersję samego rozszerzenia, PyGhidra, schematy oraz macierz dostępnych targetów. |
| RM i runtime | PASS dla odczytu | RM IDLE, 0 aktywnych i 0 oczekujących zadań, brak aktywnej inferencji w chwili kontroli. Przed próbą ponownie sprawdzić RM oraz dostępność pamięci. Obsługa opcji `--lora` w b13171 nie dowodzi zgodności konkretnego adaptera. |
| Środowisko | BLOCKED | Istniejący obraz treningowy P5 (ROCm 7.2.1, PyTorch 2.9.1, Transformers 5.17.0) nie zawiera Unsloth i nie został zakwalifikowany do tej ścieżki GGUF. Nie modyfikować środowisk P5, Vision ani produkcji. |
| Stage K | BLOCKED | Dzienny przebieg 16.12 zakończył się `domain_backup failed rc=1`, monitor zgłasza FAIL. Poprzedni tygodniowy PASS z 13.12 nie rozstrzyga bieżącej awarii. Przed próbą wymagane wyjaśnienie błędu i potwierdzony poprawny backup oraz monitoring. |
| Trening i integracja | NOT_TESTED | Odczyt podzielonego GGUF przez Unsloth na gfx1150, gradienty, koszt pamięci, zapis i wznowienie, eksport oraz ładowanie adaptera, jakość i kontekst 524 288 z adapterem. |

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

- Macierz pokrycia wszystkich architektur gości dostępnych w dokumentacji **wybranej wersji QEMU** i odpowiadających im trybów emulacji. Wykaz architektur oraz dostępnych binariów tworzymy automatycznie w T2.C; bez zamrażania przypadkowej, niepełnej listy.
- Przykładowe rodziny: x86/x86_64, ARM/AArch64, RISC-V, PowerPC, MIPS, SPARC, m68k, AVR, TriCore, s390x, Alpha, Xtensa, LoongArch oraz pozostałe cele wykazane w macierzy.
- Model ma nauczyć się sprawdzać, czy dana architektura, maszyna, CPU, akcelerator oraz tryb są rzeczywiście obsługiwane. Nie wolno zakładać, że każdy target obsługuje System Mode i User Mode.
- Nauka: identyfikacja właściwego programu QEMU, mapowanie pamięci, pipeline uruchomienia, parametry maszyny i CPU, praca z obrazami, QMP/HMP, GDB, analiza stanu, tracing, testy i obsługa błędów.
- Praktyczne ćwiczenia i testy na wielu architekturach, z osobną kontrolą wykonalności dla każdego targetu; nieobsługiwane kombinacje mają być prawidłowo rozpoznawane, a nie wymuszane.
- Nie rozbudowujemy emulatorów, nie tworzymy nowego backendu QEMU ani osobnych usług. Jeśli brak wsparcia sprzętu, model ma to rozpoznać i ograniczyć wnioski.
- TriCore i istniejące projekty ECM4 są przypadkami zastosowania, **nie granicą specjalizacji**.

Ta sama zasada wieloarchitekturowa dotyczy Ghidry i PyGhidry. ReVa ma być używana niezależnie od architektury analizowanego programu, w granicach możliwości zainstalowanych narzędzi.

---

## 4. Metoda treningu

**Pierwszy wybór po T1 to SFT z Packed GGUF LoRA bezpośrednio na Q4_K_M na Radeonie gfx1150.** Zamrażamy wagi bazowe i trenujemy osobny adapter tekstowy. Klasyczne QLoRA i LoRA na BF16 pozostają w rezerwie, po osobnej ocenie pamięci i zgodności.

| Element | Kandydat do izolowanego pilota T6 |
|---|---|
| Środowisko | Python 3.12, [Unsloth v0.1.935-beta](https://github.com/unslothai/unsloth/releases/tag/v0.1.935-beta), PyTorch z ROCm, Transformers 5.18, PEFT i TRL SFTTrainer. Przed instalacją potwierdzić wzajemną zgodność wersji i pakietów dla gfx1150. |
| Ustawienia początkowe | `gguf_packed=True`, rank 16, sekwencja 1024 tokeny, batch 1, gradient checkpointing. Eksperci MoE pozostają aktywni w obliczeniach, ich wagi są zamrożone i nie dostają adapterów. |
| Najmniejsza próba | Sprawdzić trzy części GGUF i typy tensorów, porównać tokenizację i szablon. Wykonać pojedynczy krok, sprawdzić skończoną stratę i niezerowe, skończone gradienty adaptera, zmianę jego wag, pamięć oraz wznowienie z checkpointu. W razie niezgodności zatrzymać próbę. |
| Wynik | Oddzielny adapter LoRA GGUF do załadowania przez `llama.cpp b13171 --lora`. Sprawdzić eksport, zgodność nazw i wymiarów tensorów oraz wczytanie i powrót do samej bazy w izolacji. Zachować oryginalny GGUF bez scalania i ponownej kwantyzacji. |

[Przykład Unsloth dla Qwen4](https://github.com/unslothai/notebooks/blob/main/nb/Qwen4_%2835B_A3B%29-GGUF_Conversational_IQ2_XXS.ipynb) używa innej kwantyzacji i GPU. [Deklaracja wsparcia AMD](https://www.amd.com/en/developer/resources/technical-articles/2026/train-and-run-models-on-amd-gpus-with-unsloth.html) obejmuje gfx1150. Zgodność całego zestawu z lokalnym Q4_K_M wymaga pomiaru.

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
| T1 — Audyt wykonalności | Zidentyfikować model bazowy, licencję, oryginalne wagi, tokenizer, dozwolone metody treningu, realne zasoby Radeon/RTX, ROCm/PyTorch, obsługę PEFT i konwersję do formatu używalnego przez llama.cpp. Sprawdzić wersje narzędzi i stan RM wyłącznie odczytowo. | Odebrano 16.12.2026. Audyt PASS (§ 2.1), wykonanie BLOCKED. Wybrany wariant opisano w § 4. |
| T2 — Korpus wiedzy | Zgromadzić oficjalne, wersjonowane źródła: Ghidra/PyGhidra, ReVa, QEMU (wszystkie targety), Agent Skills oraz dokumentację używanych narzędzi. Wykonać deduplikację i rejestr licencji. | T2.A odebrany z ograniczeniami (§ 8.3). T2.B przygotowany (§ 8.4). Pełny manifest i macierz pokrycia pozostają celem T2.F. |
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
- Checkpoint Qwen4 i źródło GGUF wskazano w § 2.1. Przed T6 potwierdzić sumy plików oraz przypiąć zgodną rewizję konfiguracji i tokenizera.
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

### 8.2. Plan audytu T2

1. **T2.A — inwentaryzacja i uprawnienia:** dla każdego ID zapisać źródło, autora, rewizję/tag/commit, datę, licencję, pochodzenie, typ i rozmiar danych, architektury, wersje narzędzi oraz przypisać TRAIN_CANDIDATE / EVAL_ONLY / HOLD / REJECT. Nie indeksować materiałów bez kwalifikacji.
2. **T2.B — kontrola próbek.** Bieżący zakres ogranicza się do listy z § 8.4. Odczyt treści wymaga osobnej decyzji. Poniższe kontrole G01–G03 pozostają odroczone do wyjaśnienia praw i osobnej akceptacji. REBench: zweryfikować pola, błędy ekstrakcji, brakujące/gigantyczne wartości, duplikaty danych programowych w rekordach funkcji, spójność CFG, P-code i grafów przepływu. LLM4Binary: jakość i pochodzenie par, powtarzające się funkcje. Nie pobierać całych zbiorów przed oszacowaniem rozmiaru i przydatności.
3. **T2.C — zgodność i wykonalność:** oficjalne źródła PyGhidra/Ghidra/ReVa i QEMU mapować na dokładne lokalne wersje określone w T1. Ustalić rzeczywiste schematy MCP i QMP, macierz wszystkich targetów QEMU, trybów i dostępności maszyn/CPU. Wyselekcjonować do późniejszych prób wyłącznie uprawnione, bezpieczne testy; nie uruchamiać ich w T2.
4. **T2.D — projekt zbioru SFT.** Najpierw zakwalifikowane części A01–A04 oraz Q01/Q02/Q05, uzupełniająco Q03. G01–G03 są poza SFT do odrębnej decyzji po potwierdzeniu uprawnień. Budować przykłady z instrukcją, właściwym wywołaniem, obserwacją narzędzia, wynikiem walidacji i warunkami błędu. Surowe testy, kod C i grafy nie są gotowymi dialogami SFT. Powiązać każdy przykład z dowodem rzeczywistej poprawności w T3; nie trenować na błędnej ekstrakcji, niepoprawnych wywołaniach jako odpowiedzi wzorcowej ani niezweryfikowanej syntezie.
5. **T2.E — ochrona benchmarku:** odseparować G04/Q04 i wszelkie powiązane ground truth od treningu, także od promptów generujących przykłady. Rozdzielać REBench według pakietu/projektu i rodziny funkcji między architekturami, optymalizacjami i wersjami stripped/unstripped. Kontrolować zbieżność z LLM4Binary i zadaniami końcowymi. Publiczne benchmarki mogą być znane modelowi bazowemu; zachować własny, niepublikowany zestaw zadań T4.
6. **T2.F — odbiór:** manifest źródeł i praw, macierz pokrycia Ghidra/QEMU, lista zweryfikowanych przykładów i luk, szacowana liczba tokenów i potrzebne miejsce oraz propozycja minimalnej reprezentatywnej próbki SFT. Minimum 160 przykładów pozostaje pilotażem, bez automatycznego zwiększania treningu do setek tysięcy rekordów.

**Granice T2.** Kwalifikacja metadanych nie upoważnia do pobierania zbiorów, akceptowania licencji, indeksowania ani wykonywania kodu. G04 i Q04 pozostają EVAL_ONLY.

### 8.3. Odbiór T2.A — 16.12.2026

**PASS z ograniczeniami dla inwentaryzacji i oceny praw.** Sprawdzono 13 grup. Wstępny podział wynosił 6 TRAIN_CANDIDATE, 5 HOLD i 2 EVAL_ONLY. Po przyjęciu aneksu licencyjnego do kontroli statycznej wybrano materiały z 8 grup. Tylko wskazane części A04 i Q03 przeszły z HOLD do dalszej kontroli. Żaden materiał nie uzyskał jeszcze zgody na trening.

| Grupy | Decyzja po audycie | Podstawa i ograniczenia |
|---|---|---|
| A01, A02, A03 | TRAIN_CANDIDATE w zakresie próbki | Ghidra 12.1.4, PyGhidra 3.1.0 i ReVa 7.3.2. Zgodność wersji potwierdzono metadanymi, w tym sumą pakietu ReVa. Sygnatury i uprawnienia sprawdzimy w T2.C. |
| A04 | Częściowo do T2.B | 10 plików trzech oryginalnych Skills odpowiada wydaniu [ReVa 7.3.2](https://github.com/cyberkaida/reverse-engineering-assistant/blob/4d2fc5b4c5f4ce00d95f0bd6bdf0c64b67e65fc2/ReVa/LICENSE) na Apache-2.0. W pierwotnym manifeście pominięto deklarację [MIT w pliku qemu](https://github.com/AeonDave/malskill/blob/0c9e38755bc45a11bb957582364f94f657666798/offensive-tools/rev/qemu/SKILL.md#L4). Włączamy wyłącznie wskazany oryginał. |
| A04 lokalne | HOLD | Lokalne warianty, rozmowy i skrypty są poza próbką. Wymagane potwierdzenie praw, anonimizacja oraz dowód poprawnego wykonania każdej poprawki. Dla G/H nie potwierdzono takich par. |
| Q01, Q02, Q05 | TRAIN_CANDIDATE w zakresie próbki | Lokalne drzewa tests/functional, tests/tcg i qapi odpowiadają QEMU v10.0.13. Wybrano 9 plików z deklaracją GPL-2.0-or-later. Zewnętrzne obrazy i firmware są wyłączone. |
| Q03 | Warunkowo do T2.B | 82/82 identyfikatory Git dla 41 par odpowiadają [pakietowi Debiana 12.10.0-2](https://salsa.debian.org/libvirt-team/libvirt/-/tree/0631744eb4752442f39b3e91fcf15f6d2040282a/tests/qemucapabilitiesdata). [Wykaz praw](https://salsa.debian.org/libvirt-team/libvirt/-/blob/0631744eb4752442f39b3e91fcf15f6d2040282a/debian/copyright) wskazuje domyślnie LGPL-2.1+ bez wyjątku dla tych plików. Wybrano jedną parę. |
| G01, G02, G03 | HOLD dla kopiowania i SFT | 518 227 rekordów według metadanych. Karty deklarują MIT. Brakuje powiązania praw do programów wejściowych z pakietami i wersjami. Nie potwierdzono, że oba zbiory Xtest pochodzą ze wskazanego [depozytu REBench](https://zenodo.org/records/19899116). |
| G04, Q04 | EVAL_ONLY | Wyłącznie do ewentualnej niezależnej oceny po kwalifikacji. Zadania, odpowiedzi i klucze wykluczone z T2.B, SFT, strojenia parametrów i promptów generujących przykłady. |

**Dwa kierunki dalszej pracy**

- **SFT.** Preferujemy własne, sprawdzone przykłady oparte na poprawnej obsłudze narzędzi. Zachowujemy źródła, autorstwo, oznaczenia licencji i informacje o zmianach. Każdy materiał oceniamy osobno.
- **Eksploracja tekstów i danych (TDM).** Dla G01–G03 odrębnie ocenić możliwość automatycznego wydobycia wzorców i statystyk. Przed podjęciem prac udokumentować pochodzenie, legalny dostęp, rozpowszechnienie, zakres praw do kodu i baz oraz aktualne zastrzeżenia uprawnionych. Punktowe sprawdzenie sygnałów nie przesądza braku zastrzeżeń. Kopii opartych wyłącznie na wyjątku TDM nie planować do trwałego archiwum. TDM, pobieranie rekordów i włączenie ich do SFT nie mają zgody w V1.3.

Pełna ewidencja audytu i aneks pozostają w dokumentacji projektu. Pierwotny manifest T2.A zachowano jako zapis stanu sprzed korekty. Jego SHA-256 znajduje się w manifeście T2.B.

### 8.4. Rozszerzony T2.B — przygotowanie kontroli statycznej

**PREPARED.** [T2-B-manifest.json](T2-B-manifest.json) zawiera dokładne ścieżki, repozytoria, rewizje, identyfikatory Git blob, rozmiary i podstawę kwalifikacji. Potwierdzono zgodność 28/28 wpisów z drzewami Git. W ramach przygotowania V1.3 nie pobierano próbek ani nie oceniano ich treści.

Pierwotna lista obejmowała 15 plików (74 828 B). Rozszerzenie obejmuje 11 plików A04 (154 339 B) i 2 pliki Q03 (1 081 881 B). Rozmiary podano według metadanych Git.

| ID | Pliki | Bajty | Co sprawdzić po zgodzie na wykonanie |
|---|---:|---:|---|
| A01 | 1 | 25 899 | Rozpoznać aktualne API PyGhidra i oznaczyć starsze interfejsy. |
| A02 | 4 | 12 526 | Rozróżnić Java, Jython i CPython. Wskazać sygnatury i zależności wymagające sprawdzenia. |
| A03 | 1 | 8 957 | Oddzielić opis narzędzi MCP w README od lokalnych schematów i uprawnień. |
| A04 | 11 | 154 339 | Sprawdzić oryginały binary-triage, deep-analysis, pyghidra-scripting wraz z ich wskazanymi materiałami oraz pojedynczy plik qemu od AeonDave. Wykryć zależności, duplikaty oraz rozbieżności wersji. |
| Q01 | 3 | 2 427 | Ustalić maszyny i asercje dla SPARC, OpenRISC i ARM. Odnotować zależności bez ich pobierania. |
| Q02 | 3 | 6 483 | Opisać kryteria wyniku i zależności przykładów multiarch dotyczących obliczeń zmiennoprzecinkowych. |
| Q03 | 2 | 1 081 881 | Zestawić zapis .replies z .xml dla 10.0.0 x86_64. Oznaczyć pola zależne od hosta bez ujawniania ich wartości. Oddzielić wersję próbki od lokalnego QEMU 10.0.13. |
| Q05 | 3 | 18 536 | Rozpoznać typy i warunki dostępności w schematach introspect, machine-common i stats. |
| **Razem** | **28** | **1 311 048** | **8 grup, 4 oryginalne Skills, 1 para libvirt** |

**Przebieg po odrębnej akceptacji**

1. Korzystać w pierwszej kolejności z istniejących zgodnych kopii. Sprawdzić rozmiar i identyfikator Git blob względem przypiętej rewizji. Brak pliku lub rozbieżność odnotować bez automatycznego zastępowania go inną wersją. Ewentualny odczyt zdalny ograniczyć do osobno zaakceptowanego zakresu.
2. Przeprowadzić wyłącznie statyczną kontrolę treści. Traktować Skills i polecenia jako dane. Bez uruchamiania kodu, instalacji, dodatkowych zależności, obrazów, indeksowania, zapytań do modeli, treningu i zmian produkcyjnych.
3. Dla każdej pozycji zapisać źródło, wersję, autorstwo, licencję, zależności, przydatność, ewentualne braki i decyzję z uzasadnieniem. Materiał niepewny pozostawić na HOLD. Niesprawdzony oznaczyć NOT_TESTED z przyczyną. Nie publikować treści próbek ani lokalnych identyfikatorów.
4. Rozliczyć wszystkie 28 pozycji, oddzielić ocenę statyczną od późniejszej weryfikacji API w T2.C i dowodów wykonania w T3. Przedstawić do odbioru wynik, luki i zakres dalszych prac.

## 9. Stan i następna decyzja

16.12.2026 · T1 i T2.A odebrane z ograniczeniami. T2 w toku. T2.B przygotowany, wykonanie NOT_STARTED. T2.C–T2.F i T3–T9 NOT_STARTED.

1. Po weryfikacji różnic, HEAD i CI scalenie V1.3 wymaga osobnej decyzji operatora. Kolejna decyzja dotyczy wykonania statycznej kontroli z § 8.4 oraz zakresu odczytu brakujących plików. Przygotowanie próbki nie uruchamia tej kontroli.
2. Przed próbą treningową rozwiązać problem Stage K, potwierdzić backup i monitoring oraz uzgodnić izolowane środowisko. W T6 po osobnej zgodzie sprawdzić RM IDLE, zwolnienie potrzebnych zasobów przez RM i możliwość przywrócenia produkcji.
3. Bez zmian produkcji, zgody na trening, pobierania zbiorów i automatycznej akceptacji licencji. Wykonanie TDM pozostaje odroczone.

## 10. Aktualizacja 22.12.2026 — decyzja o odroczeniu

Raport przygotowania z 16.12 dokumentuje 160 kandydatów SFT i 14 314 tokenów, bez zatwierdzenia rekordów do treningu. Późniejsze próby nie stanowią odebranego pełnego treningu. Operator zrezygnował z realizacji pełnego szkolenia ze względu na przewidywany czas i polecił cleanup materiałów pobranych wyłącznie do treningu. Stan cleanupu wymaga potwierdzenia odrębnie; w audycie Git nie usuwano danych ani nie zmieniano runtime.

Nie wznawiać T3–T9 automatycznie. Zachować historię audytów, manifesty i zagregowane wyniki. Ewentualny powrót wymaga osobnej decyzji operatora i ponownej kwalifikacji. Patrz [rozliczenie prób grudniowych](../reports/DECEMBER_PILOTS_RECONCILIATION_2026-12-22_PL.md).
