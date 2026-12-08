# P3 — integracja rzeczywista RM Multi-GPU V1

Data: 2026-12-07. P2 przyjęty przez operatora i scalony w PR #207. Baza kodu P3: `16c5ed03ce16d0b1b38df53f6eb2733a0681a6d9`. CI P2 PASS ([run 47911063052](https://github.com/autoklinika/AI-server/actions/runs/47911063052)), niezależny pytest 1179 passed, 9 skipped, 27 subtests passed. Produkcja nadal DIRECT-V2 zgodna ze snapshotem P0 (155/155). W P3 nie wdrażamy nowego schedulera ani nie zmieniamy zatwierdzonego wariantu B.

## P3.1 — konfiguracja wykonawcza i preflight sprzętu

Pakiet przygotowawczy, bez zatrzymywania produkcji:

- Porównać scalony kod i szablony z rzeczywistymi unitami oraz konfiguracją. Rozwinąć istniejące szablony `ai-llama@.service.example`, `models.radeon.ini.example`, `models.rtx.ini.example`, `accelerators.multigpu.json.example` tylko tam, gdzie konieczne. Przypisać dwa endpointy loopback i odrębne grupy cgroup zgodnie z rzeczywistym systemd (uwzględnić domyślną slice jednostek instancjonowanych). Zachować jednoznaczne powiązanie nazwy usługi, endpointu, cgroup i procesu; zweryfikować dokładne inventory. Nie zakładać ścieżki cgroup ani ordinału GPU na podstawie nazwy.
- Powtórzyć odczyt stabilnej tożsamości PCI i weryfikację Vulkan/renderD przed każdym aktywowaniem zasobu. Odtworzyć sprawdzony z P1 natywny cache per instance, uprawnienia, LoadCredential, limit jednej rezydencji i jednego slotu. Nie zmieniać ustawień modeli.
- Gateway obecnie wymaga ai-llama.service, ai-platform-radio i ai-egpu-gen3-ha. Uaktualnić tylko istniejące zależności/startup readiness; nie dopuścić do równoległego uruchomienia starego routera oraz nowego właściciela tego samego GPU. Zachować zależności ai-bridge, analizy WVC i usług użytkownika.
- Zweryfikować istniejące UPS, marker globalny i markery per GPU, reguły zatrzymania wszystkich aktywnych instancji, uprawnienia zapisów i semantykę readiness. Root-only pliki wymagają odczytu przez autoryzowany preflight; nie publikować ich zawartości. Nie osłabiać globalnej blokady i nie zmieniać konfiguracji UPS.
- Przygotować dokładny, sprawdzalny plan okna serwisowego, snapshotu i rollbacku obejmujący również zmiany klienta i root-owned Vision. Wykonać kontrolę szablonów i testy CPU/mock. Przed aktywacją wymagana jest akceptacja tej bramki i odczytowy preflight na hoście.

## P3.2 — istniejący leasing klientów

- Hermes: istniejący `tools/hermes_resource_queue.py` / aktywny helper tworzy generic llm lease dla Telegram/Discord. Zweryfikować faktyczny model i wszystkie operacje używające rezerwacji (w tym Platform API i wywołania narzędzi). Wiązać jednoznaczne zadania z ich rzeczywistym profilem po stronie istniejącej ścieżki klienta. Niejednoznaczne pozostawić w trybie legacy exclusive; nie wybierać GPU z source. Zachować heartbeat, kolejkę, wiadomości, timeout, release i brak podwójnego acquire. Nie włączać dodatkowych modeli Hermes.
- Magazyn RTX: istniejący `integrations/magazyn/ecu_rtx.py` nadal wymaga globalnej bezczynności i generic llm lease. Użyć właściwego modelu OCR i profilu rtx w istniejącym lease; sprawdzać stan właściwego zasobu, a nie globalne active/queued. Zachować globalne UPS/maintenance, aktualne sprawdzenie VRAM po przydziale, fallback OCR telefonu, walidację kompletności odpowiedzi, heartbeat i release. Magazyn AMD: zachować dotychczasowe API i przypisanie modelu. Nie usuwać zabezpieczeń istniejącego klienta.
- Open WebUI, WVC, RAG/BGE, Platform API: zachować adresy, identyfikatory, dotychczasowe ustawienia i statyczny routing; zmienić tylko to, co potrzebne dla potwierdzonej współbieżności. InfoTAB i inne statusy: sprawdzić konsumentów, dostosować minimalnie w zakresie P3; nie przywracać Ollamy/ComfyUI.
- Testy CPU/mock kontraktów aktualnych klientów, w tym mismatch, timeout, anulowanie, legacy fallback i praca na niezależnym GPU. Bez aktualizacji klientów do nowych wersji.

## P3.3 — Vision/RADIO

Obecny root-owned observer już potrafi pobierać snapshot właścicieli dla wskazanych urządzeń. Supervisor używa jednak domyślnego zakresu wszystkich renderD i /dev/kfd oraz hard-coded ai-llama.service. Zachować istniejący zaufany protokół, UID, token, cgroup, PID birth, kontrolę zdarzeń sterownika, marker i niezależny dowód cleanup.

- Najpierw dowieść, że obserwacja i porównania właścicieli rzeczywiście dotyczą tylko Radeona, z prawidłowym traktowaniem /dev/kfd, stable PCI/renderD mapping i cudzych właścicieli. Nie wykluczać RTX na podstawie nazwy procesu; nie ignorować nieznanej własności ani współdzielonego ryzyka. Brak dowodu = zachowanie globalnej wyłączności.
- Dostosować istniejący supervisor i binding Vision do właściwej instancji Radeona. Zmienić zakres jego użycia w obecnym RM dopiero po potwierdzeniu bezpieczeństwa. Bez nowego obserwatora, demona, protokołu, arbitra czy uprawnień do dowolnych ścieżek/urządzeń.
- Zachować istniejący wymóg co najmniej 20 GiB dostępnego RAM przed przygotowaniem Vision (rzeczywisty supervisor). Nie obniżać go po to, aby wymusić równoległość. W P3 zmierzyć zasoby przy RTX aktywnym/rezydentnym; jeśli limit nie jest spełniony, odnotować i nie dopuścić próby.
- Testy CPU/mock istniejącego protokołu i selektywnego ownership. W oknie fizycznym: zatwierdzona statyczna inspekcja PCB z zarejestrowanym obrazem, dowód niezależnej pracy RTX i bezpiecznego zwolnienia Radeona. Bez ruchu robota, bez obejścia Vision/RADIO. Zdalne stanowisko Vision i materiał testowy muszą być dostępne przed wymaganym E2E; brak dostępności oznacza NOT RUN, nie PASS.

## P3.4 — okno integracyjne na rzeczywistej AI Platform

Po odbiorze P3.1–P3.3 CPU/mock oraz akceptacji planu okna: ponowne potwierdzenie bieżącej produkcji, UPS, snapshot, IDLE, leases=0, zero nieznanych właścicieli, kontrolowane wstrzymanie ingress/timerów/usług. Zachować jeden Gateway, publiczne endpointy, istniejące bazy i modele. Uruchomić zatwierdzony kandydat na realnym hoście w kontrolowanym oknie, bez pełnego klonu środowiska. W razie niepewności przerwać; nie usuwać markerów recovery.

Kryteria:
1. Dwa natywne routery, dokładne inventory, prawidłowa tożsamość sprzętu, cgroup, port, model, kontekst i pełny offload zgodnie z profilem. Jeden RM, capacity=2, per_gpu_max_concurrency=1, żadnego bezpośredniego bypassu klientów.
2. Przez Gateway: co najmniej trzy nakładające się zadania Qwen4 Radeon + RTX, fizyczna telemetria obu GPU i czasy generacji; kolejka priorytet/FIFO na jednej karcie, wolna druga karta nie czeka. Porównać wyniki solo/równolegle z P1 na porównywalnym obciążeniu; zastosować uzgodnione progi przed próbą.
3. Niezależna warm residency, RTX Qwen4↔BGE↔OCR RTX, brak wpływu na Radeon, poprawne SSE/anulowanie i cleanup. Pomiary RAM/VRAM, swap, PSI i OOM; zachować preflight oraz warunki przerwania P1 (testowe, nie nowy allocator).
4. E2E istniejących klientów: Hermes Telegram/Discord na Radeonie + Open WebUI na RTX, WVC, Magazyn oba tory OCR, RAG indeksowanie PDF/BGE i chat, Knowledge/Platform API, Vision przy globalnej wyłączności i powrót do LLM. Użyć syntetycznych/testowych danych, bez wysyłania rzeczywistych zewnętrznych wiadomości lub zmiany produkcyjnych danych poza uzgodnioną próbą. Do każdej ścieżki oddzielny dowód, nie zastępować E2E samym HTTP 200.
5. Status API i konsumentów, identyfikacja właścicieli, globalny UPS w dozwolonej symulacji CPU/mock; fizyczna kampania awarii/recovery należy do P4. Bez odłączania GPU, zaniku zasilania czy resetu sterownika w P3.
6. Zakończenie kandydackich usług, dowód zwolnienia GPU i gotowość odtworzenia zweryfikowanego DIRECT-V2. Zgodnie z decyzją operatora 2026-12-08 pozostawić produkcję PAUSED do osobnego polecenia; pełny odbiór wznowienia klientów i Stage K pozostaje wymagany. Przed kolejnym etapem udokumentować wszystkie wyniki i ewentualny rollback. Trwałe przełączenie dopiero w P5.

Workflow: P3.1 jako następny mały pakiet do audytu; następnie P3.2 i P3.3 (kontrola aktualnych komponentów producenta przed zmianą), dopiero P3.4 po ich akceptacji. Nie scalaj kodu przygotowawczego bez niezależnej kontroli. Nie wykonuj P4/P5. Stan P3 obecnie: zakres przygotowany, brak zmian wykonawczych, brak prób fizycznych.

P3.1: [konfiguracja przygotowawcza, wyniki i plan preflight/rollback](P3.1-IMPLEMENTATION.md).
P3.1: TECHNICAL PASS po niezależnym audycie (1183 passed, 9 skipped, 27 subtests)
i akceptacji operatora. Następny pakiet P3.2; aktywacja BLOCKED do P3.3/P3.4,
potwierdzenia budżetu UPS i fizycznego preflight. Cały P3 nie jest odebrany.

P3.2: [implementacja i audyt klienta](P3.2-IMPLEMENTATION.md).
TECHNICAL PASS po A01, 1262 passed, 9 skipped, 27 subtests; operator
zatwierdził. Następny pakiet P3.3. Integracja rzeczywista i odbiór
całego P3 nadal NOT RUN.

P3.3: [implementacja przygotowawcza i warunki niezależnego audytu](P3.3-IMPLEMENTATION.md).
Wariant per-resource NIEAKTYWNY. Kandydat po poprawkach niezależnego audytu
A01–A03: KFD sysfs, multi-global z instancjami native i kolejka Vision podczas
inspect. 91 przypadków P3.3; końcowy sandbox pytest: 1263 passed, 9 skipped,
90 deselected, 27 subtests passed. Trzy nowe testy wątkowego health oraz
poprzednie 87 wyłączeń wymagają audytora poza sandboxem; deselected nie jest PASS.
P3.3 niezaakceptowane; wymagany ponowny pełny audyt i pasywny KFD probe.
P3.4 NOT RUN; root preflight, rzeczywiste GPU-FD/KFD/runtime binding, RAM
oraz blocker UPS P3.1 nadal warunkują dopuszczenie. Cały P3 nie jest PASS.

P3.3: TECHNICAL PASS po A01–A04; 1373 passed, 9 skipped, 27 subtests,
111/111 przypadków P3.3. Operator zatwierdził przejście do P3.4.
Historyczny status P3.4 z 2026-12-07 (zastąpiony decyzją poniżej): preflight rozpoczęty; fizyczne próby NOT RUN. Nadal obowiązują
warunki wejścia, UPS i potwierdzony rollback. Brak trwałej aktywacji
do P5.


## P3.4 — patch mixed backend, decyzja 2026-12-08

Baza: `fd12aded698921b92d4870e7bffe1cb64dd7219d`, gałąź
`dev/rm-multigpu-v1-p34-mixed-backends-20261208`. Kod po niezależnym audycie CPU/mock PASS,
bez commita i fizycznego wdrożenia mieszanego Gateway. Bieżąca decyzja zastępuje wybór
jednej binarki Vulkan z P1; zachowuje wariant B, jeden Gateway/RM/scheduler,
4+3 profile oraz GLOBALNĄ wyłączność Vision. Oba opt-in per-resource pozostają
wyłączone. Produkcja PAUSED, UPS aktywny, P4/P5 NOT STARTED.

Przekazany przez operatora native mixed PASS (CUDA OCR 9/9, Qwen4 obie
kolejności 3/3, BGE 8x1024, pięć czystych wyjść dzieci) nie oznacza P3.4 PASS.
P3.4a/b Vulkan PASS i P3.4c OCR RTX Vulkan FAIL pozostają historyczne.
Lokalne raporty P3.4c-NATIVE-BACKEND-AB-ACCEPTANCE.md oraz
P3.4c-CUDA-ROCM-LAZY-ACCEPTANCE.md nie były odczytywane ani kopiowane.

Minimalna zmiana: prywatny `native_executable` w istniejącym registry,
przekazany do GPUResidency. Multi-resource wymaga jawnej absolutnej ścieżki
oraz zgodnego backend/runtime binding; single-resource DIRECT-V2 zachowuje
ustawienie globalne i legacy RADIO fallback. Ścieżka nie jest publicznym
polem statusu ani selektorem klienta. Backend i binarka mogą być wspólne;
unikalność fizycznego ID, runtime binding, endpointu, cgroup, markerów i modeli
pozostaje. Nie ma fallbacku do innej karty.

Prywatne `scope` i `native_scopes` Gateway/RADIO zawierają teraz także
`backend` i `native_executable`. Wymagają zgodnego wdrożenia obu komponentów;
mieszana wersja kontraktu odmawia pracy. Root nadal czyta istniejący
root-owned registry, sprawdza unit/drop-in, UID, cgroup, PID, birth,
InvocationID i `/proc/exe` konkretnego zasobu. Ścieżka binarki musi być
root-owned, bez zapisu group/other w całej hierarchii i bez aliasów symlink.
Deklaracja `binding_verified` nie zastępuje fizycznego preflight.

### Proponowane pliki i wymagany preflight

Przykłady `ai-llama@radeon.service.d/30-native-backend.conf.example` i
`ai-llama@rtx.service.d/30-native-backend.conf.example` resetują wyłącznie
ExecStart oraz ustawiają WorkingDirectory i LD_LIBRARY_PATH. Instalacja jako
root-owned drop-in jest osobną, jeszcze nieautoryzowaną w tym patchu czynnością.
Proponowane katalogi `/opt/ai-platform/llama-b12974-rocm` i
`/opt/ai-platform/llama-b12974-cuda` wymagają instalacji i preflight. Zachowujemy strukturę bibliotek ROCm _rocm_sdk_core/lib i _rocm_sdk_libraries/lib (w tym gfx1150), CUDA cudart-llama-b12974-bin-ubuntu-cuda-12.8-x64. LD_LIBRARY_PATH drop-inów wskazuje jawnie te podkatalogi; nie spłaszczamy drzewa ani nie używamy bezpośrednio środowiska Vision lub katalogów użytkownika. Template nadal
zachowuje ai-llama, SupplementaryGroups, credential, cache, KillMode,
models-max=1 i brak autoload; porty pozostają 11437/11438.

Przed aktywacją niezależny audyt i operator muszą potwierdzić:

1. Hash/wersję obu fabrycznych buildów b12974 / 72a780e6a i komplet zależności:
   Radeon ROCm 10.0 + zatwierdzony wheel runtime 7.14.1, RTX CUDA 12.8.
   Root ownership, modes, ACL i brak zapisywalnych/symlinkowanych elementów
   binarek, bibliotek i efektywnych unitów; loader nie może sięgać do Vision.
2. Fizyczne ID → ROCm0/CUDA0, właściwe mmproj-device, endpointy, modele 4+3,
   efektywne cgroup/unit, PID/birth/InvocationID i exe routera oraz dzieci.
   Przykładowe deklaracje pozostają disabled/unverified aż do tego odbioru.
3. Qwen4 Radeon lazy-mode=on, RTX auto; konteksty 65536 bez zmiany mmap/mlock.
   Brak zmian progów RAM/PSI/swap, obserwatora, UPS, DeviceAllow i uprawnień.
   Dotychczasowy próg RAM Vision i warunki UPS/recovery nadal obowiązują.
4. Zgodność prywatnego scope Gateway/root oraz rollback obu komponentów
   wraz z registry; snapshot DIRECT-V2 pozostaje drogą powrotu.
5. Dopiero w osobnym zatwierdzonym oknie: cold load obu modeli bez
   preferowania kolejności, długie konteksty, klienci, globalny Vision,
   cleanup i powrót. Bez automatycznego wznowienia produkcji.

### Walidacja patcha CPU/mock

Wyniki poniżej dotyczą wyłącznie tego worktree. Pełny suite jest uruchamiany
z limitem 180 s; znany blocker IPC/TestClient/systemd nie jest obchodzony.

Interpreter: `/home/harrypotter/AI-server/.venv/bin/python`,
`PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1`.

| Przebieg | Rzeczywisty wynik |
|---|---|
| Pierwszy celowany bez wyłączeń, limit 60 s + 10 s | BLOCKED, exit 137, 39 ukończonych przypadków, brak raportu końcowego; zatrzymanie zgodne ze znanym blockerem RADIO/thread IPC |
| Celowany z historycznymi wyłączeniami, przed poprawką fixture | 261 passed, 8 failed, 7 deselected; stara atrapa owned_root miała wyłącznie accelerator_id, bez nowego wymaganego cgroup/exe; uzupełniono kontrakt, bez obchodzenia IPC |
| Celowany po poprawce i testach drop-in | 271 passed, 7 deselected, 1 warning; 2,09 s |
| Dodatkowe testy drift kontraktu | 2 passed, 1 warning; 0,25 s |
| Szeroki z dokładnymi historycznymi wyłączeniami | 1296 passed, 9 skipped, 90 deselected, 27 subtests passed; 15,06 s |
| **Końcowy szeroki CPU/mock** | **1298 passed, 9 skipped, 90 deselected, 11 warnings, 27 subtests passed; 15,25 s; exit 0** |
| Pełny suite bez wyłączeń, timeout -s INT -k 10 180 | **BLOCKED, exit 137**, 22 ukończone przypadki, bez raportu końcowego; następny w kolejności test_analysis_delivery_api/TestClient jest na historycznej liście IPC BLOCKED |
| Końcowa kolekcja / AST zmienionych Python / git diff --check | 1397 przypadków / PASS / PASS |

Przebiegów nie sumować. Pełny suite rozpoczęto przed ostatnimi dodatkami
testów; nie przeszedł do zmienianego obszaru. 90 wyłączeń to dokładne 86
nodeid z sekcji „Wszystkie przypadki BLOCKED” w P2-VALIDATION.md, offline
systemd verify z P3.1 i trzy warianty test_radio_health_timeout_does_not_block_independent_rtx
(admission/begin/verify) z P3.3. Celowane 7 wyłączeń: dwa wątkowe testy klienta
w test_vision_radio_executor, test_knowledge_uses_bound_native_ticket,
offline systemd verify oraz te trzy warianty health. Nie wyłączono całych
plików. 9 skips wymaga opcjonalnych torch/safetensors. Wyłączenia i timeouty
nie są PASS; pełny odbiór wymaga operatora/ChatGPT poza sandboxem.
Nie zmieniano fixture w celu obchodzenia ograniczeń środowiska.

Surowe logi testowe i dokładna lista wyłączeń pozostają wyłącznie lokalnie
w ignorowanym `data/p34/`; nie należą do patcha. Testy korzystają z istniejących
fixture katalogów tymczasowych. Nie odczytywano sekretów/root-only evidence,
nie uruchamiano usług/GPU/klientów ani nie zmieniano innych worktree.
STOP przed deploy, commit, push, merge i fizycznymi testami.

### Niezależny audyt i następny krok (2026-12-08)

Pełny pytest poza sandboxem: 1388 passed, 9 skipped, 27 subtests passed,
19.38 s, exit 0. Porównanie 7/7 presetów z produkcją, kontrola złożonych
unitów offline i integralność 155/155 źródeł DIRECT-V2: PASS.
Uzupełnienie drop-inów o rzeczywiste podkatalogi zależności oraz korekta
bieżących statusów i A05 wynikają z niezależnego audytu. Native CUDA+ROCm
PASS nie jest odbiorem całego P3.4. Produkcja pozostaje PAUSED.

### Końcowy odbiór funkcjonalny P3.4 (2026-12-08)

[Raport](P3.4-FUNCTIONAL-ACCEPTANCE.md): 12/12 PASS, 1403 passed, 9 skipped,
27 subtests passed. Poprawki RADIO DeviceAllow i schematu RAG zweryfikowane
fizycznie. Wyniki historyczne powyżej nie są stanem bieżącym. Pełne wznowienie
produkcji i osobna próba równoczesna Hermes + Open WebUI nadal OPEN.
