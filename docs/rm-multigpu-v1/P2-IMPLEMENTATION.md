# P2 — implementacja po niezależnym audycie

Baza: `fac4c6dcee2e6f958f6205d20545f53e38110f5f`, worktree
`rm-multigpu-v1-p2-20261207`, branch `dev/rm-multigpu-v1-p2-20261207`.
Wariant B. **Bramka techniczna CPU/mock P2: PASS po A01–A07; oczekuje przeglądu i scalenia PR. Nie jest to zgoda na aktywację P3.**

## Końcowy odbiór techniczny — A07

Niezależna poprawka i audyt 2026-12-07. Trzy istniejące pliki wykonawcze
(`gateway/app.py`, `gateway/residency.py`, `platform/provider.py`) wykorzystują
wspólny odczytowy `GPUResidency.native_health()` i istniejące `model_states(expected)`.
Gateway oraz Platform readiness sprawdzają dokładny zestaw profili wszystkich
aktywnych routerów; nieaktywne deklaracje pozostają bez połączenia. Health jest
odczytowy i nie zmienia rezydencji, leasingu, markerów, kolejki ani dowodów
własności. Nieprawidłowe inventory nie jest pozytywnym dowodem wyładowania.
26 nowych testów A07 PASS, niezależne reprodukcje A01–A07 PASS.
Pełna niezależna kolekcja: 1179 passed, 9 skipped, 27 subtests passed.
Brak nowych klas wykonawczych i zmian parametrów 7 presetów.
[Końcowa walidacja](P2-VALIDATION.md) ma pierwszeństwo przed historycznymi
wynikami niżej. Wdrożenie i fizyczne odbiory P3–P5 nie były wykonywane.

## Historia implementacji przed końcowym odbiorem


## Korekta po niezależnym audycie: P2-A01–A06

Operator zatwierdził jeden pakiet naprawczy na istniejącym niezacommitowanym
P2. Zachowano wszystkie 20 plików pakietu, architekturę B, istniejące locki,
jeden scheduler/RM, native lifecycle i osobne fabryczne routery. Nie zmieniono
szablonów P3, UI, main ani HEAD. Nie wykonano commita, PR, wdrożenia lub GPU.
Wynik poprzedniego niezależnego audytu: 1121 passed, 9 skipped,
27 subtests passed; mimo tego audyt BLOCKED. Poniższe poprawki wymagają ponownego
niezależnego audytu; poprzedni PASS testów nie oznacza odbioru bieżącego kodu.

| ID | Pliki core | Zmiana i dowód regresji w `tests/test_rm_multigpu_p2.py` | Ograniczenia / pozostały audyt |
|---|---|---|---|
| A01 | `gateway/app.py`, `residency.py`, `resource_leases.py` | Osobny trwały globalny `gateway_gpu_marker`; startup fail closed także przy błędzie odczytu. Marker karty oznacza lokalny zakres dopiero po dokładnym inventory i tożsamości routera; stary/nieznany zakres promowany globalnie. `GLOBAL-UNCERTAIN` zachowuje szerszy zakres również w istniejącym markerze karty. `_block` Vision i niepewny warm shutdown używają tego samego fence. 11 przypadków `test_a01_*`: nowe instancje aplikacji z tym samym katalogiem, lokalny zakres, nieznany crash marker, timeout przed dowodem, Vision, warm shutdown, zapis i fsync. | CPU/mock nie dowodzi fizycznej izolacji PCI/runtime. Przy odmowie storage RAM pozostaje blocked, `fence_persisted=false`, log NOT CONFIRMED; nie obiecujemy trwałości bez potwierdzenia zapisu. Globalnego markera nie usuwa aplikacja. Audyt: crash/recovery i storage fault injection. |
| A02 | `gateway/scheduler.py` | Niewykonalny legacy pozostaje pending bez częściowego grantu i bez bariery dla zdrowej karty. Po odzyskaniu dostępności wraca bariera od pierwotnego numeru kolejności. `test_a02_*`: heartbeat legacy, właściciel A zatrzymany, B dostaje grant, po symulowanym recovery wyłączny legacy wyprzedza nowszy job. | Brak automatycznego recovery/preempcji; dostępność zmienia istniejący guard. Dotychczasowy test starvation/FIFO zachowany. |
| A03 | `providers/accelerators.py`, `gateway/app.py`, `native.py`, `resource_leases.py` | Aktywne zasoby pochodzą z istniejącego rejestru (`enabled && binding_verified`). Disabled/unverified są widoczne diagnostycznie, bez klienta/routera i bez udziału w wymaganej wyłączności. Nieaktywna deklaracja może nie mieć modeli. 4 przypadki `test_a03_*`: konfiguracja od startup, brak modeli, brak zapytań do C, zdrowe A/B, legacy LLM/Vision, odmowa profilu C, rzeczywiste HTTP 503 na A degraduje health. | Wyłączenie deklaracji nie kasuje istniejących markerów: nieznany zakres starego fence nadal globalnie blokuje. Konfiguracja bez żadnego odebranego zasobu nie uruchamia Gateway. Audyt: statyczna mapa deklaracji i aktywnych zasobów. |
| A04 | `gateway/native.py`, `residency.py`, `app.py` | `model_states(expected)` porównuje dokładny zestaw profili przypisanego runtime. Kontrola w `native_idle`, `_verify_resident`, load, unload i `wait_unloaded`. 9 przypadków `test_a04_*`: obce, brakujące, puste, powtórzone i niepoprawne inventory; drift przy warm, cleanup, po odtworzeniu aplikacji i po unload przed zwolnieniem markera. Brak load przy błędzie preflight; niepewny ticket pozostaje. | Brak nowego monitora. Dowody są punktowe, następna operacja lifecycle ponownie je sprawdza. Tożsamość sprzętu/endpoint↔cgroup pozostaje bramką P3. |
| A05 | `providers/accelerators.py`, `gateway/resource_leases.py`, `app.py` | Rejestr odrzuca profile native bez `llm` oraz bindingi LLM/Vision bez odpowiedniej klasy pracy. Nieaktywny GPU Vision odrzucany przed rezerwacją. 4 przypadki `test_a05_*`: trzy konflikty konfiguracji i wyłączony binding Vision; brak grantu, zdrowy LLM nadal działa. | Zachowany single-resource: sama rezerwacja nie potwierdza dostępności executora; jego istniejąca weryfikacja pozostaje przy begin-use. Globalna wyłączność Vision do odbioru P3. |
| A06 | `gateway/scheduler.py`, `platform/api.py` | Publiczne `max_concurrency` oraz `effective_capacity` oznaczają pojemność całego schedulera; `per_gpu_max_concurrency` oznacza dotychczasowe ustawienie 1. 3 przypadki `test_a06_*`: równoczesne aktywne tickety i status dla 1/2/3 GPU; wariant disabled w A03 ma pojemność 2. | Pojemność to liczba odebranych aktywnych kart, nie chwilowo wolne sloty. Recovery/UPS raportowane osobno jako blokady. Wewnętrzny `scheduler.max_concurrency` i `gateway_max_concurrency` pozostają 1. UI korzysta z poprawionego starego pola; brak edycji UI. |

Fixture `tests/native_gateway_fixture.py` rozszerzono o edycję deklaracji **przed**
walidacją rejestru i utworzeniem aplikacji. Nie zastępuje walidacji przez mutację
zamrożonych obiektów po startup. Wszystkie stare testy i ich asercje zachowano.

Marker globalny i markery kart muszą mieć osobne, niepokrywające się ścieżki.
Lokalne markery crash/warm pozostają aż do zweryfikowanego recovery; normalny
udany unload nadal usuwa wyłącznie własny token zgodnie z istniejącym lifecycle.
Shutdown nie przekształca już znanej lokalnej blokady w nieznaną tylko dlatego,
że aplikacja kończy lifespan. Żaden marker zastany na startup nie jest czyszczony.

Pełne wyniki, logi i jawne wyłączenia środowiskowe: [P2-VALIDATION.md](P2-VALIDATION.md).

## Inwentaryzacja i zmiana

- Gateway: `proxy_scheduled` obsługuje zgodność Ollama/OpenAI, wymuszenie WVC,
  historyczny identyfikator RTX 32k/realny kontekst 64k, OCR domyślny/LM0/RTX,
  embeddingi i SSE. `NativeModels.resolve` waliduje profile. Rozwiązany natywny
  model wyznacza zasób przed acquire lub begin_use; klient i rezydencja są
  wybierane dopiero z ticketem. Tokenizacja, stream i cleanup używają tego klienta.
- `AcceleratorRegistry`: rozszerzone istniejące deskryptory, bez nowego rejestru.
  Dane tożsamości, zatwierdzonego bindingu, endpointu, cgroup, markera i lista
  natywnych profili są konfiguracją operatora. Sprawdzane są referencje, pokrycie
  modeli, jednoznaczność i rozdzielenie domen. Disabled/unverified nie dostaje grantu.
  Flaga `binding_verified` jest zapisem odbioru operatora, **nie sondą sprzętu**.
- `PriorityScheduler`: jeden heap, lock, licznik ID i historia. Dodane
  `resource_ids` oraz prywatny `native_model` do istniejących rekordów/ticketów.
  Zachowano bezargumentowy `release_guard` dla single-resource; hook
  `resource_guard(ticket)` sprawdza własność wskazanych zasobów.
  Jedno zajęcie per zasób; liczba jobów nie jest liczbą zajętych GPU. Ominięcie
  zajętej karty nie zmienia priorytetu/FIFO konkurentów tej samej karty.
- `ResourceLeaseRegistry`: model/profile to opcjonalne pola istniejącego POST
  `/resource/leases`. Capability nadal określa dozwolone użycia. Jawny model
  wiąże lease z dokładnym profilem; begin_use odrzuca inny profil również na tej
  samej karcie. Nie ma ponownego acquire. Generic llm/external/embeddings i Vision
  konserwatywnie rezerwują wszystkie aktywne, odebrane zasoby jednym ticketem.
- Gdy taki wyłączny legacy ticket jest wykonalny i czeka, późniejsze zgłoszenia (także o wyższym
  priorytecie) nie są przyjmowane przed nim. Starsze konkurujące zgłoszenia
  kończą się według dotychczasowego priorytetu/FIFO. Brak częściowego grantu i
  hold-and-wait; nie jest to publiczne API dowolnych grup GPU.
- Lifespan tworzy klienta HTTP, istniejący `GPUResidency` i stateless
  `NativeLifecycle` per aktywny, odebrany zasób. Nie zmieniono algorytmów producenta
  ani dowodów router/child, idle slot i unload. Zamknięcie obejmuje wszystkie
  rezydencje. Niepewność zachowuje marker i ticket; reaper nie porzuca lease po
  błędzie ani nie przerywa wygaszania niezależnych, bezpiecznych lease.
- Platform API: oba dodatkowe acquire (Knowledge RAG oraz AI/benchmark) rozwiązują
  model przed admission. `GatewayLLMAdapter.for_ticket` wiąże istniejący adapter
  z przydziałem; nie dodaje HTTP ani kolejki. Provider testowy bez bindingu jest
  dozwolony wyłącznie w dotychczasowym trybie single-resource.
- Vision pozostaje globalnie wyłączne. Przed istniejącym `VisionLifecycleAdapter`
  wszystkie natywne rezydencje są wyładowywane i sprawdzane. Wybór rezydencji
  Vision wymaga jawnego provider bindingu; legacy identyfikator nadzorcy
  `local-primary` pozostaje bez zmian. Nie zmieniono obserwatora ani nadzorcy.
- UPS i maintenance są globalne. Heartbeat i release pozostają dostępne.
  Nieznana własność/identity, niespójny marker lub konfiguracja blokują globalnie;
  deadline izolowanego natywnego endpointu zatrzymuje jego zasób. Flaga odbioru
  bindingu nie zastępuje przyszłego fizycznego badania domen awarii P3/P4.

## Status i sprawdzeni konsumenci

Publiczne ścieżki i dotychczasowe pola pozostają. `job.resource_ids` wskazuje
przydział, `resources` pokazuje active/queued/admission_blocked per zasób;
`accelerators.devices` zawiera rezydencję i liczniki. Prywatny binding modelu
nie jest serializowany w historii jobów. Tożsamość sprzętu, endpointy i ścieżki
cgroup/markerów nie trafiają do publicznego statusu.

- `active_count`/`queued_count`: unikalne joby, również dla lease wyłącznego.
- Publiczne `max_concurrency == effective_capacity`: maksymalna liczba niezależnych
  jobów na aktywnych, odebranych GPU. `per_gpu_max_concurrency=1`; blokady zdrowia
  i UPS nie zmieniają pojemności konfiguracji. Disabled/unverified jej nie zwiększa.
- Główne `admission_blocked`: blokada **globalna**, nie suma blokad lokalnych.
  Lokalne blokady są w `resources`. Nie stosować głównego pola jako dowodu,
  że dowolny model jest gotowy.
- `gpu_residency`: w multi aggregate `blocked`, jeśli dowolna karta wymaga
  recovery; wspólny stan, jeśli wszystkie są jednakowe; inaczej `mixed`.
  `native_model=null` nie oznacza braku modeli: szczegóły są w `resources`.
  `cleanup_evidence=null` w agregacie nie udaje wspólnego dowodu zwolnienia.
- Agregat RM: kolejność BLOCKED > SWITCHING > RUNNING > IDLE z widoków per GPU.
  Dwa poprawne tickety na odrębnych kartach nie oznaczają błędu.
- Gateway health i Platform health są zdegradowane przy dowolnym recovery;
  gotowość poprawnej karty jest nadal odrębna od zdrowia całej platformy.
  Platform observability/system-map uwzględnia ten stan.
- Sprawdzono `platform/api.py`, `control_center/static/app.js`, testy kontraktów
  i kompatybilności, `platform/observability.py`,
  `deploy/direct-v2/wait_gateway_ready.py` i `integrations/magazyn/ecu_rtx.py`.
  Preflight Magazynu pozostaje konserwatywny (wymaga globalnej bezczynności);
  jego migracja do jawnego model bindingu należy do P3. Panel wyświetla stan RM i GPU, nie podejmuje decyzji o
  przydziale. Według P0 InfoTAB nie konsumuje tych agregatów; nie wykonano nowego
  odczytu produkcyjnej konfiguracji InfoTAB.

## Konfiguracja, aktywacja i rollback

Brak danych runtime w `gateway_accelerator_registry` zachowuje single-resource
DIRECT-V2. Multi nie włącza się sam. `gateway_max_concurrency` musi pozostać 1;
pojemność pochodzi z rozłącznych zasobów, a nie zwiększenia tego limitu.

Szablony (nie zainstalowane):

- `deploy/direct-v2/accelerators.multigpu.json.example`: mapa siedmiu profili,
  zasoby wyłączone i niezweryfikowane, jawne placeholdery tożsamości/bindingu.
  Do ustawienia `gateway_accelerator_registry` w istniejącym mechanizmie Settings
  (`AI_BRIDGE_GATEWAY_ACCELERATOR_REGISTRY`, wartość JSON).
  Wpis `vision-local` wymaga obecnego, skonfigurowanego wykonawcy Vision.
- `models.radeon.ini.example` / `models.rtx.ini.example`: dokładny podział sekcji
  obecnego `models.ini.example`; wartości wszystkich opcji pozostają identyczne.
- `systemd/system/ai-llama@.service.example`: istniejący unit sparametryzowany
  instancją, presetem i portem z pliku `/etc/ai-platform/llama/%i.env`
  (`NATIVE_PORT=11437` dla szablonu Radeon, `11438` dla RTX).
  Każdy router ma models-max=1. Brak instalacji unitów lub zmian hosta.

Aktywacja wymaga osobnego odbioru P3: faktyczna stabilna tożsamość urządzenia,
zgodność runtime bindingu/presetu, osobne endpointy/cgroup/markery, właściwe
uprawnienia, zależności systemd i kontrolowane przełączenie. Same ordinaly
Vulkan ani placeholder `P3-VERIFY-*` nie są dowodem. Rollback konfiguracji:
po bezpiecznym zakończeniu właścicieli powrót do istniejącego single-resource
rejestru, unitu i presetu; nie usuwać markerów recovery. Fizycznego rollbacku
w tej sesji nie wykonywano.

## Bramki i ograniczenia

Wyniki wykonania i lista blokad środowiska: [P2-VALIDATION.md](P2-VALIDATION.md).
Nie uruchamiano GPU, endpointów produkcyjnych, sieci, instalacji zależności,
zmian usług, commita, push, merge ani PR. Aktywna CI została odczytana; zdalnego
workflow nie uruchamiano.

C01/C03: tylko mock endpointów/cgroup/rezydencji, bez dowodu fizycznej pracy.
C02/C04/C07: ten sam scheduler obsługuje dwa i trzy skonfigurowane zasoby.
C05: stare kontrakty zachowane, lecz pełna bramka regresji pozostaje zależna od
niezablokowanego wykonania kolekcji. C06: CPU/mock guardy i marker, bez fizycznej
kampanii awarii. C08: istniejące komponenty, bez nowych usług i managerów.

Następny krok: niezależny audyt całego diffu i powtórzenie pełnego `pytest -ra`
w zatwierdzonym środowisku umożliwiającym testowe IPC. Dopiero po decyzji operatora
można planować osobne P3. Ten dokument nie oznacza przyjęcia P2.

## Lista zmienionych plików

| Plik | Zakres |
|---|---|
| `src/ai_bridge/providers/accelerators.py` | Pola bindingu, walidacja, bezpieczny status |
| `src/ai_bridge/settings.py` | Komentarz istniejącej opcji konfiguracyjnej |
| `src/ai_bridge/gateway/native.py` | Powiązanie rozwiązanego profilu z rejestrem |
| `src/ai_bridge/gateway/jobs.py` | Metadata zasobu i prywatny model |
| `src/ai_bridge/gateway/scheduler.py` | Dispatch per zasób, atomowa wyłączność, guardy |
| `src/ai_bridge/gateway/resource_leases.py` | Kontrola użycia, globalny Vision, expiry i agregacja |
| `src/ai_bridge/gateway/residency.py` | Przekazanie niepewności do globalnego fence |
| `src/ai_bridge/gateway/app.py` | Lifespan per GPU i wszystkie ścieżki Gateway |
| `src/ai_bridge/gateway/engine_state.py` | RM per zasób i agregat |
| `src/ai_bridge/platform/provider.py` | Istniejący adapter związany z ticketem |
| `src/ai_bridge/platform/api.py` | Knowledge/AI/benchmark admission i status |
| `tests/native_gateway_fixture.py` | Osobne mocki endpointów/cgroup, także trzecia karta |
| `tests/test_gateway_jobs.py` | Jawna lista nowych pól, brak wycieku modelu |
| `tests/test_rm_multigpu_p2.py` | 52 przypadki P2 CPU/mock (32 nowe A01–A06); Knowledge nadal BLOCKED |
| `deploy/direct-v2/accelerators.multigpu.json.example` | Nieaktywny szablon rejestru |
| `deploy/direct-v2/models.radeon.ini.example` | Podzbiór obecnego presetu, 4 profile |
| `deploy/direct-v2/models.rtx.ini.example` | Podzbiór obecnego presetu, 3 profile |
| `deploy/direct-v2/systemd/system/ai-llama@.service.example` | Szablon istniejącego routera per instancja |
| `docs/rm-multigpu-v1/P2-IMPLEMENTATION.md` | Kontrakty, konfiguracja i przekazanie |
| `docs/rm-multigpu-v1/P2-VALIDATION.md` | Wyniki i pełna lista blockerów/pominięć |
