# AI Platform — llama.cpp Migration V1

**Dokument:** LCM-ROADMAP-V1 | **Wersja:** 1.0 | **Data:** 2026-12-05  
**Status:** PROPOSED — do zatwierdzenia przez właściciela; brak zgody na implementację lub wdrożenie.  
**Repozytorium:** autoklinika/AI-server  
**Dokument stanu:** STATUS.md w tym samym katalogu. Roadmapa określa zakres i bramki; STATUS.md jest punktem wznowienia pracy.  
**Docelowe miejsce w GitHub:** docs/architecture/AI_PLATFORM_LLAMA_CPP_MIGRATION_V1_PL.md (po zatwierdzeniu osobny PR dokumentacyjny).

## 1. Cel i granice projektu

Zastąpić Ollama przez natywny llama.cpp jako docelowy runtime LLM, Vision i embeddingów, zachowując istniejący AI Gateway / Resource Manager (RM), klientów, priorytety, bezpieczeństwo, Qdrant, dane, backup/DR oraz ComfyUI. Dodać Open WebUI jako klienta API. Wycofać Ollama dopiero po odwracalnym cutover i pozytywnym odbiorze.

Nie jest to przebudowa AI Platform, wymiana modelu produkcyjnego ani projekt nowego RM. Migracja runtime nie oznacza automatycznej zmiany modelu domenowego WVC/Hermes/ERS, jego adapterów, promptów, indeksów ani jakości. Qwen4 jest kandydatem testowym; promocja modelu to odrębna decyzja.

### Zasady architektoniczne (obowiązujące przez wszystkie etapy)

1. Jeden RM, jedna globalna polityka admission/priorytetów. Zachować obecne max_concurrency=1, dopóki właściciel nie zatwierdzi zmiany.
2. Przed każdą zmianą sprawdzić, czy funkcję realizuje już llama.cpp, RM lub inny istniejący komponent. Użyć natywnego mechanizmu; nie implementować go ponownie.
3. llama.cpp wykonuje inferencję i obsługuje natywne zarządzanie procesami/modelami. RM rozstrzyga admission, profil, kolejność i rezydencję. UI nie otrzymuje dostępu do GPU, backendu ani API administracji modelami.
4. Bez dodatkowego schedulera, globalnej kolejki, watchdogów zastępujących RM, koordynatora agentów, rozproszonego frameworka i nowej bazy modeli. Niewielki adapter istniejącego kontraktu jest dopuszczalny tylko dla rzeczywistej luki.
5. Jedna logiczna rodzina runtime llama.cpp nie oznacza z góry jednego procesu. Sprawdzić natywny router i obsługę osobnych buildów ROCm/Vulkan/CUDA; jeżeli potrzebne będą osobne lokalne instancje, ich liczba i sterowanie podlegają temu samemu RM. Nie zakładać, że jeden build potrafi uruchomić dowolny inny build potomny.
6. Brak bezpośredniego dostępu klientów do inferencji. API backendów wyłącznie lokalnie/prywatnie, autoryzacja, brak publicznego portu GPU. Nie przekazywać dowolnych nagłówków RM ani administracyjnych ścieżek z UI.
7. Brak zmian produkcji, sieci, systemd, GPU, danych, sekretów, merge do main lub aktywacji release bez odrębnej zgody. Zachować dotychczasowe polityki UPS, admission, recovery i ochronę danych.
8. Małe pakiety, mierzalne testy, dowody, niezależna weryfikacja, cleanup; nie oznaczać implementacji DEV jako walidacji produkcyjnej.

## 2. Zweryfikowany punkt odniesienia (2026-12-05, odczyt bez zmian)

- Host: harrypotter-AI-Series, Ryzen AI 9 HX 470 / Radeon 890M (96 GiB wydzielonej pamięci GPU), RTX 5060 Ti 16 GB; pozostała pamięć hosta jest ograniczona (około 30 GiB widoczne w systemie), dlatego monitorować także RAM i swap.
- Produkcyjny symlink: /opt/ai-platform/current → /opt/ai-platform/releases/stage-o-28e3ea214660. Istnieją dodatkowe drop-iny RM, UPS, RTX embedding i Vision; rzeczywisty effective runtime należy ustalić w LM0.
- GitHub main zweryfikowany: 23dd598b0c7225e84607ff8cf14f5da2f90591d7. Lokalne origin/main zgodne w chwili odczytu. Przed każdym pakietem potwierdzić aktualną bazę.
- Główny checkout /home/harrypotter/AI-server jest na feature/granite-router-preview-20261026, HEAD cd90254, z istniejącymi zmianami Stage K/Qdrant. NIE używać go do edycji tej migracji, nie resetować i nie sprzątać cudzych zmian.
- Gateway/RM localhost: 127.0.0.1:11435. W chwili odczytu IDLE, brak aktywnych/oczekujących zadań, max_concurrency=1, max_queue_size=128. Zarejestrowane silniki: ollama, comfyui, vision. Nie traktować tego chwilowego stanu jako aktualnego w przyszłości.
- Ollama 0.40.7; główny backend 11434, dodatkowy ollama-rtx-small 11436. Gateway udostępnia /v1/models, /v1/chat/completions, /v1/embeddings oraz dotychczasowe kontrakty Ollama i klientów. RM obsługuje lease, heartbeat, admission i streaming.
- W main istnieje EngineLifecycle (prepare, verify_active, release), engine_state, registry i testy RM. GPUResidency zależy od semantyki /api/ps i keep_alive=0. Rozszerzyć istniejące kontrakty, nie zastępować RM od nowa.
- llama.cpp b12974 (72a780e6a, 1.1.0-dev) w laboratorium, osobne buildy Vulkan i ROCm. Help potwierdza models-preset, models-max, models-memory-margin, no-models-autoload; semantyka API load/unload, statusów i izolacji backendów wymaga realnej walidacji w LM1.
- Qwen4 Q4_K_M: Radeon ROCm PP512 448,88 tok/s, TG128 19,71 tok/s; Vulkan 419,25 / 19,63 tok/s. Q8_0 wyraźnie większy, RAG +2,94 pp w jednej ocenie, gorszy wynik doboru parametrów ECU (63/100 vs 78/100), podobne OCR. Q4_K_M jest kandydatem, nie zatwierdzonym zamiennikiem wszystkich modeli.
- Hybrid RTX:Radeon 60:40, kontekst 64k: inferencja wykonana, lecz końcowy server_exit=-6; handoff/cleanup niezaliczony. Nie wolno uznać profilu za produkcyjnie gotowy ani GPU_REUSE_SAFE na podstawie samego wyniku generacji.

### Materiał referencyjny

- Repo: README.md, docs/architecture/AI_PLATFORM_MIGRATION_PLAN_V1_PL.md, docs/DEVELOPMENT_HYGIENE_POLICY_PL.md, aktualne kontrakty i raporty.
- Źródła: src/ai_bridge/gateway/{app.py,engine_lifecycle.py,engine_state.py,residency.py,resource_leases.py,scheduler.py,admission.py}; src/ai_bridge/providers/registry.py; src/ai_bridge/platform/provider.py; src/ai_bridge/ollama/client.py; odpowiednie tests/ i deploy/.
- Laboratorium Qwen4: /srv/ai-data/staging/qwen4-lab-20261204/
  - radeon-quant-lab/20261205T154650/complete.json
  - quant-quality-lab/20261205T162922/comparison.json
  - quant-quality-lab/20261205T162922/semantic-review-summary.json
  - context64k-lab/20261205T144016-60-40-retry/complete.json
  - runtime/llama-b12974/ i runtime/rocm/llama-b12974/
- Uzgodniony prosty workflow nadzoru z 14.10.2026: konkretne zadanie → Codex DEV → niezależny review ChatGPT → korekta Codex → odbiór. Bez dev_workflow_v1 i nowych frameworków.

## 3. Docelowy podział odpowiedzialności

Open WebUI / Hermes / WVC / ERS / inni zatwierdzeni klienci
 → istniejący AI Gateway (API, admission, kolejka i priorytety)
 → istniejący RM (decyzja o profilu, rezydencja, handoff, weryfikacja)
 → natywne llama.cpp Router Mode / dopuszczone instancje wykonawcze
 → Radeon / RTX / CPU.

ComfyUI i Vision pozostają istniejącymi silnikami RM. Qdrant/RAG pozostaje istniejącą usługą; wywołania generacji i embeddingów przechodzą przez istniejącą kontrolę RM. Open WebUI nie tworzy drugiego indeksu wiedzy ani niezależnego toru embeddingów. Jedna nazwa logiczna modelu może być związana z zatwierdzonym profilem; brak niejawnego fallbacku i dowolnego doboru GPU przez klienta.

## 4. Etapy wykonawcze

### LM0 — Baseline i zamrożenie kontraktów

**Cel:** rozstrzygnąć rzeczywisty stan repo/produkcji i kryteria odbioru przed zmianą kodu.
- Read-only: zweryfikować aktualny main przez GitHub, effective runtime (release, kod z importów, drop-iny bez odczytu sekretów), repo drift, dostępne adaptery RM, kontrakty API, sieć, modele/adaptery i odbiorców; porównać main z wdrożeniem.
- Zinwentaryzować wszystkie modele faktycznie używane (Ollama i RTX-small), templates, GGUF, mmproj, adaptery, kontekst, GPU, embedding dimension/normalization, API klientów i scenariusze awarii.
- Zweryfikować aktualny backup/restore Stage K, UPS, recovery point; zachować niezbędne snapshoty konfiguracji, danych i manifestów zgodnie z polityką DR. Jeśli brak świeżego PASS, BLOCKED dla cutover i operacji wymagających recovery.
- Ustalić stabilne profile referencyjne oraz powtarzalne baseline funkcji, czasów odpowiedzi, token/s, RAM/VRAM, cold/warm load, embedding/retrieval i kluczowych testów. Zatwierdzić tolerancje przed pomiarami kandydata.
- Wskazać rzeczywistą bazę branchy i dokładną minimalną macierz kompatybilności. Nie przenosić zmian z brudnego checkoutu.
**Dowód / gate:** raport LM0, SHA main i effective source, manifest kontraktów/modeli, macierz baseline, potwierdzony recovery point lub jawny blocker, plan pakietów LM1–LM2. Status PASS_DEV dopiero po niezależnej weryfikacji; właściciel akceptuje otwarte decyzje architektoniczne.
**Rollback:** brak zmian produkcji; usuwać wyłącznie artefakty własnego read-only audytu oznaczone DELETE.

### LM1 — Natywny Router Mode

**Cel:** sprawdzić natywne możliwości dokładnie na przypiętej wersji llama.cpp, przed pisaniem adaptera.
- Zweryfikować build/digest i dokumentację w źródłach tej wersji, format INI, discovery, status, load/unload i błędy API, limits, autoload off, kolejność, teardown. Sprawdzić możliwość osobnych profili i buildów.
- Najpierw CPU/mock: potwierdzić odrzucenie żądania do niezaładowanego modelu bez automatycznego startu; dozwolone ścieżki OpenAI i zarządzania modelem; streaming, anulowanie, restart, nieudany load/unload.
- Realny test wyłącznie po preflight, przy zgodzie na konkretny test GPU i pod kontrolą istniejącej rezerwacji RM (bez drugiego schedulera). Lokalny izolowany port, przypięty model, uwierzytelnienie.
**Gate:** rzeczywiste logi API/state przed i po load/unload, brak uruchomienia bez admission, deterministyczne błędy, cleanup procesów; udokumentowane możliwości/ograniczenia routera. Brak dowodu = NOT_VERIFIED, nie PASS.
**Rollback:** zatrzymać wyłącznie własną instancję laboratoryjną, zwolnić jej lease po potwierdzeniu cleanup.

### LM2 — Profile modeli i akceleratorów

**Cel:** konfiguracja natywna bez własnego procesu model-manager.
- Qwen4 Text Q4_K_M, Radeon ROCm, 64k; Qwen4 Vision, Radeon Vulkan, mmproj i kontekst 16k jako punkt startowy. Porównać ustawienia i testy z poprzednimi zapisami.
- BGE-M3 na RTX: sprawdzić wariant GGUF, runtime obsługujący wybraną kartę (CUDA albo potwierdzony Vulkan), wymiar, pooling/normalizację, zgodność wektorów i rankingów. Nie tworzyć automatycznego reindeksowania; w razie różnic zachować dotychczasową ścieżkę do osobnej decyzji.
- Odtworzyć profile rzeczywiście używanych modeli Ollama, Qwen3.8/adapterów WVC, OCR/Vision i Hermesa; potwierdzić template, stop tokens, LoRA i tool calling. Nie kopiować bez potrzeby dużych wag; manifest sum SHA, źródło/licencja, format.
- Hybrid 60:40 traktować jako opcjonalny profil eksperymentalny. Wymaga powtórnego odbioru cleanup/handoff oraz osobnej zgody; nie blokuje podstawowej migracji na Radeon-only.
**Gate:** każdy wymagany profil ma PASS za load, identyfikację urządzeń, inference, parametry i clean unload; brak cichego CPU/GPU fallback. Porównanie z LM0 na identycznych danych. Niekompatybilny krytyczny model = BLOCKED dla LM8/LM9, nie automatyczna substytucja.
**Rollback:** usunięcie wyłącznie konfiguracji/testowych kopii z klasyfikacją DELETE.

### LM3 — Minimalny adapter istniejącego RM

**Cel:** RM jest jedyną ścieżką admission, a llama.cpp wykonawcą.
- W czystym DEV na zweryfikowanym main rozbudować istniejące registry/lifecycle o llama.cpp; minimalna zmiana routing/provider i konfiguracji profili. Użyć istniejącego scheduler, leases, priority classes, RM state, observability.
- Natywne load/unload w prepare/release, weryfikacja aktywnego profilu, fail closed. Wyłączyć niezależny autoload; nie tworzyć niezależnego cyklu zarządzania modelami.
- Rozwiązać zgodność obu protokołów (OpenAI i faktycznie używane legacy Ollama API) na podstawie macierzy LM0. Preferować migrację klientów do istniejącego API; minimalny kompatybilny adapter tylko dla potwierdzonych zależności. Nie emulować całej Ollamy.
- Utrzymać rozróżnienie zwolnienia logicznego ticket/lease od rzeczywistego zwolnienia GPU. Zachować UPS/admission block, timeout, brak deadlocków przy lease, kolejkę i strumieniowanie.
**Gate:** unit/integration z mockami: brak bypassu, prawidłowe priorytety, serializacja max_concurrency=1, 429/503, cancel/disconnect, timeout, crash, lost heartbeat, błędna odpowiedź API, lease cleanup i status; dotychczasowe testy RM PASS. Brak produkcyjnego przełączenia.
**Rollback:** odrzucić branch/release candidate; stare kontrakty i kod niezmienione.

### LM4 — Rezydencja i handoff GPU

**Cel:** bezpieczne, mierzalne przełączanie istniejących silników.
- Najpierw CPU/mock: wymusić failure path unload, niezgodny stan, awaria potomka, reset transportu i brak dowodu GPU. RM pozostaje BLOCKED na niepotwierdzonym zwolnieniu, bez uruchomienia kolejnego silnika.
- Po osobnym zatwierdzeniu fizycznego testu: llama.cpp ↔ ComfyUI, llama.cpp ↔ Vision, przełączanie profili Radeon/RTX, recovery i rzeczywista rezydencja. Testować również anulowanie aktywnego SSE, zatrzymanie procesu po błędzie, powrót z RM BLOCKED wyłącznie zgodnie z polityką recovery.
- Weryfikować status native routera, faktyczny proces i odpowiednie dowody zasobów DRM/KFD/NVIDIA z istniejących obserwatorów; sama lista modeli, brak aktywnego lease lub niskie chwilowe użycie GPU nie wystarcza. Nie używać niezweryfikowanego handoffu. Brak dowodu = GPU_REUSE_SAFE=NOT_VERIFIED.
**Gate:** wszystkie przejścia i kontrolowane awarie z dowodami, brak równoczesnej sprzecznej własności, brak osieroconych procesów i lease, potwierdzony fail-closed. GPU_REUSE_SAFE=VERIFIED tylko w przetestowanym zakresie.
**Rollback:** zatrzymanie własnych testowych procesów, odzyskanie przez istniejącą procedurę RM; jeżeli stan niepewny, BLOCKED i eskalacja bez wymuszania zwolnienia.

### LM5 — Migracja klientów i wiedzy

**Cel:** zachować funkcjonalność całej platformy, nie zmieniając jej domen.
- Hermes (chat, tools, structured output, streaming i wywołania media), WVC (model/adapter, JSON i nadzór), ERS (RAG, cytowania, diagnostyka/odmowa), AI Bridge, dotychczasowe Vision/OCR, BGE-M3 i Qdrant oraz pozostali odbiorcy wykryci w LM0.
- Testy kontraktów: model discovery, aliasy, chat template, długość kontekstu, obraz/wejścia, stop/finish_reason, schema JSON, tool calls, SSE i cancel, błędy, autoryzacja, identyfikatory jobów; brak zmian danych/indeksów bez osobnej migracji.
- Zachować tożsamość modelu domenowego, nie zamieniać go automatycznie na Qwen4. Użyć zamrożonych benchmarków WVC/ERS/RAG/dokumentacji i Vision.
**Gate:** wszystkie wymagane scenariusze E2E przechodzą przez RM, poprawność domenowa niepogorszona względem zamrożonej macierzy, embeddingi zgodne lub jawnie zatwierdzony osobny plan. Brak krytycznych regresji.
**Rollback:** powrót konfiguracji klienta do dotychczasowego Gateway/aliasu, zachowane modele i dane.

### LM6 — Open WebUI

**Cel:** gotowy klient rozmów, a nie nowy backend.
- Przypiąć sprawdzoną wersję/obraz w izolowanym Dockerze bez GPU, bez docker.sock, bez bezpośredniego dostępu do llama.cpp/Ollama/RM admin. Persistencja historii i ustawień, kontrolowane konta, zabezpieczenie danych.
- Jedno połączenie z OpenAI-compatible Gateway, tylko zatwierdzone modele; prywatny dostęp LAN/Tailscale dopiero po akceptacji ekspozycji. Gateway pozostaje lokalny; zaprojektować minimalny dozwolony transport z kontenera bez otwierania backendu dla sieci.
- Wyłączyć niezależne embeddingi, lokalne pobieranie/uruchamianie modeli i zbędne automatyczne generowanie tytułów/tagów/sugestii; jeśli funkcja potrzebna, musi korzystać z RM. Połączyć istniejący RAG przez jego zatwierdzony interfejs; brak drugiego Qdrant/retrieval pipeline.
- Załączniki/Vision, streaming i stop, historia, telefon/komputer. Nie deklarować gotowości pamięci, dokumentów ani narzędzi, zanim ich tor został przetestowany.
**Gate:** każdy request inferencji widoczny jako dopuszczony job w RM, negatywne testy bypassu, prawidłowe kolejki i odrzucenia przy blokadzie, izolacja użytkowników, streaming i anulowanie, zatwierdzone zachowanie RAG.
**Rollback:** usunąć/zatrzymać tylko kontener testowy, zachować jego jawnie potrzebny wolumen; bez zmian istniejących klientów.

### LM7 — Pełna walidacja DEV i release candidate

**Cel:** zamknąć całą macierz regresji przed produkcją.
- Powtórzyć critical E2E LM3–LM6, wydajność cold/warm, 64k, pamięć, stress, błędy i recovery; test priorytetów WVC/Hermes/ComfyUI/Open WebUI, kolejki, UPS/admission block, rozłączenie i restart DEV. Wykonać kontrolowany test rollbacku w DEV.
- Zatwierdzone progi z LM0 (propozycje niżej), audyt braku bypassu, zależności, kodu i zbędnych warstw; reproducible manifest obrazów/binariów/modeli/config, wersje i SHA.
- Przygotować runbook cutover/rollback, różnice w konfiguracji, plan testów produkcyjnych, retencję i zakres operacji. Raport z rzeczywistych dowodów, nie tylko PASS z kodu.
**Gate:** 100% krytycznych scenariuszy PASS, brak otwartych P0/P1, brak osieroconych zasobów, CI PASS, poprawny DEV rollback, gotowy kandydat. Brak zgody właściciela = APPROVAL_REQUIRED dla LM8.
**Rollback:** nie wdrażać; zachować istniejącą produkcję.

### LM8 — Kontrolowany cutover produkcyjny

**Cel:** odwracalne przełączenie istniejącego Gateway na nowy runtime bez utraty danych.
- Właściciel osobno zatwierdza merge i aktywację release. Świeży verified backup/restore i rollback point, zatwierdzone okno, RM idle/drain wg istniejącej polityki. Nie wyłączać zabezpieczeń, nie modyfikować niepowiązanych usług.
- Zbudować podpisany/zweryfikowany wg aktualnego release workflow release, użyć istniejącego atomowego mechanizmu aktywacji; przełączyć backend w kontrolowanej kolejności, stare Ollama pozostaje dostępne do rollbacku, ale nie może niezależnie zajmować zasobów. Zachować adresy klientów i ich dane.
- Realne smoke i E2E: zdrowie usług, RM, WVC, Hermes, RAG/BGE/Qdrant, Vision, ComfyUI, Open WebUI, backup/DR i telemetryka; odnotować wyniki i stan runtime przed/po.
**Gate:** zatwierdzony cutover, wszystkie krytyczne realne testy PASS, poprawna rezydencja i RM, brak błędów; decyzja o obserwacji i długości okresu rollbacku od właściciela.
**Rollback:** przy każdym krytycznym FAIL, awarii albo braku dowodu bezpiecznego stanu zatrzymać admission wg polityki, wrócić do poprzedniego verified release i konfiguracji Ollama, odtworzyć ruch dopiero po weryfikacji RM i klientów. Nie kasować backupów.

### LM9 — Wycofanie Ollama i finalizacja

**Cel:** po zaakceptowanym okresie odbioru usunąć duplikaty oraz dług techniczny.
- Zweryfikować brak rzeczywistych wywołań starego runtime i aliasów, także RTX-small, healthchecks, backup/restore, skrypty oraz integracje. Najpierw uzyskać zgodę na usunięcie konkretnych elementów i zatwierdzić retencję.
- Wycofać usługi Ollama i tylko niepotrzebny kod zależności; zachować kompatybilny publiczny kontrakt, jeśli nadal jest używany. Nie usuwać potrzebnych wag, adapterów, źródeł ani rollback pointów; odróżnić cache od trwałych danych.
- Uaktualnić docs/architecture, runbook, rejestr silników, raporty i GitHub desired state. Cleanup własnych artefaktów wg Development Hygiene Policy.
**Gate:** właściciel akceptuje odbiór, finalne E2E i DR PASS, brak aktywnej zależności Ollama, main zgodny z zatwierdzonym stanem, uporządkowany runtime i zachowane dowody. DONE.
**Rollback:** dopóki trwa retencja, odtworzenie poprzedniego zweryfikowanego release; po jej zakończeniu usunięcie rollbacku tylko według zaakceptowanej polityki recovery.

## 5. Macierz bramek i pomiarów

Proponowane kryteria do zamrożenia w LM0, nie automatyczna zmiana produkcyjnych SLO:
- Funkcjonalne: wszystkie krytyczne przypadki z macierzy LM0 PASS, 0 bypassów RM, 0 wycieków sekretów, 0 osieroconych lease/procesów. Wymagany audyt negative paths i rollback.
- GPU: przed/po load/unload identyfikacja urządzeń i faktycznego właściciela; bezpieczeństwo handoffu zgodnie z LM4. Progi VRAM/RAM, temperatury i timeout wg istniejącej polityki i zatwierdzonego baseline; nie kopiować ślepo laboratoryjnych limitów do produkcji.
- Wydajność: ta sama wersja wag, prompt, context, KV/cache, template, profil, backend i liczba prób. Raport PP512, TG128 (min. 3 próby), rzeczywiste latency TTFT/p50/p95, cold/warm load i 64k tam gdzie wymagane. Proponowany próg ostrzegawczy regresji mediany 10% vs porównywalny baseline; większy spadek wymaga analizy i decyzji, nie automatycznego przepuszczenia.
- Jakość: brak krytycznej regresji kluczowych odpowiedzi i protokołów; analiza odpowiedzi parami, błędów JSON, cytowań, abstencji i niepewności. Nie przypisywać samemu modelowi porażki retrievalu. Bez automatycznej zmiany modelu produkcyjnego na podstawie benchmarku.
- Embedding: ten sam model/wersja, wymiar, pooling, normalizacja i ranking na zamrożonej próbce; zgodność z bieżącym indeksem zweryfikować przed zmianą. Zmiana przestrzeni wektorów = osobna decyzja/reindeksacja poza podstawowym cutover.
- Security/DR: backend tylko lokalny, UI bez GPU i admin endpointów, zachowany mechanizm UPS oraz backup/restore, status bez treści promptów i sekretów.

## 6. Workflow wykonawczy i Codex

**Właściciel:** zatwierdza roadmapę, decyzje architektoniczne, fizyczne testy GPU, merge i produkcję.  
**ChatGPT (nadzorca):** odczytuje ROADMAP/STATUS, sprawdza realny stan i scope, wydziela mały pakiet, przygotowuje kryteria, niezależnie sprawdza diff/testy/logi, zleca wyłącznie potwierdzone korekty, aktualizuje STATUS.  
**Codex:** implementuje tylko jeden zaakceptowany pakiet w odizolowanym DEV worktree/branch na zweryfikowanej bazie; testy własne; zapis dowodów. Nie decyduje o produkcji ani o zmianach zakresu.

Jeden pakiet = zadanie + kryteria odbioru + niezależny review + maks. 2 rundy korekt przed eskalacją. Nie tworzymy automatycznego workflow, orkiestratora ani kolejnych agentów. Preferowana nazwa pakietu LM3-P01 itp.; osobna gałąź i PR adekwatne do zakresu. Nie otwierać nowego etapu, zanim poprzedni nie ma zweryfikowanego gate.

### Granice dla Codexa

Bez sudo, dostępu do sekretów, zmian /opt, /var/lib, produkcyjnych unitów, sieci/Tailscale/firewalla, restartów produkcji, zapisu main, commit/push/PR/merge bez decyzji nadzorcy, zmian niezwiązanych z pakietem, niezatwierdzonych fizycznych testów GPU. Nie usuwać cudzych zmian i recovery artifacts. Nie korzystać z brudnego checkoutu. Pracować na istniejących kontraktach i natywnych mechanizmach. Jeśli warunki są nierozstrzygnięte, STOP/BLOCKED zamiast obejścia.

### Szablon zlecenia Codex (wypełnia nadzorca)

    Projekt: AI Platform — llama.cpp Migration V1.
    Pakiet: [LMx-Pyy / nazwa], baza [zweryfikowany SHA], DEV worktree [ścieżka].
    Przeczytaj ROADMAP.md, STATUS.md i wskazane aktualne kontrakty repo.
    Cel: [jedno konkretne zachowanie do implementacji].
    Dozwolony zakres: [moduły/pliki]; poza zakresem: [jawne wyłączenia].
    Przed implementacją wskaż istniejące natywne mechanizmy; nie duplikuj RM.
    Kryteria PASS: [konkretne testy, dowody, cleanup].
    Wykonaj implementację i testy tylko w DEV; zapisz diff, polecenia,
    wyniki i artefakty. Bez merge, wdrożenia i niezatwierdzonych testów sprzętu.
    Wynik: READY_FOR_VALIDATION albo BLOCKED, z uzasadnieniem.
    Nie rozpoczynaj następnego pakietu.

### Definition of Done pakietu

- Zakres zgodny z zadaniem; rzeczywisty diff, testy i negatywne scenariusze.
- Niezależny przegląd architektury, bezpieczeństwa, funkcji i cleanupu; rzeczywiste wyniki (nie deklaracje agenta).
- Zapis: baza SHA, branch/worktree, commit/PR jeśli zatwierdzone, komendy i kody wyjścia, artefakty, odnotowane ograniczenia, rollback, decyzja gate.
- Klasyfikacja artefaktów KEEP / PROMOTE / ARCHIVE / DELETE; sprzątanie tylko własnych zbędnych elementów, zgodnie z Development Hygiene Policy.
- STATUS.md aktualny. READY_FOR_VALIDATION nie jest PASS. PASS_DEV nie jest PASS_PROD. Merge i aktywacja release są oddzielnymi decyzjami.

## 7. Kontynuacja rozmów

W nowej rozmowie należy najpierw przeczytać ROADMAP.md oraz STATUS.md z katalogu projektu. Zweryfikować status pracy i aktualny stan GitHub/DEV/produkcji, nie polegać na pamięci rozmów ani automatycznie powtarzać testów. Dopiero potem wskazać pierwszy niezamknięty pakiet, jego zakres, realne blokery i warunki uruchomienia Codexa.

Wersjonowanie: ROADMAP zmieniamy tylko przy zatwierdzonej zmianie zakresu lub bramek; STATUS aktualizujemy przy każdej decyzji/odbiorze. Na etapie projektu nie aktualizować main; publikacja dokumentów w osobnym PR po akceptacji właściciela. Nie utrzymywać równoległych konkurencyjnych roadmap.

## 8. Otwarte decyzje, które rozstrzygamy w kolejności

- LM0: zgodność main i effective production, świeżość Stage K, pełny spis klientów/kontraktów i progi akceptacji.
- LM1: rzeczywisty kontrakt Router Mode, backendy potomne i liczba koniecznych instancji.
- LM2: pełna zgodność wymaganych modeli, Vision/LoRA i embeddingów; hybrid jako opcja, nie warunek.
- LM3–LM4: minimalny adapter, dowody GPU ownership i zasady lifecycle; nie wymyślać polityki na podstawie samego API.
- LM6: wersja Open WebUI, bezpieczna ścieżka dostępu i integracja istniejącego RAG.
- LM8–LM9: zgody na merge, cutover, okres obserwacji i wycofanie Ollama.

**Pierwszy pakiet po zatwierdzeniu:** LM0-P01 — read-only baseline: zweryfikować main, effective release i istniejące kontrakty, zinwentaryzować aktywne zależności Ollama oraz przygotować macierz walidacji i plan recovery. Bez zmian runtime, bez GPU testów, bez commitów i bez uruchamiania LM1.
