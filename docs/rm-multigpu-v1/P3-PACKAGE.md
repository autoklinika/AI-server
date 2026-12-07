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
4. E2E istniejących klientów: Hermes Telegram/Discord na Radeonie + Open WebUI na RTX, WVC, Magazyn oba tory OCR, RAG indeksowanie PDF/BGE i chat, Knowledge/Platform API, Vision + RTX i powrót Radeona do LLM. Użyć syntetycznych/testowych danych, bez wysyłania rzeczywistych zewnętrznych wiadomości lub zmiany produkcyjnych danych poza uzgodnioną próbą. Do każdej ścieżki oddzielny dowód, nie zastępować E2E samym HTTP 200.
5. Status API i konsumentów, identyfikacja właścicieli, globalny UPS w dozwolonej symulacji CPU/mock; fizyczna kampania awarii/recovery należy do P4. Bez odłączania GPU, zaniku zasilania czy resetu sterownika w P3.
6. Zakończenie kandydackich usług, dowód zwolnienia GPU, przywrócenie zweryfikowanego DIRECT-V2 i klientów oraz Stage K PASS. Przed kolejnym etapem udokumentować wszystkie wyniki i ewentualny rollback. Trwałe przełączenie dopiero w P5.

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
P3.4: preflight rozpoczęty; fizyczne próby NOT RUN. Nadal obowiązują
warunki wejścia, UPS i potwierdzony rollback. Brak trwałej aktywacji
do P5.
