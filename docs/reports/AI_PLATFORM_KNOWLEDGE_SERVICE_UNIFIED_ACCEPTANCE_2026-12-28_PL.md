# AI Platform — KnowledgeService: jeden tool, dokumentacja serwisowa i odbiór obu GPU

**Data:** 2026-12-28 (Europe/Warsaw)
**Status produkcji:** PASS po rzeczywistym odbiorze Open WebUI na Radeonie i RTX.
**Status repozytorium:** selektywna synchronizacja wdrożonej poprawki z bazą DIRECT-V2, do przeglądu w PR. Nie jest to pełny snapshot wszystkich równoległych zmian produkcji.

## Decyzja architektoniczna

Zachowano istniejący KnowledgeService (`knowledge-service-pilot`) i identyfikator operacji `knowledge_search_knowledge_search_post`. Wygaszono dodatkowy `service-manual-pilot` oraz jego odwołanie w prywatnym profilu Radeon. Nie powstał nowy proces, nowa baza, indeks ani drugi RM. Inne połączenia i profile pozostały bez zmian. Dokumenty nie były usuwane, reindeksowane ani przenoszone podczas scalenia.

Wspólne narzędzie jest przypisane do profili ECU Expert — Radeon i RTX. W tym samym Gateway istnieje ścieżka `POST /api/v1/knowledge/search/openwebui`, która autoryzuje wywołanie, a następnie deleguje do tego samego istniejącego retrieval. Dotychczasowy endpoint `/api/v1/knowledge/search` pozostaje bez zmian dla zaufanych lokalnych klientów; nie jest to nowa granica dostępu dla całego hosta. Bezpieczeństwo tej ścieżki nadal zależy od istniejącej polityki lokalnej Gateway.

## Zakres i autoryzacja

Połączenie Open WebUI używa natywnego `auth_type=session`; uprawnienia połączenia (odczyt dla grupy Warsztat) pozostały identyczne. Gateway sprawdza sesję na istniejącym lokalnym Open WebUI, a dla roli user także członkostwo w skonfigurowanej grupie. Nie ufa deklarowanej roli ani identyfikatorowi aktora z modelu. Żądania spoza zakresu są odrzucane przed retrieval.

| Zakres | Administrator | Warsztat |
|---|---|---|
| automotive-electronics / vendor-datasheet, vendor-application-note, vendor-reference-design | 200 | 200 |
| ecu-repair / documentation | 200 | 403 |
| ecu-repair-legacy | 403 | 403 |
| Brak lub nieprawidłowa sesja | 401 | 401 |

Jedna przestrzeń nazw, pasujące typy źródeł, domena ecu-repair, tryb hybrid, limit 1–8, brak dowolnych filtrów. Brak konfiguracji grupy lub niedostępność weryfikatora oznacza fail-closed. Zmienne prywatne, rzeczywiste ID grupy, tokeny i konta nie są częścią repozytorium. Ustawienie `AI_BRIDGE_KNOWLEDGE_OPENWEBUI_WORKSHOP_GROUP_ID` domyślnie jest puste; operator musi skonfigurować rzeczywistą grupę w istniejącym Gateway. Przykładowy [OpenAPI](../../integrations/open-webui/knowledge-service.openapi.example.json) nie jest automatycznym importem pełnej konfiguracji produkcji.

## Weryfikacja rzeczywista

- 17 testów polityki/uwierzytelniania oraz 6 kontroli tras (w tym stary endpoint i brak retrieval przy odmowie) zaliczonych na kandydacie przed wdrożeniem.
- Po kontrolowanym restarcie wyłącznie Gateway: pięć rzeczywistych żądań z sesjami administratora/Warsztatu (401 bez sesji, 200 admin dokumentacja, 200 Warsztat vendor, 403 Warsztat dokumentacja, 403 admin legacy).
- Pierwszy test surowego SSE zakończył się na deklaracji function call, bez wykonania narzędzia; konfigurację Open WebUI automatycznie przywrócono. Poprawiono procedurę na zwykłą zapisaną rozmowę Open WebUI, ze sprawdzeniem odpowiadającego function_call_output oraz logu Gateway.
- Odbiór Radeon i RTX: osobne rzeczywiste rozmowy, identyczne argumenty, status HTTP 200 na nowym endpoint, 5 identycznych trafień w tej samej kolejności, z identycznymi punktacjami; źródło dokumentacyjne SIL 03-WT-18 Rev. B wraz z materiałem warsztatowym. Nie publikujemy treści prywatnych dokumentów ani historii rozmów.
- Porównanie konfiguracji przed/po: usunięto dokładnie dodatkowe połączenie i jego odwołanie; zachowano ACL, grupy, członkostwa, pozostałe profile, pozostałe połączenia oraz pozostałą konfigurację. Po testach RM IDLE (0 aktywnych, 0 oczekujących).

Synchronizacja na aktualnej bazie Git: 40/40 testów ukierunkowanych (nowa polityka, trasy i dotychczasowe testy Knowledge API, service oraz candidate window). Pełny CI pozostaje niezależną bramką PR.

## Wyniki pomiarów

To pojedynczy test funkcjonalny na każdym GPU (Qwen4-35B-A3B Q4_K_M Radeon 890M vs IQ2_XS RTX 5060 Ti), a nie kontrolowany benchmark porównawczy.

| Metryka | Radeon | RTX |
|---|---:|---:|
| Backend retrieval | knowledge-primary | knowledge-primary |
| Trafienia | 5 | 5 |
| Czas samego retrieval (ms) | 251,5 | 276,0 |
| Czas żądania Gateway (ms) | 2242,0 | 4282,3 |
| Prefill ostatniej fazy (tok/s) | 339,68 | 1147,15 |
| Generowanie ostatniej fazy (tok/s) | 17,18 | 81,62 |
| Czas całej rozmowy (s) | 59,62 | 59,15 |
| Cache promptu, ostatnia faza (tokeny cache_n) | 15948 | 0 |
| Status | PASS | PASS |

RTX w ostatniej fazie miał ok. 3,38× wyższy prefill i 4,75× wyższą generację. Różny cache i liczba tokenów, stan rezydencji oraz narzuty faz całej rozmowy nie pozwalają wyciągać z pojedynczego pomiaru wniosków o ogólnej przewadze czasowej ani o pełnej jakości modelu. W tym przypadku oba modele poprawnie wykorzystały te same źródła i rozróżniły obwód identyfikacyjny od usterki.

## Wdrożenie i rollback

Przed jakąkolwiek zmianą wymagany RM IDLE oraz lokalne uwierzytelnienie administratora. Zachować kopię źródeł Gateway i jego konfiguracji scope oraz kopię konfiguracji połączeń Open WebUI i profilu Radeon. Zmiana konfiguracji Open WebUI wyłącznie przez istniejące uwierzytelnione API, bez bezpośrednich zapisów SQLite. W przypadku nieudanej weryfikacji przywrócić dokładne poprzednie wartości po kontroli współbieżnych zmian; restart Gateway tylko dla cofnięcia jego kodu/ustawienia, nie podczas aktywnego RM. Nie przywracać ani nie kasować dokumentów w ramach rollbacku integracji.

Dowody lokalne (zapisane rozmowy i odpowiadające request ID, zrzuty kontrolne ACL, kopie rollback) pozostają na hoście. Publiczny raport zawiera jedynie zanonimizowane wyniki i kontrakt.
