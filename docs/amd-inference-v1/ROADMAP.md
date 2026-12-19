# AI Platform LAB V1 — AMD Inference

**ROADMAP V1.0 · 19.12.2026 · P0 odczyt wykonany z ograniczeniami · P1–P9 NOT_RUN**

Cel projektu to wybór silnika Qwen4 dla Radeona oraz sprawdzenie wartości NPU obok Radeona i RTX. Wynik NO_CHANGE jest pełnoprawną decyzją. Ten plik jest jedyną roadmapą. Przy kolejnych odbiorach aktualizujemy status, datę, wersje, identyfikatory dowodów, ograniczenia i decyzje w odpowiednim etapie. Gałąź lab/amd-inference-v1 od main. PR do main uruchamia platform-ci. Przed scaleniem sprawdzamy HEAD, CI i osobną zgodę. Bez wdrożeń z gałęzi.

## P0 — audyt i izolacja

**Wejście i zakres.** Zgoda wyłącznie na odczyt hosta, metadanych i dokumentację. Bez testów, instalacji, tworzenia LAB na hoście, pobierania wag i rezerwacji RM. Odbiór wymaga zgodności inwentarza, ustalonej bazy kontrolnej i wykazania warunków bezpiecznego wykonania. Niewyjaśniona kolizja blokuje start. Brak dowodu oznacza UNKNOWN. Nie przyznano pełnego PASS.

**Dowody z 19.12.2026.** Odczyty systemowe, PCI, KFD, DRM, accel, NVML, procesy systemd, kontenery, status Gateway, aktywne presety, odpowiedź WebUI i znaczniki Stage K. Szczegóły konfiguracji, skróty produkcyjne i surowe logi pozostają poza publicznym Git.

- Ryzen AI 9 HX 470, 24 wątki, Radeon 890M gfx1150, UMA 96 GiB, system 31 216 MiB, dostępne około 24,2 GiB w próbce. RTX 5060 Ti 16 GB. Dwa NVMe po 4,096 TB, na danych około 3,05 TB wolne. Nie planować z założeniem dysku 1 TB. Odczyt połączenia zewnętrznego wskazuje generację 4, po dwie linie 20 Gb/s w każdym kierunku. Nie zakładamy przepustowości TB5.
- Ubuntu 26.04.1, kernel 7.0.0-48, amdgpu 3.64.0, amdxdna 0.7.0, RyzenAI-npu4 FW 1.1.2.64, dostęp R/W użytkownika render. XRT niewidoczny w dpkg, inferencja NPU NOT_RUN. glibc 2.43, libstdc++ 16, Docker 29.1.3.
- llama.cpp b13171 z TheRock 7.14.1 i osobny wariant CUDA 12.8 według katalogu pakietu. Radeon Q4_K_M 524288, F16/F16, 512/256, 8 checkpointów od kroku 8192, cache prompt, FA auto. RTX UD-IQ2_XS 98304 mimo dawnego sufiksu 32K. Historyczne ograniczenie K/V rows i depthwise conv nie dowodzi wyłączenia całego FA. Historyczne 347 tok/s prefill i 13–16,5 / 83 tok/s decode nie są kontrolą A/B.
- Gateway i Bridge 0.4.0, RM IDLE w próbkach, po jednym miejscu na GPU. RADIO, obserwator Vision i ochrona UPS aktywne. Open WebUI 0.13.5, pakiet V15 z Work Status, subagenci wyłączeni. Profile podstawowe mają grupowy odczyt Warsztatu, kopia OpenCode TEST bez takiego grantu, znacznik V4.1. OpenCode 2.6.3, Open Terminal 0.19.0, Ghidra 12.1.4 i obraz ReVa 7.3.2, QEMU TriCore 10.0.13 w terminalu administratora, GDB 17.1 na hoście. Pary docelowego debuggera i emulatora dla P8 wymagają osobnego dowodu.
- Stage K raportuje PASS dla daily, weekly, weekly-restore i monitor. Sprawdzone źródła kopii domen i adapterów nie wskazują katalogu LAB. Pełna prywatna polityka UNKNOWN. Nie zmieniamy Stage K. Przed pierwszym zapisem potwierdzić zakres aktualnych kopii i brak powiązań przez montowania. Nie nakładać testów na backup, walidację, retencję ani zadania UPS.
- Ograniczenia P0 obejmują brak wykonawczego dowodu wyłączności, szczytów pamięci, testów funkcjonalnych i uprawnień efektywnych kont. Bez zmian do wycofania na hoście. P0 zamykamy po przeglądzie ograniczeń. Zgoda na P1 nie znosi warunków startu GPU.

## Źródła i zgodność

1. [AMD ROCm 10.2.0](https://rocm.docs.amd.com/en/docs-10.2.0/compatibility/compatibility-matrix.html) wymienia rodzinę Ryzen AI 400 i gfx1150. [Instalacja AMD](https://rocm.docs.amd.com/en/docs-10.2.0/install/rocm.html) dla Ryzen korzysta z wbudowanego sterownika. Rozważyć wydzielony userspace. Najpierw porównać wymagane SONAME i wersje symboli z paczką EP. Wykluczyć instalator hosta i biblioteki produkcji.
2. [HIP EP 0.5.6](https://github.com/ROCm/hip-ep/releases/tag/v0.5.6), [Linux](https://github.com/ROCm/hip-ep/blob/v0.5.6/docs/quick_start_linux.md). Instrukcja wymienia gfx1151. Dla gfx1150 zgodność UNKNOWN. ZIP 1 020 572 745 B, SHA256 z API wydania aa9748ad633bfb852b3299bfbeac252b496030fcb3f7c2bbe1b4c3e95d429044. Nie sprawdzono jeszcze zawartości ani skrótu pobranych bajtów.
3. [AMD Qwen4 INT4](https://huggingface.co/amd/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32/tree/ddd740721c058a6cb261f39b37251c7f224fc874) — RTN GS32, QMoE, aktywacje i vision FP16, Engram FP8. runtime_compatibility wymaga HIP EP ≥0.5.4. genai_config deklaruje 1 048 576 oraz wyłączenie CPU EP fallback dla czterech sesji. To deklaracje modelu.
4. [FastFlowLM 1.0.16](https://github.com/ROCm/FastFlowLM/releases/tag/v1.0.16), [CMake](https://github.com/ROCm/FastFlowLM/blob/v1.0.16/src/CMakeLists.txt), [instalator Linux](https://github.com/ROCm/FastFlowLM/blob/v1.0.16/src/common/oga/oga_runtime_install_linux.cpp). OGA wymaga XRT, FLM_ENABLE_OGA_HIPEP=ON i FLM_USE_HRX=OFF. W źródle instalatora 0.5.5, możliwe zachowanie wcześniejszej wersji. Nie uznawać numeru dokumentacji za wydanie. [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) b13525 w badanej liście to prerelease. Opcjonalne HIP/Vulkan dopiero przy uzasadnieniu i osobnym przypięciu rewizji.

## Budżet i granice izolacji

Katalog proponowany /srv/ai-data/lab/amd-inference-v1/ z prawami 0700 i umask 077. Podkatalogi models, runtimes, config, benchmarks, logs, results, manifests, rollback. Dokumentacja w Git. Własne HOME, cache, tmp, katalog roboczy i ścieżki ładowania. Żadnych symlinków do produkcji, współdzielonych zapisywalnych cache, kluczy, tokenów ani baz. Manifest zapisuje ścieżki względne, źródła, licencje, rewizje, skróty i właściciela zasobów. Bez autostartu. Procesy testowe w przejściowej grupie systemd użytkownika. Sam osobny katalog nie ogranicza dostępu użytkownika do plików poza nim.

P1 preferuje kontener jednorazowy bez sieci po etapie pobrania, UID użytkownika, bez dodatkowych capabilities, bez privileged, host PID, gniazda Docker i montowań spoza LAB. Tylko kfd i zweryfikowany render Radeona. Dla NPU tylko właściwy accel, dla RTX selektywnie wskazana karta. Przy konflikcie runtime z kontenerem ocenić izolowany proces użytkownika z ograniczeniami systemd i dostępem wyłącznie do wymaganych ścieżek. Wspólne jądro, DDR5, moc, chłodzenie i możliwość resetu pozostają. Bez zmiany UMA, BIOS, sterowników, hosta, usług i projektów.

- Repozytorium modelu 42 049 039 155 B, w tym Engram 20 480 524 288 B i tekst 19 632 291 840 B. Razem z ZIP 43 069 611 900 B. Druga pełna kopia modelu podnosi sumę do 85 118 651 055 B. Używać jednej kopii. Doliczyć wypakowanie, obraz, HIP, COMGR, pliki tymczasowe i trace według manifestów przed transferem. Sprawdzić również filesystem Docker. W P5 dodatkowo około 38,4 GB LowMem lub 45 GB standard według wydawcy.
- 39,16 GiB plików nie określa RSS ani VRAM. Pełna kopia w zwykłym RAM przekracza pojemność. Ustalić mapowanie Engram, przypięcia, bufory inicjalizacji, cache, alokacje urządzenia i udział CPU. NPU standard deklaruje 22,2 GB przypięte, LowMem 4 GB oraz ekspertów CPU z cache plikowym. Nie dodawać GTT do UMA jako niezależnej pamięci. Nie ekstrapolować KV na wszystkie 40 warstw modelu hybrydowego. Na każdym kroku porównać szczyty z rzeczywistym zapasem systemu i wymaganiami usług. Gdy nie da się ograniczyć ryzyka OOM, zatrzymać etap przed ładowaniem.

## Wspólny kontrakt wykonania P1–P9

Przed i po każdym etapie porównać SHA256 presetów, rejestru modeli, jednostek i drop-inów, kodu RM, wersji i aktywności usług, restartów, urządzeń, stanu RM, rezydentności oraz Stage K. Nie haszować sekretów. Różnice wyjaśnić przed kontynuacją. Dowody lokalne według etapu i identyfikatora próby zawierają czas, rewizje, parametry, stan przed/po i przyczynę STOP. Publicznie tylko zanonimizowane podsumowanie. Nie publikować logów, firmware, modeli ani danych dostępowych.

**Koordynacja.** Produkcyjny RM pozostaje jedynym właścicielem kolejki. Odczyt statusu to kontrola wstępna. Kod DIRECT-V2 domyślnie rozszerza pusty wybór zasobów na oba GPU i stosuje barierę bez częściowego przydziału. Profile zewnętrzne dotyczą llama.cpp i Vision. Brak kontraktu na bezpośrednią pracę HIP EP i NPU. Nie podszywać się pod inny profil. Przed wykonaniem potwierdzić dozwolony zakres rezerwacji administracyjnej, faktyczny TTL i obsługę utraty właściciela. Dopiero po zgodzie na okno i rezerwację sprawdzić bez modelu przydział obu GPU, podtrzymywanie, wygaśnięcie i zwolnienie. Nie zaczynać w stanie queued. Utrata heartbeat, zmiana właściciela, niedostępność RM lub restart wymagają lokalnego zakończenia całej grupy LAB przed wygaśnięciem ochrony. Nie polegać na połączeniu zdalnym. Po opróżnieniu urządzeń zwolnić rezerwację i sprawdzić kolejkę.

Jeśli rezerwacja nie obejmuje LAB, wymagane uzgodnione okno z potwierdzonym brakiem wszystkich ręcznych i automatycznych klientów przez cały test, w tym Vision, RADIO i klientów omijających RM. NPU wymaga odrębnej kontroli użytkowników urządzenia i wyłącznego okna. Blokada plikowa chroni tylko współpracujące procesy. Sam monitoring ani deklaracja ciszy nie gwarantują wyłączności. Jeżeli nie da się jej zapewnić bez zmian produkcji, GPU/NPU pozostają NOT_RUN.

**STOP i rollback każdego etapu.** Przed startem sprawdzić pamięć dostępną, PSI, przyrost swap, stan cgroup, VRAM/GTT, aktywne procesy, temperatury, ograniczenia sprzętu, błędy kernela, UPS, wolne miejsce i lokalną ścieżkę zatrzymania. Wyznaczyć zapas z pomiarów produkcji, limitów producenta i obowiązujących zabezpieczeń. Brak podstaw do bezpiecznego limitu blokuje obciążenie. Przy presji, niekontrolowanym swapowaniu, błędach MES/Xid, resecie, przegrzaniu lub kolizji przerwać tylko LAB, zachować dowody i ustalić przyczynę. Bez restartu GPU i usług. Po próbie usunąć własne procesy, mapowania i nasłuchy. Przy pełnym cleanup po decyzji operatora zachować uzgodnione wyniki, zweryfikować realpath i granice montowań, usunąć wyłącznie zasoby z manifestu, w tym własne obrazy i wolumeny. Bez globalnego prune. Sprawdzić miejsce, stan produkcji i brak pozostałości. Przy odchyleniu nie przywracać automatycznie cudzych plików.

## Etapy wykonawcze

Dla wszystkich poniższych etapów wynik początkowy to **NOT_RUN**. Każdy wymaga wspólnego kontraktu, wcześniejszych wyników potrzebnych do danej próby i zgody na zakres. PASS wymaga dowodów oraz kontroli produkcji po zakończeniu. FAIL oznacza potwierdzony błąd lub naruszenie kryterium. UNKNOWN obejmuje niewystarczający dowód. Opcje niedostępne opisujemy osobno. Niepowodzenie ścieżki GPU nie przekreśla niezależnego P5.

### P1 — HIP EP i Qwen4

1. Po zgodzie na P1 przygotować manifest, sprawdzić prywatność katalogu, Stage K, dostępne miejsce i lokalne zatrzymanie bez GPU. Pobrać tylko oficjalne, zaakceptowane artefakty do LAB. Sprawdzić SHA256 ZIP oraz strukturę, prawa i ścieżki archiwum przed rozpakowaniem.
2. Przed wagami sprawdzić obecność model_benchmark, ORT, OGA, hipBLASLt, danych Tensile gfx1150, obiektów GPU, HIP i COMGR. Odczytać ELF, zależności i symbole. Ustalić zgodny runtime. Zakaz wymuszania innego celu GFX, podmiany SONAME i ładowania z produkcji. Brak zgodności kończy próbę z diagnostyką.
3. Po potwierdzeniu okna zweryfikować widoczność tylko Radeona, urządzenie gfx1150 i inicjalizację EP. Zwolnić zasoby przed transferem. Pobrać przypiętą rewizję AMD, zweryfikować SHA256 LFS i identyfikatory Git pozostałych plików, zapisać lokalne SHA256. Sprawdzić pliki zewnętrzne ONNX i plan alokacji przed inicjalizacją modelu.
4. W nowej bezpiecznej rezerwacji wykonać krótki deterministyczny test tekstowy z jawnym małym limitem kontekstu i pojedynczą sekwencją. Zachować ścieżki i skróty załadowanych bibliotek, profil przydziału węzłów ORT, aktywność kerneli HIP związaną z PID, pamięć i wynik. Oddzielić tokenizację i sterowanie CPU od zastępowania operatorów GPU. Sam wzrost zajętości nie jest dowodem.
5. PASS po poprawnej odpowiedzi, powtórzeniu po zwolnieniu, potwierdzonych obliczeniach na 890M, braku niezamierzonego fallbacku i czystym zakończeniu. FAIL przy niezgodnym ABI, błędzie operatora, błędnej odpowiedzi kontrolnej lub naruszeniu izolacji. Wycofać środowisko P1 według manifestu. Bez integracji.

### P2 — kontekst i wydajność

Wejście po P1. Osobna kontrola b13171 na kopii LAB, identyczny tekst, szablon, parametry losowania, budżet wyjścia i reguły EOS. Zapisać rzeczywiste tokeny obu tokenizerów oraz różnice kwantyzacji. Drabina 2048, 16384, 32768, 65536, 131072, 262144, 524288. Wliczyć narzut szablonu i wyjście do limitu. 1048576 wyłącznie po ocenie przyrostów i limitu silnika.

Oddzielić start procesu, zimny model, rozgrzany model, trafienie prefiksu i zmianę końcówki. Nie czyścić cache hosta. Powtarzać próby, raportować liczebność, medianę i rozrzut. Mierzyć ładowanie, TTFT, prefill nowych tokenów, decode po pierwszym tokenie, koszt rund narzędzi, cache, RAM, VRAM, PSI, temperaturę, energię i błędy. Tokeny/J z całki mocy w tej samej granicy pomiarowej, bez sumowania nakładających się czujników. Brak licznika oznacza UNKNOWN. Osobno czas silnika i klienta. Sprawdzić znaczniki z początku, środka i końca. PASS dla długości po zgodnym odtworzeniu bez obcięcia i błędów. FAIL danego poziomu zatrzymuje eskalację. Dowód to seria próbek i odpowiedzi. Wycofać procesy i bufory.

### P3 — FastFlowLM i interfejs

Po P1 i ustaleniu bezpiecznego zakresu P2 skompilować wydanie Linux XRT z OGA. Sprawdzić qwen4-oga-hipep:35b-a3b, źródło modelu i faktycznie załadowany EP. Nie zezwalać na ciche pobranie innego runtime. WebUI LAB z własną bazą, nowym administratorem, wyłączoną rejestracją po inicjalizacji i bez dostępu Warsztatu. Proponowane porty loopback 19300 i 19301, ponownie sprawdzić przed bind. Bez ekspozycji przez proxy i bez importu produkcji.

Testy OpenAI API obejmują SSE, thinking, obraz, ID i argumenty narzędzi, wieloetapowość, korektę błędu, przerwanie, usage, prefix cache, V15 i Work Status. Porównać ostatnie wywołanie z licznikiem silnika. PASS osobno dla funkcji po zgodności z zapisem żądań syntetycznych. FAIL przy utracie ID, błędnym usage lub dalszej pracy po anulowaniu. Usunąć instancję i prywatne wolumeny LAB.

### P4 — dekodowanie spekulacyjne

Po stabilnej kontroli P3 sprawdzić oddzielnie MTP i DFlash2 dla konkretnego modelu, Linux i gfx1150. Dostępność NPU lub innego modelu nie kwalifikuje GPU. Porównać bazę i aktywne warianty na tym samym materiale. Rejestrować liczbę proponowanych i przyjętych tokenów, przejścia do zwykłego decode, szybkość, pamięć, jakość, reasoning i narzędzia. PASS wymaga śladu aktywności i poprawnego wyniku. Nieaktywna ścieżka pozostaje NOT_RUN, błędna weryfikacja FAIL. Wyłączyć wariant i usunąć jego procesy.

### P5 — niezależne NPU

Po potwierdzeniu izolacji i pamięci ocenić HRX bez globalnego XRT oraz izolowany XRT z odpowiednią wersją amdxdna. Najpierw zatwierdzony mały model, ślad zadań NPU i CPU, następnie warianty według zapasu pamięci. Preferowana kolejność qwen4-lowmem:35b-a3b, qwen4:35b-a3b, qwen4-dflash2:35b-a3b. Zmierzyć rzeczywistą pamięć przypiętą, cache dysku, przepustowość, kontekst, energię i udział CPU. PASS dla wariantu z dowodem pracy NPU i bez degradacji systemu. FAIL przy błędach lub presji. Sprawdzić zwolnienie buforów i zamknięcie accel. Bez zmian BIOS i UMA.

### P6 — współbieżność

Wejście po stabilnych testach pojedynczych zasobów. Siedem układów obejmuje trzy pojedyncze, trzy pary i komplet. Utrzymać stały zestaw pracy. Radeon prowadzi analizę, RTX programuje, NPU niezależnie weryfikuje. Dowody to wspólna oś czasu z aktywnością urządzeń, czas zadania, poprawne zadania na godzinę, DDR5, moc, temperatury, degradacja każdej roli i jakość. PASS współbieżności wymaga nakładania obliczeń. Brak zysku oznacza rezygnację z trzeciej roli, błędy wykonania FAIL. Podział jednego modelu tylko przy udokumentowanym backendzie natywnym. Wycofać wszystkie grupy testowe.

### P7 — integracja

Po wyborze silników przygotować wyłącznie kod Gateway i RM z czystej rewizji, odtworzyć konfigurację syntetycznie. Zacząć z atrapami bez urządzeń. RM LAB nie konkuruje z produkcją. Testy sprzętowe tylko w ramach potwierdzonego zewnętrznego przydziału. Sprawdzić /models, /slots, /models/load, /models/unload i ich rzeczywiste odpowiedniki, rezydentność, rezerwacje, NPU, awarię klienta, anulowanie, autoryzację i zwolnienie pamięci. PASS po testach kontraktowych i negatywnych. FAIL za fałszywy stan, kolizję lub wyciek dostępu. Wycofać kopie i lokalne porty.

### P8 — B3 COOP V4.1

Po P7 potwierdzić SHA256 dokładnego promptu V4.1, kryteriów i kopii wejść Volvo ECM4. Brak zgodnego wzorca blokuje porównanie. Odseparować wyniki, stare rozmowy, pamięć agentów i odpowiedzi referencyjne. Jednorazowe projekty Ghidra/ReVa, zgodny QEMU i GDB, Open Terminal, OpenCode oraz WebUI LAB. Bez połączeń z usługami produkcji. Powtórzyć kontrolę llama.cpp w LAB. Oceniać osobno poprawność techniczną oraz samodzielność, użycie narzędzi, kod, błędy, korekty, delegowanie, nadzór, wykorzystanie rezultatów i równoległość. Zachować czas całości i koszt kontekstu. PASS porównania wymaga identycznych kryteriów i śladów wykonania. Skażenie prób oznacza FAIL. Usunąć kopie robocze, porównać skróty oryginałów.

### P9 — decyzja

Po rozliczeniu wszystkich wariantów ze statusami zestawić wydajność, jakość, energię, stabilność, maksymalny potwierdzony kontekst i zgodność. Oddzielić brak pomiaru od słabego wyniku. Przedstawić role, koszty, ryzyko, plan powrotu do b13171 oraz wariant NO_CHANGE. PASS raportu wymaga odtwarzalnych dowodów, jawnych luk i końcowej kontroli produkcji. Niewyjaśnione rozbieżności oznaczają FAIL odbioru. Zamknięcie przez kontrolowany cleanup lub zachowanie wskazanych artefaktów LAB. Każda migracja wymaga oddzielnego projektu i zgody.
