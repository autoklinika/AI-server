# P2 — pakiet implementacyjny dla Codexa: jeden RM, niezależne GPU

Status: przygotowany po zatwierdzeniu B przez operatora, 2026-12-07. Nie oznacza wdrożenia ani rozpoczęcia fizycznych prób P2/P3.

## Baza i cel

Pracuj na aktualnym main po scaleniu dokumentacji P1; bazowy kod DIRECT-V2 pozostaje w 14cd490f974d54f179c142cfbd2f16b0d50f9610. Przeczytaj ROADMAP.md, P0-ACCEPTANCE.md, P1-ACCEPTANCE.md oraz aktywny kod i testy, nie wcześniejsze branche eksperymentalne. Operator zatwierdził B: jeden fabryczny router llama.cpp b12974 na każdą kartę, models-max=1, osobny endpoint, preset i cgroup, jeden istniejący RM. W P1 oba warianty działały; B wybrano ze względu na zgodność z obecnym dowodem własności router + child i izolację lifecycle, nie marginalną różnicę wydajności.

Cel P2: minimalnie rozwinąć obecne przyjmowanie, kolejkę, leasing i lifecycle, tak aby zweryfikowane profile korzystały niezależnie z przypisanych GPU. Jeden scheduler, jedna ewidencja zadań, jedna instancja Gateway, jeden właściciel przydziału. Nie implementuj dodatkowych schedulerów, brokera, koordynatora, monitorów, warstwy RPC, własnego runtime, dynamicznej alokacji, model splitting, failover ani preempcji. Nie zmieniaj wag, kwantyzacji, kontekstu, cache, priorytetów, polityki RAG, UPS ani wersji runtime.

## Pakiet zmian

### P2.1 — konfiguracja i binding

- Wykorzystaj istniejący AcceleratorRegistry i NativeModels.resolve; dołącz minimalne brakujące dane: identyfikator zasobu, stabilna tożsamość urządzenia, zatwierdzony binding runtime, lokalny endpoint, ścieżka cgroup i marker recovery oraz przypisanie profili. Nie twórz drugiego rejestru ani nie zakładaj nazw Radeon/RTX w algorytmie.
- Statyczne przypisania siedmiu profili zgodne z ROADMAP; zachowaj publiczne identyfikatory, aliasy, wymuszone profile i historyczne 32k dla RTX. Wybór wyłącznie po walidacji modelu/profilu, przed admission. Klient nie podaje własnego URL, ordinału GPU ani dowolnego bindingu.
- Wykorzystaj obecne szablony systemd i presety; wyłącznie szablony konfiguracji w repo, bez instalowania unitów lub zmian hosta w P2. Weryfikacja rzeczywistej tożsamości i oddzielnych cgroup/endpointów będzie bramką aktywacji P3. Ordinal Vulkan samodzielnie nie wystarcza. Nieznany, niezweryfikowany lub wyłączony zasób nie może uzyskać grantu. Nieznane lub sprzeczne konfiguracje fail closed. Trzeci zadeklarowany zasób obsłużyć w testach tym samym schedulerem; nie aktywować go produkcyjnie.

### P2.2 — istniejąca kolejka i rezerwacje

- W src/ai_bridge/gateway/scheduler.py zachowaj PriorityScheduler, obecny lock, identyfikatory, priorytety numeryczne, FIFO, historię, acquire/reserve/release i brak preempcji. Rozszerz istniejące rekordy job/metadata/ticket o przypisany zasób. Jeden aktywny ticket lub lease na GPU; drugi ticket dla tej samej karty zawsze czeka. Globalne liczniki zadań nie są liczbą posiadanych GPU.
- Kolejka zachowuje limit 128 i porządek priorytet/FIFO dla konkurujących o ten sam zasób. Oczekiwanie na zajęte GPU nie blokuje gotowego zadania na wolne GPU. Minimalna zmiana obecnego dispatch; atomowe przyjęcie i zwolnienie pod dotychczasowym lockiem. Nie zwiększaj po prostu max_concurrency na 2.
- Release guard kontroluje zasób posiadany przez zwalniany ticket, a nie globalną rezydencję. Błąd cleanup zachowuje ticket, lease i marker. Obsłuż anulowanie przed grantem, w oknie grant/await, w trakcie przygotowania, streamingu, release i expiry. Tylko potwierdzony cleanup umożliwia zwolnienie zasobu.
- Zmiana w resource_leases.py/admission.py: zachowaj endpointy i semantykę istniejących lease, rozróżnij capability od wyboru urządzenia. Nowe rezerwacje z jednoznacznie zwalidowanym modelem/profilem przypisz przed grantem; begin_use musi odrzucić próbę użycia profilu na innym GPU. Żadnego podwójnego acquire ani zmiany karty aktywnego lease.
- **Konserwatywna zgodność wsteczna:** starsze lease bez jednoznacznego przypisania (np. generic llm/external) pozostają wyłączne dla wszystkich zasobów potrzebnych do ich dozwolonych użyć; nie zgaduj z pola source. Przydział jednego wyłącznego legacy ticketu ma być atomowy w tym samym schedulerze, bez częściowego hold-and-wait. Nie rozszerzać tej polityki na dowolny gang scheduling modeli; tylko ochrona dotychczasowego kontraktu. W przypadku takiej oczekującej rezerwacji zdefiniować i przetestować zasady kolejności tak, by nie zagłodzić jej strumieniem zwykłych zadań. Nie wprowadzaj obowiązkowych nowych pól do starych klientów. Dostosowanie konkretnych klientów do jawnego model binding należy do P3.

### P2.3 — rezydencja i ścieżki inferencji

- Wykorzystaj GPUResidency z residency.py, native.py (router_identity, resident_identity, wait_unloaded), istniejące NativeLifecycle i systemd. W lifespan Gateway utwórz jedną instancję istniejącego lifecycle per skonfigurowany zasób z właściwym natywnym klientem HTTP, cgroup i markerem. Bez dodatkowego managera rezydencji. Nie kopiuj algorytmów load/unload, slot idle i identyfikacji procesów.
- W app.py rozwiąż model i profil przed acquire/reserve i wybierz właściwy klient/residency dopiero zgodnie z przydzielonym ticketem. Ten sam zasób do przygotowania, tokenizacji embeddingów, inferencji, streamingu, finalizacji i zwolnienia. Zachowaj istniejące kontrakty Ollama-compatible API i OpenAI-compatible API jako warstwy zgodności, bez przywracania runtime Ollama.
- Uwaga: platform/api.py posiada dodatkowe punkty acquire (Knowledge RAG oraz Platform AI/benchmark); GatewayLLMAdapter w platform/provider.py wykonuje inferencję wewnątrz już przydzielonego ticketu. W P2 uwzględnij te ścieżki i ich rozwiązywanie modelu przed admission; nie dodawaj ponownego acquire przez HTTP. W przypadku legacy/testowego providera bez jednoznacznego bindingu stosuj dotychczasowy tryb zgodności wyłącznie w kontrolowanej konfiguracji, nie przypadkowy wybór GPU.
- Warm Residency Qwen4 RTX i BGE niezależna od pracy Radeona. Czysty slot idle to nie brak rezydencji; zachowaj istniejące warunki dowodu i marker crash fence per zasób. Zweryfikowany błąd jednej karty nie blokuje niepowiązanej karty; nieznana domena awarii, niespójny binding, wspólne ryzyko, UPS lub maintenance oznaczają odpowiednią blokadę globalną. Nie resetuj GPU i nie usuwaj markerów recovery.
- Vision/RADIO: zachowaj obecną globalną wyłączność i istniejące dowody nadzorcy aż do odbioru P3. Obecny obserwator obejmuje wszystkie renderD i /dev/kfd, więc przed Vision także inne rezydentne modele muszą być bezpiecznie zwolnione zgodnie z istniejącą kontrolą. Nie włączaj równoległego Vision+RTX w P2. Nie modyfikuj uprzywilejowanego obserwatora ani supervisora w tym pakiecie.
- UPS i maintenance pozostają globalne. Shutdown obejmuje wszystkie lifecycle; dowód zakończenia i rezydencja wszystkich kart są odrębne od gotowości drugiej karty. Nie udawaj PASS, jeśli cleanup nie jest potwierdzony.

### P2.4 — status i kompatybilność

- Zachowaj publiczne adresy, identyfikatory, kody odpowiedzi i istniejące pola statusu, priorytety, metadane, SSE, leasing, heartbeat, timeout i anulowanie. Dodaj do istniejącego statusu identyfikator GPU oraz stan/rezydencję/active/queued per zasób; agregaty active_count/queued_count liczą unikalne joby. Udokumentuj kompatybilną semantykę agregatu RM/gpu_residency/admission_blocked/health i polegaj na sprawdzonych konsumentach. Nie zwracaj sekretnych ścieżek, kluczy ani wewnętrznych endpointów. Nie zastępuj nieznanego stanu wartością idle.
- Zostaw aktualny wariant single-resource DIRECT-V2 jako bezpieczny tryb konfiguracji/rollback, bez równoległej drugiej implementacji. Brak nowej konfiguracji per GPU ma zachować dotychczasowe zachowanie. Nie włączaj multi-GPU samoczynnie.

## Bramka P2 — dowody CPU/mock

Rozbuduj istniejące testy i native_gateway_fixture.py; bez prawdziwych GPU, bez drugiej produkcji i bez nowych fixture-runtime'ów, jeśli obecne można rozszerzyć. Minimalny zestaw:
1. Dwie różne karty: dwa równoczesne, odrębne aktywne tickety; ta sama karta: serializacja również dla różnych modeli, priorytet i FIFO; brak head-of-line blocking wolnej karty.
2. Trzeci skonfigurowany zasób bez zmiany kodu, disabled/unknown/duplicate/unverified/mismatched binding odrzucone.
3. Lease jednoznaczny: poprawny grant i begin_use, odrzucenie innej karty/modelu nieobjętego kontraktem, brak ponownego acquire. Legacy generic lease zachowuje dotychczasowy kontrakt i bezpieczną wyłączność; brak częściowego grantu i starvation.
4. Anulowanie/timeout/TTL/heartbeat w każdym istotnym stanie, jednorazowe zwolnienie, brak orphan grantów, powtórne release, niezgodność identity; awaria cleanup nie zwalnia niepewnego zasobu.
5. Oddzielne mocki endpointów/cgroup: operacja load/unload/slot/embedding/SSE na GPU A nie wywołuje operacji na B; warm resident pozostaje i zmienia model wyłącznie lokalnie.
6. HTTP/Platform/Knowledge ścieżki używają tego samego ticketu i właściwego modelu; zachowane historyczne ID, profile, limity, SSE i istniejący status single-resource. Błędne endpointy/rejestr/binding fail closed; nie ma bypass.
7. UPS/maintenance/globalna niepewność blokują wszystkie przyjęcia, odczyt/heartbeat/release nadal zgodne z aktualnym kontraktem; częściowa awaria z udowodnioną izolacją nie wypuszcza niepewnego ticketu.
8. Legacy Vision globalnie wyłączne w P2, zachowanie istniejących dowodów i cleanup. Testy P3 i P4 nie mogą być deklarowane jako wykonane.
9. Cała dotychczasowa kolekcja pytest -ra, aktywna CI i kontrola składni. Bazowy wynik 1101 passed, 9 opcjonalnych skipped, 27 subtests passed. Nie usuwaj ani nie maskuj niezaliczonych testów. Podaj rzeczywiste nowe liczby i wszystkie pominięcia.

## Procedura Codexa i przekazanie

Pracuj na nowym branchu roboczym od main po scaleniu P1. Najpierw przedstaw krótki audyt rzeczywistych punktów wejścia i proponowany minimalny diff. Następnie implementuj wyłącznie P2 w zwykłym repozytorium i istniejącym środowisku testowym. Wykorzystuj aktualne komponenty; każdą konieczną nową klasę/pole uzasadnij brakiem odpowiednika. Nie uruchamiaj produkcji, nie zatrzymuj usług, nie korzystaj z sudo, nie uruchamiaj natywnej inferencji na realnym GPU, nie modyfikuj lokalnych sekretów ani rejestrów produkcyjnych. Nie scalaj. Nie uruchamiaj P3/P4. Dostarcz jeden reviewable pakiet: commit/branch, lista zmienionych plików i uzasadnienie, testy i ich wyniki, lista ryzyk i ograniczeń, zgodność z C01–C08 i sposób dalszego odbioru. P2 jest zaliczony dopiero po niezależnym audycie i pozytywnej bramce CPU/mock. Fizyczne wdrożenie następuje w P3–P5 po dalszych decyzjach.
