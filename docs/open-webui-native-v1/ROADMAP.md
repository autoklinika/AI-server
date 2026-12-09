# AI Platform — Open WebUI Native V1

**ROADMAP V0.25 | 2026-12-09**  
**Status: P1/P2 PASS; Stage K WebUI BACKUP/RESTORE PASS; P2.KS.0 PASS; P2.KS.1 funkcjonalnie PASS po WWW RTX retest (ograniczenia jakości odpowiedzi udokumentowane); P2.KS.2 autoryzacja do zatwierdzenia, worker grant wstrzymany.** Operator zaakceptował kierunek: Open WebUI jako główny interfejs AI Platform i rzeczywisty asystent warsztatowy, z integracją siedmiu wybranych obszarów: Knowledge Service, ECU Repair Service (ERS), Magazyn, CRT, OCR, Platform API i Vision. Zapis decyzji nie jest zgodą na wdrożenie ani zmianę produkcji.

## 1. Cel i niezmienniki

- Jedna istniejąca produkcyjna instancja Open WebUI; komputery i urządzenia mobilne, preferowane PWA. Nie rozwijamy oddzielnego klienta mobilnego.
- Oddzielne konta administratora i pracowników, bez nadawania pracownikom roli admin. Rozważany firmowy tablet Android; dostęp prywatny (obecny Tailscale albo później odebrany LAN/HTTPS), bez publicznego wystawiania usług.
- Native-first: istniejące funkcje Open WebUI i kontrakty Platform API, bez dodatkowych frameworków agentowych, brokerów, kopii baz, schedulerów i instancji inferencji.
- Zachować odebrany [RM Multi-GPU V1](../rm-multigpu-v1/ROADMAP.md), Gateway, llama.cpp, CUDA/ROCm, kolejki per GPU, rezydencję, globalną wyłączność Vision oraz UPS. Open WebUI jest klientem, nie właścicielem GPU.
- Knowledge Service pozostaje centralnym źródłem wiedzy i właścicielem retrieval, rerankingu i pochodzenia źródeł. ERS pozostaje właścicielem rejestru napraw, stanu przypadków i artefaktów. Open WebUI nie zastępuje tych usług ani nie zapisuje bezpośrednio w ich bazach.
- Hermes bez zmian; ewentualna redukcja dopiero po odrębnej decyzji i odbiorze równoważności. Zewnętrzne modele (np. OpenAI API) są opcjonalnym odrębnym tematem; nie przekazujemy firmowej wiedzy na zewnątrz bez osobnej zgody i zasad ochrony danych.

### 1.1 Native-first — obowiązkowa hierarchia decyzji

Decyzja operatora 2026-12-08: priorytetem są natywne funkcje Open WebUI. Prostota, stabilność i bezpieczeństwo są warunkami akceptacji każdego etapu, a nie opcjonalnymi optymalizacjami.

1. Najpierw sprawdzić oficjalną dokumentację oraz faktycznie zainstalowaną wersję Open WebUI i istniejące funkcje/ustawienia. Nie zakładać dostępności funkcji na podstawie samej dokumentacji najnowszego wydania.
2. Jeśli natywna funkcja realizuje wymaganie w sposób stabilny i bezpieczny, wykorzystać ją poprzez standardowy interfejs administracyjny lub wspierany mechanizm konfiguracji. Nie implementować odpowiednika.
3. Korzystać z istniejących kontraktów API i natywnych integracji OpenAPI/MCP, jeśli rzeczywiście są potrzebne. Nie budować adapterów, proxy, dodatkowych agentów, schedulerów, powielonych baz ani warstw pośrednich tylko dla wygody.
4. Jeśli natywne rozwiązanie nie spełnia wymagań, udokumentować konkretną lukę, ocenić możliwość ograniczenia zakresu i przedstawić najprostszą alternatywę. Własny kod, wtyczka, aktualizacja lub zmiana architektury wymaga odrębnej decyzji operatora. Preferować rozwiązania wspierane i utrzymywane upstream; eksperymentalnych funkcji nie włączać bez odbioru.
5. Ustawienia bezpieczeństwa i autoryzacja po stronie właściwej usługi mają pierwszeństwo przed wygodą. Minimalne uprawnienia, odczyt przed zapisem, kontrolowany zapis po potwierdzeniu, brak niepotrzebnych portów i sekretów, zachowane mechanizmy RM i kopie zapasowe.
6. Na każdym etapie ocenić wpływ na stabilność, liczbę zależności, utrzymanie i aktualizacje Open WebUI. Istniejące rozszerzenia (np. context gauge) zachować i zweryfikować kompatybilność; nie rozbudowywać bez potrzeby.

## 2. Baza odniesienia — audyt 2026-12-08

| Komponent | Potwierdzony stan |
|---|---|
| Open WebUI | 0.13.5, natywne środowisko Python, loopback :3000, health OK |
| Gateway | :11435, istniejące API modeli i Platform API |
| Radeon | Qwen4 35B-A3B Q4_K_M, 65 536 tokenów, ROCm |
| RTX | Qwen4 35B-A3B UD-IQ2_XS, 65 536 tokenów, CUDA; historyczny publiczny ID z końcówką 32k |
| RAG | BGE-M3 na RTX, istniejący RM; RAG przesyłanych PDF skonfigurowany |
| Knowledge | Qdrant: knowledge_dense_bge_m3_1024_v1, 1024D cosine, 12 719 punktów w chwili audytu |
| ERS | PostgreSQL, repozytoria domenowe, przypadki, zdarzenia, artefakty; potwierdzony schemat API odczytu i mutacji |
| Open WebUI funkcje | Pamięć, foldery, notatki, automatyzacje włączone; Web Search, interpreter, subagenci, Channels i tool permissions wyłączone w chwili audytu; brak połączeń narzędziowych/maszyn |
| Native Function Calling | Otwarty odbiór. Poprzedni test nie został wykonany (blokada wywołania narzędzia), brak wyniku PASS dla obu modeli |

Nazwy modeli nie są źródłem prawdy o kontekście. Sprawdzić istniejący context gauge na obu profilach; ewentualna poprawa etykiet z zachowaniem kompatybilności publicznych ID.

## 3. Docelowy asystent warsztatowy ECU Expert

```text
Pracownik / administrator (Open WebUI / PWA)
                  |
             ECU Expert
       /          |           \
AI Gateway   Knowledge Service   ECU Repair Service
    RM       retrieval + rerank   przypadki + zdarzenia
  /    \      BGE-M3 / Qdrant     PostgreSQL + artefakty
ROCm  CUDA
```

Scenariusz: przyjęcie sterownika, wyszukanie podobnych usterek i dokumentacji, zaproponowanie diagnostyki z cytowanymi źródłami, zapis potwierdzonych pomiarów, DTC, objawów i kroków w konkretnym przypadku, przygotowanie podsumowania i osobno zatwierdzonej wiedzy do dalszego wykorzystania. AI nie stwierdza wykonania pomiaru, zapisu ani naprawy bez dowodu z odpowiedniej usługi; nie prowadzi samodzielnie operacji fizycznych.

### 3.1 Knowledge Service — integracja priorytetowa

Schemat istniejącego Platform API potwierdzony: `http://127.0.0.1:11435/api/v1/openapi.json`.

- `POST /api/v1/knowledge/search`: tryby exact/keyword/semantic/hybrid/auto, namespaces, source_types, filters, limit i rerank. Preferowany punkt wejścia do pobierania fragmentów dla aktualnie wybranego modelu Open WebUI.
- `POST /api/v1/knowledge/ask`: istniejący serwis odpowiedzi ugruntowanych, z cytowaniami, sygnałem niewystarczającej wiedzy i własną inferencją przez RM. Ocenić odrębnie, nie wykonywać niepotrzebnie dwóch generacji.
- `GET /api/v1/knowledge/documents/{document_id}`, `/provenance`, `/original`, `/content`: źródło, pochodzenie i treść. Historia zapytań istnieje, lecz nie należy automatycznie udostępniać jej wszystkim pracownikom.

Preferowany wariant: natywne połączenie OpenAPI Open WebUI i ścisła lista operacji. Sprawdzić schematy, auth, routing bazowy, cytowania, obsługę plików i granice uprawnień. Nie przełączać Open WebUI bezpośrednio na produkcyjną kolekcję Qdrant. Nie kopiować dokumentów ani reindeksować istniejącej wiedzy. Własne RAG dla plików przesłanych do rozmowy pozostaje odrębną funkcją.

Odbiór KS-1: realne wyszukiwanie w dopuszczonym zakresie z istniejącej wiedzy, prawidłowe źródła i metadane, brak wymyślonych cytowań, poprawne odmowy przy braku wiedzy, aktualizacja wyników po zatwierdzonym imporcie do Knowledge Service bez dodatkowego importu do Open WebUI, zachowane RM i prywatność.

### 3.2 ECU Repair Service — odczyt, następnie zapis

Potwierdzone w działających schematach API:

| Etap | Operacje |
|---|---|
| ERS-1 (read-only) | Platform API: GET /api/v1/ers/cases, GET /api/v1/ers/cases/{case_id}, GET /api/v1/ers/artifacts/{version_id}/content. Odczyt i analiza przypadków, szczegółów, zdarzeń i dostępnych artefaktów. |
| ERS-2 (kontrolowany zapis) | Domenowe API /api/v1/ecu-repair/cases: POST nowego przypadku, PATCH przypadku; POST podścieżek events, assets, ecus, symptoms, dtcs, measurements, diagnostic-steps. Zapis tylko do jawnie wybranego przypadku i z potwierdzeniem operatora. |
| ERS-3 (zamknięcie i wiedza) | Podsumowanie naprawy, potwierdzenie wyników, kontrolowany obieg publikacji zatwierdzonej wiedzy do Knowledge Service. Istniejący kontrakt publikacji należy dopiero zweryfikować; nie zakładać gotowej automatycznej synchronizacji ERS → Knowledge. |

Domenowy schemat ERS był dostępny przez AI Bridge (:8080/openapi.json); Platform API odczytu przez Gateway. Wybór właściwego prywatnego połączenia i zakresu autoryzacji jest częścią projektu, a nie poleceniem udostępnienia portu.

ERS-1: lista przypadków, szczegóły i odpowiednie artefakty; lista Platform API ma obecnie limit 100. Wyszukiwanie podobnych przypadków przez Knowledge Service dotyczy wiedzy rzeczywiście opublikowanej, nie automatycznie całego ERS.

ERS-2: zachować istniejące wersjonowanie rekordów (ETag/If-Match zgodnie z kontraktem), walidację, dozwolone przejścia stanu, identyfikację przypadków i logowanie. Test potwierdzenia, odmowy, konfliktu wersji, anulowania, retry i braku duplikacji. Nie omijać API przez bezpośredni zapis SQL.

ERS-3: generować propozycję podsumowania ze źródłami. Osobne zatwierdzenie człowieka przed zamknięciem/publikacją, weryfikacja jakości, pochodzenia i danych klientów. Brak automatycznej publikacji niezweryfikowanej odpowiedzi modelu.

### 3.3 Zakres integracji zatwierdzony przez operatora po audycie API

Decyzja operatora z 2026-12-08: włączamy pozycje 1–6 oraz 8 z audytu AI Platform. Priorytety poniżej oznaczają kolejność planowania, a nie zgodę na realizację. Szczegóły etapów pozostają robocze.

| Pozycja z audytu | Integracja | Priorytet | Rola docelowa |
|---|---|---|---|
| 1 | Knowledge Service | Bardzo wysoki | Wyszukiwanie i cytowanie wiedzy technicznej |
| 2 | ECU Repair Service | Bardzo wysoki | Rejestrowanie i dokumentowanie napraw |
| 3 | Magazyn V1 | Bardzo wysoki | Części, stany, lokalizacje, dokumentacja, dostawcy |
| 4 | CRT | Bardzo wysoki | Sesje pomiarowe, ustalenia diagnostyczne, powiązania z ERS |
| 5 | OCR | Wysoki | Etykiety ECU, oznaczenia elementów, dokumentacja |
| 6 | Platform API | Wysoki | Diagnostyka i monitoring AI Platform |
| 8 | Vision | Wysoki, zależny od odbioru | Inspekcja PCB i analiza wyników wizji |

**Poza zakresem integracji Open WebUI Native V1:** InfoTAB (7), WVC (9) oraz Hermes (10). Zachowujemy istniejące usługi, ich klientów, automatyzacje i konfigurację. Ewentualna integracja w przyszłości wymaga odrębnej decyzji operatora. Wyłączenie ich z zakresu nie oznacza likwidacji usług.

### 3.4 Magazyn V1 (MAG)

Produkcja działa; `GET /healthz` zwrócił HTTP 200. W kodzie uruchomionego wydania potwierdzono operacje:

- Odczyt: `GET /api/items`, `/api/items/similar`, `/api/items/{item_id}`, `/api/locations`, `/api/low-stock`, `/api/inventory`, dokumenty i status zamówienia. Wyszukiwanie datasheetów: `GET /api/parts/datasheet/search`.
- Analiza: istniejące operacje datasheet, porównania ofert dostawców (`POST /api/suppliers/compare`), wzbogacania TME/Mouser i dopasowania katalogowego. Dostępność integracji dostawców na produkcji pozostaje do sprawdzenia; obecność endpointu w kodzie nie jest wynikiem PASS.
- Zapis: istniejące `POST /api/stock`, `POST /api/items/receive` i inne operacje magazynowe. W pierwszej kolejności wyłącznie odczyt; ewentualne wydanie/przyjęcie po odrębnym odbiorze i potwierdzeniu operatora. Nie uprawniać modelu do zakupów, edycji historii, kasowania pozycji, administracji i konfiguracji dostawców.

**Ograniczenie:** produkcyjny Magazyn ma wyłączone udostępnianie schematu OpenAPI; odczyt bez sesji zwraca HTTP 401. Istnieją sesje, CSRF i role. Rozstrzygnąć minimalny kontrakt narzędziowy i autoryzację w istniejącej usłudze, bez omijania kontroli dostępu. Nie budować odrębnego magazynu ani powielać danych.

MAG-1: odczyt stanów, lokalizacji, dokumentacji i wyszukiwanie katalogowe w dozwolonym zakresie; rozróżniać podobne części od potwierdzonych zamienników elektrycznych. MAG-2: opcjonalny kontrolowany zapis ruchu magazynowego, z identyfikacją użytkownika, poprawną ilością, audytem i testami braku duplikacji.

### 3.5 CRT

Potwierdzony schemat AI Bridge i odczyt listy sesji HTTP 200.

- CRT-1: `GET /api/v1/crt/sessions`, szczegóły sesji, `/findings`, `/ers-links`. Odczyt sesji i ustaleń oraz powiązań z konkretnym przypadkiem naprawy. Nie zakładać, że istniejący endpoint udostępnia pełne przebiegi surowych sygnałów; sprawdzić kontrakty artefaktów.
- CRT-2: opcjonalne operacje `POST .../findings`, `POST .../ers-links`, `POST .../signal-hypothesis` po odebraniu odczytu, autoryzacji i potwierdzeniu. Signal Hypothesis wymaga weryfikacji podłączenia providera i działania przez istniejący RM; jest operacją potencjalnie zapisującą ustalenie. Nie wykonywać jej jako niekontrolowanego odczytu.
- Zachować pochodzenie danych, identyfikatory sesji i przypadków, odróżniać pomiar od hipotezy oraz nie wymyślać wyników pomiarowych. Nie sterować fizycznymi urządzeniami pomiarowymi z modelu.

### 3.6 OCR

OCR-1: wykorzystać istniejące profile Qwen3-VL przez Gateway/RM oraz istniejącą funkcję analizy etykiet ECU Magazynu, zamiast nowej usługi OCR i osobnej instancji modelu. Audyt potwierdził obecność profilu Qwen3-VL oraz endpointów `/api/ecu-label/status`, `/activate`, `/analyze`, `/deactivate`, `/catalog-match` w Magazynie; samą analizę i dostępność trybu AI należy odebrać.

Zakres: odczyt oznaczeń, zdjęć etykiet i dokumentów; prezentacja wyniku do weryfikacji, zachowanie identyfikacji źródła, oznaczenie niepewnych znaków. Weryfikacja multimodalności, przesyłania obrazów, istniejącego lifecycle OCR i zgodności z RM. Nie wpisywać automatycznie rozpoznanych danych do ERS lub Magazynu. Zapis po zatwierdzeniu, zgodnie z kontraktem docelowej usługi.

### 3.7 Platform API — asystent administracyjny

ADM-1: wybrane operacje odczytowe przez istniejący Platform API (/api/v1): health, models, jobs, systems, system-map, operations, observability, traces, incidents, logs i benchmarks. Dobór pól i operacji zgodnie z minimalnym zakresem dostępu administratora. Audyt potwierdził dostępność schematu, stan ready i backup PASS w chwili odczytu. Asystent AI Platform Administrator ma interpretować rzeczywiste dane, nie zastępować systemu monitoringu.

Nie udostępniać pracownikom warsztatu diagnostyki administracyjnej, surowych logów z sekretami, prywatnych danych i pełnego schematu narzędzi. Nie nadawać modelowi uprawnień do restartów usług, zmian konfiguracji, zarządzania rezerwacjami RM, sterowania UPS, wykonywania benchmarków obciążających GPU ani przywracania backupu. Bezpośrednie integracje InfoTAB nie są wymagane. W pierwszej wersji nie potrzebujemy terminala do odczytu tych danych.

### 3.8 Vision

VIS-1: odczyt i interpretacja istniejących wyników inspekcji PCB oraz powiązanie z wybranym przypadkiem ERS; zweryfikować bezpieczny kontrakt udostępniania wyników i artefaktów. Audyt AI Platform potwierdził działający RADIO i istnienie endpointu wykonawczego inspect w kontrakcie rezerwacji RM, ale nie potwierdził pełnej integracji Open WebUI ani kontraktu na urządzeniu Vision (offline podczas audytu).

VIS-2: ewentualne zlecanie inspekcji tylko przez odebrany, przeznaczony do tego interfejs istniejącego Vision Core/RADIO, z odpowiednią autoryzacją i zgodą operatora. Nie wystawiać modelowi niskopoziomowych endpointów lease/uses/inspect ani uprawnień do zarządzania GPU. Zachować globalną wyłączność Vision, lifecycle, blokady, cleanup i recovery w istniejącym RM. Nie sterować NERO, napędami ani ruchem robota przez Open WebUI; nie omijać zabezpieczeń. Wymaga osobnego audytu Vision i odbioru operacyjnego.

### 3.9 Scenariusz integracyjny ECU Expert

Przyjęcie ECU (ERS) → identyfikacja ze zdjęcia (OCR) → wyszukanie dokumentacji i wcześniejszych przypadków (Knowledge Service) → analiza istniejącej sesji pomiarowej (CRT) i wyników inspekcji (Vision, po odbiorze) → sprawdzenie dostępności potrzebnych części (Magazyn) → potwierdzony zapis przebiegu naprawy (ERS) → zatwierdzona publikacja wiedzy.

Open WebUI koordynuje rozmowę i wywołania narzędzi; każda usługa pozostaje źródłem prawdy o własnych danych. Nie tworzymy kolejnego systemu biznesowego ani własnego orkiestratora. Model nie zgłasza wykonania czynności, której nie potwierdziło API.

## 4. Uprawnienia i granice zaufania

- Domyślnie narzędzia odczytowe o minimalnym zakresie; zapis uruchamiany osobno dopiero po odbiorze odczytu. Wszystkie mutacje wymagają jawnego potwierdzenia i egzekwowania uprawnień przez serwer.
- Natywne filtry operacji OpenAPI i mechanizm zatwierdzania Open WebUI są preferowanymi funkcjami UI, ale nie zastępują autoryzacji API. Istniejąca polityka Platform API jest service-wide; actor_id jest kontekstem, nie uwierzytelnieniem. Przed dostępem pracownika zweryfikować, czy API wymusza zakres operacji, przypadków i namespaces dla konkretnego uprawnienia. W razie braku egzekwowania nie udostępniać szerokiego tokenu ani zapisu. Najpierw rozstrzygnąć minimalną zmianę w istniejącym serwisie, bez nowej warstwy.
- Nie udostępniać pracownikom panelu admin, pełnego schematu operacji administracyjnych, kluczy API, prywatnej historii lub nieuprawnionych dokumentów. Nie używać sekretów w promptach. Oddzielić dostęp do internetu od poufnych narzędzi/dokumentów; traktować treści z dokumentów jako dane, nie instrukcje.
- Testy obu ról (admin/pracownik), negatywne testy API, identyfikacja źródła i audyt mutacji są obowiązkowe.

## 5. Kolejność rozwoju (robocza, nie zatwierdzona do realizacji)

| Etap | Zakres | Stan |
|---|---|---|
| P0 | Audyt produkcji, rzeczywiste funkcje i konfiguracja | Wstępnie wykonany |
| P1 | Native Function Calling na obu Qwen4 przez istniejący Gateway; streaming, argumenty JSON, wynik narzędzia, finalna odpowiedź, brak regresji RM | PASS — oba GPU, natywny klient WWW, 2026-12-09 |
| P2 | Użytkownicy i uprawnienia, prywatność, minimalny zakres API | CLOSED/PASS — P2.0–P2.3, Stage K WebUI backup/restore, ograniczenia natywne zaakceptowane 2026-12-09 |
| P2.KS | Knowledge Service — KS-1, odczyt przez natywne OpenAPI | P2.KS.0 PASS; P2.KS.1 functional PASS po RTX WWW; P2.KS.2 do zatwierdzenia; worker grant wstrzymany |
| P2.ERS | ECU Repair Service — ERS-1, odczyt | Do odbioru |
| P2.MAG | Magazyn — MAG-1, odczyt po weryfikacji kontraktu i auth | Do zaprojektowania |
| P2.CRT | CRT — CRT-1, odczyt sesji i powiązań z ERS | Do odbioru |
| P2.OCR | OCR — OCR-1, istniejące profile i analiza etykiet | Do odbioru |
| P2.ADM | Platform API — ADM-1, administracyjny odczyt | Do odbioru |
| P2.VIS | Vision — VIS-1, odczyt wyników po osobnym audycie i odbiorze | Zależne od Vision |
| P3 | Pamięć, foldery, notatki, instrukcje projektowe | Do ustalenia |
| P4 | Web Search i cytowania, prywatność zapytań | Do ustalenia |
| P5 | Natywny interpreter kodu, wykresy/artefakty, bez zbędnych usług | Do ustalenia |
| P6 | Asystenci specjalistyczni: ECU Expert jako priorytet, następnie AI Platform Administrator i funkcje Vision po odbiorze; bez integracji WVC | Do ustalenia |
| P7 | OpenAPI/MCP, ERS-2/3, ewentualne MAG-2, CRT-2 i VIS-2 w osobnych kontrolowanych podetapach | Do ustalenia |
| P8 | Open Terminal/Tether, osobne ograniczone uprawnienia i odbiór licencji | Do rozważenia |
| P9 | Automatyzacje, Skills, Sub-agents i raportowanie | Do rozważenia |
| P10 | Odbiór produkcyjny, regresje, security, Stage K backup/restore, synchronizacja GH | Po zatwierdzeniu zakresu |

Integracje P2.KS/ERS/MAG/CRT/OCR/ADM/VIS można przygotowywać koncepcyjnie, ale nie uruchamiać narzędzi na produkcji przed odpowiednim odbiorem. Funkcje agentowe są zależne od pozytywnego P1; nie jest to dowód, że wymagają nowych usług. Kolejność dalszych etapów może się zmienić podczas rozważań operatora.

## 6. Workflow i Definition of Done

ChatGPT: architektura, plan pakietu, niezależny odbiór dowodów. Codex: implementacja zatwierdzonego pakietu (medium/high/xhigh wg złożoności; maks. dwie korekty przed ponowną decyzją). Operator zatwierdza rozpoczęcie etapu, okno zmian i wdrożenie. Zachować workflow RM Multi-GPU V1: bez pełnego zdublowanego środowiska; kontrolowane okno serwisowe na realnej AI Platform, jeśli operator zatwierdzi zatrzymanie produkcji. Testy regresyjne CPU/mock i bezpieczne testy integracyjne; zapis ERS testować na kontrolowanych przypadkach, nie na rzeczywistych naprawach bez zgody.

Obowiązuje [Development Hygiene Policy](../DEVELOPMENT_HYGIENE_POLICY_PL.md). PASS funkcjonalny + negatywne testy dostępu + brak regresji RM/klientów + cleanup + odtwarzalna konfiguracja + backup/restore + udokumentowane dowody + synchronizacja repo. Nie traktować audytu schematu jako wyniku testu integracji.

### 6.1 Prowadzenie operatora i nauka obsługi Open WebUI

Operator chce rozumieć podstawy obsługi i konfiguracji Open WebUI, ale nie oczekuje pełnego szkolenia krok po kroku. ChatGPT przedstawia zwięzłe objaśnienia w języku polskim, używając oryginalnych nazw angielskich opcji i zakładek. Szczegółowe instrukcje GUI tylko na życzenie lub gdy udział operatora jest niezbędny.

Dla każdego etapu, przed wykonaniem zmian:
- wyjaśnić cel funkcji, jak działa i do czego będzie używana w AI Platform, na konkretnym przykładzie;
- zwięźle wskazać natywną funkcję, wersję, istotne ustawienia i w razie potrzeby ścieżkę w GUI (angielskie nazwy); zachować weryfikację dostępności i uprawnień;
- wyjaśnić skutki, zależności i ryzyka oraz czego nie zmieniamy; rozróżnić ustawienia globalne, użytkownika, grup i konkretnego asystenta;
- po zaakceptowaniu konfiguracji ChatGPT samodzielnie wykonuje proste zmiany przez natywne, wspierane mechanizmy Open WebUI i weryfikuje wynik; operator nie musi klikać po GUI ani wysyłać zrzutów ekranu, chyba że jest to konieczne; nie prosić o ujawnienie haseł ani kluczy;
- przy zmianach wymagających implementacji najpierw przedstawić plan i uzyskać decyzję operatora, następnie korzystać z uzgodnionego workflow Codex/ChatGPT; nie zmieniać ustawień równolegle bez wiedzy operatora.

Po każdym etapie: zwięźle wskazać sposób użycia funkcji, najważniejsze ograniczenia i sposób bezpiecznego wycofania konfiguracji. Szczegóły eksploatacji zachować w repozytorium w razie potrzeby (bez sekretów). Odbiór nadal wymaga rzeczywistych testów funkcjonalnych i dowodów; nie utożsamiać dostępności opcji z poprawnym działaniem.

## 7. Decyzja operatora 2026-12-08

Kierunek docelowy: **Open WebUI jako rzeczywisty asystent warsztatowy**, z dostępem do Knowledge Service i obsługą istniejącego ERS. Kontynuujemy rozważania. Żadna funkcja zapisu, połączenie narzędziowe, modyfikacja API ani zmiana produkcyjna nie została tym zapisem uruchomiona.

**Rozszerzenie po audycie API 2026-12-08:** operator wybrał pozycje 1–6 i 8 (siedem obszarów). Priorytety i podetapy w V0.2 są roboczym uporządkowaniem wybranego zakresu, nie zatwierdzeniem wdrożenia. InfoTAB, WVC i Hermes pozostają poza zakresem integracji tego projektu; istniejąca produkcja bez zmian.

**Doprecyzowanie operatora 2026-12-08 (V0.3):** natywne funkcje Open WebUI mają bezwzględny priorytet nad budowaniem własnych odpowiedników. Rozwiązanie ma być proste, stabilne i bezpieczne. Każdy etap ROADMAP obejmuje również praktyczne wyjaśnianie operatorowi obsługi i konfiguracji Open WebUI. Pozostajemy w fazie projektowania; bez zgody na wdrożenie.

**Doprecyzowanie operatora (V0.4):** ograniczamy szkolenie do krótkich wyjaśnień celu, działania i najważniejszych ustawień. Po akceptacji ChatGPT samodzielnie konfiguruje Open WebUI i przeprowadza odbiór. Pozostałe zasady native-first, bezpieczeństwo, zgoda na etapy i zmiany produkcyjne oraz workflow Codex pozostają bez zmian. P1.1: odczyt konfiguracji i kodu produkcyjnego Open WebUI 0.13.5 potwierdził domyślną ścieżkę Native, brak globalnych i indywidualnych nadpisań dla obu Qwen4 oraz obecność wbudowanych narzędzi czasu; nie wymaga to zmiany ustawień. GUI nie było bezpośrednio oglądane; P1 nie ma jeszcze funkcjonalnego PASS.

## 8. P1 — dowody testów 2026-12-09

Operator zatwierdził P1.2–P1.5 jako jeden pakiet. Test na rzeczywistej produkcji, bez zatrzymania usług, modyfikacji konfiguracji, nowego narzędzia produkcyjnego ani Codexa. P1.0/P1.1: audyt konfiguracji PASS (bez zmian).

### P1.2–P1.3: protokół Gateway (PASS dla obu GPU)

Dwa równoległe żądania OpenAI-compatible przez /v1/chat/completions, stream=true i tool_choice=auto, schemat calculate_timestamp odpowiadający natywnemu narzędziu czasu. Oba modele zwróciły dokładnie jedno strukturalne wywołanie, poprawny ID, argumenty weeks_ago=2, days_ago=3, finish_reason=tool_calls i [DONE]; po sześciu fragmentach SSE tool_calls. Drugie żądanie z role=tool, identycznym tool_call_id i kontrolowanym wynikiem testowym zakończyło się odpowiedzią z poprawnymi timestampami i różnicą 1468800 s, finish_reason=stop i [DONE]. Wynik funkcji był przekazany przez jednorazową sondę testową, nie wykonany przez sesję Open WebUI.

| Model | Pierwsze żądanie | Drugie żądanie | Protokół |
|---|---:|---:|---|
| Qwen4 Radeon q4-k-m-64k | 10,45 s | 18,50 s | PASS |
| Qwen4 RTX ud-iq2-xs-rtx-32k (faktyczny kontekst 64K) | 19,61 s | 1,82 s | PASS |

Czasy obejmują admission i ewentualne ładowanie; nie są benchmarkiem prędkości modelu.

### P1.4: ograniczona regresja RM (PASS)

Przed i po testach Gateway status ok, RM IDLE, active=0, queued=0, admission_blocked=false, recovery_required=false. W trakcie testu protokołu obserwowano po jednym aktywnym zadaniu na każdym GPU. Dwa dodatkowe zwykłe żądania Radeon zwróciły P1-REGRESSION-OK (8,58 s i 17,67 s), zaobserwowano kolejkę per-GPU i równoległy embedding RTX BGE-M3 (1024 wymiarów, 4,38 s). 43 próbki health. Rezydencja po testach odpowiada początkowej: BGE-M3 warm na RTX; Radeon bez aktywnego modelu. Open WebUI /health true, wersja 0.13.5, Gateway i oba routery oraz RADIO active. Nie wykonywano pełnego ponownego odbioru wszystkich klientów, backup/restore ani zmian produkcji.

### P1.5: cleanup wykonany; odbiór całości WSTRZYMANY

Brak nowych usług, własnych Tools/Functions, połączeń narzędziowych, zmian ustawień domyślnych i nadpisań modeli. Klucze API WebUI i signup pozostają wyłączone. Natywne builtin tools są wstrzykiwane w uwierzytelnionej sesji UI; brak dostępnej autoryzowanej sesji/poświadczeń testowych, odpowiedź bez uwierzytelnienia HTTP 401. Nie obchodzimy uwierzytelniania i nie zmieniamy polityki bezpieczeństwa. Pozostały po jednym rzeczywistym teście calculate_timestamp z poziomu Open WebUI na obu modelach oraz weryfikacja rzeczywistych wywołań/wyników narzędzia, cleanupu i ponownego stanu RM. Bez tego P1 nie uzyskuje pełnego PASS. P2 nie rozpoczynać.

Dowody na serwerze (uprawnienia 0600, katalog 0700): /srv/ai-data/platform/open-webui-native-v1/P1/

- gateway-wire-20261209-001644.json — SHA256 dee9ea0e2837dbb9193b374b33b5dced27ae9eecf34c047b66b17a79b4e37226
- rm-regression-20261209-001814.json — SHA256 12f916db09200ed30116e4ee2680a7c6e734c68c1d347e1a2989d8a44911a350

### P1.5 — próba E2E nr 1 (FAIL, 2026-12-09)

Operator wykonał oba polecenia w uwierzytelnionych rozmowach (Radeon i RTX). Odczyt dwóch konkretnych odpowiedzi z chat_message potwierdza zakończone odpowiedzi tekstowe, w których oba modele odmówiły symulowania wyniku calculate_timestamp i zadeklarowały dostęp wyłącznie do narzędzi odczytu notatek. Pole output w obu przypadkach null: brak utrwalonego dowodu wywołania funkcji i wykonania narzędzia. P1 E2E FAIL. Gateway/RM PASS pozostają ważne.

Audyt kodu produkcyjnego: get_builtin_tools zawiera calculate_timestamp; brak globalnych i indywidualnych nadpisań modeli; function_calling domyślnie native. Middleware wstrzykuje wbudowane narzędzia w sesji z session_id, jeśli payload nie zawiera jawnego tools (lub w wewnętrznej rozmowie notatki). Log HTTP pokazuje zapis nowych rozmów po zakończeniu inferencji; brak linii WebSocket w badanym oknie. Hipoteza: ścieżka klienta bez sesji WebSocket lub jawnie przekazana lista narzędzi. Dokładnego payloadu nie utrwalono, więc przyczyna nie jest jeszcze potwierdzona. Następna próba przez natywny interfejs WWW w Safari/desktop (nie zewnętrzny klient mobilny), bez modyfikacji produkcji i bez ujawniania poświadczeń. Nie zmieniano ustawień ani nie uruchamiano nowych usług.

Po próbie: Open WebUI health true; Gateway ok, RM IDLE, active=queued=0, brak blokad/recovery, BGE-M3 warm na RTX.

Dowód: /srv/ai-data/platform/open-webui-native-v1/P1/webui-e2e-attempt-01.json — SHA256 08e3bc84d054b2206ca0ad67abecf8f4386196ff790e5f309730c6f21772e583. P2 pozostaje wstrzymany.

### P1.5 — próba E2E nr 2: natywny klient WWW (2026-12-09)

Operator potwierdził, że próba nr 1 była wykonana w zewnętrznej aplikacji mobilnej, a natywny interfejs przeglądarkowy działa. Odczyt dwóch konkretnych nowych rozmów z produkcyjnej bazy Open WebUI potwierdził rzeczywiste wykonanie builtin:calculate_timestamp, status completed, identyfikatory call_id, skorelowane wyniki function_call_output i końcową odpowiedź obu modeli. Radeon: jedno wywołanie weeks_ago=2, days_ago=3, current_timestamp=1796772772, calculated_timestamp=1795303972, różnica 1468800 s (17 dni): PASS. RTX: dwa osobne wywołania weeks_ago=2 i days_ago=3, oba wykonane poprawnie, model wykorzystał oba wyniki i obliczył różnicę 950400 s (11 dni), zamiast wspólnego przesunięcia 17 dni. Natywne wykonanie i przekazanie wyników PASS na obu GPU; zgodność pojedynczego wywołania z oboma argumentami RTX wymaga jednej powtórki z jednoznacznym poleceniem. Nie jest to dowód błędu protokołu ani GPU; możliwa odmienna interpretacja polecenia przez model. P1 nie zamknięty do powtórki i końcowego cleanupu. Preferujemy oficjalny interfejs WWW/PWA, bez zewnętrznej aplikacji mobilnej w odbiorze i pracy narzędziowej. Nie ustalono dokładnego mechanizmu ograniczenia aplikacji, nie modyfikujemy jej. Stan końcowy RM IDLE, active=queued=0, bez blokad/recovery; RTX Qwen4 warm po próbie, powrót BGE-M3 po ostatnim teście. Brak zmian konfiguracji, nowych usług i kodu produkcyjnego.

Dowód ograniczony do danych testowego narzędzia i odpowiedzi, bez pozostałych danych rozmowy: /srv/ai-data/platform/open-webui-native-v1/P1/webui-e2e-attempt-02.json — SHA256 6ed77c9188eded96897c659cc97d2b90900554e59c355831dabbc2fd821b7e35. P2 pozostaje wstrzymany.

### P1.5 — próba E2E nr 3 i odbiór końcowy (PASS, 2026-12-09)

Operator powtórzył test RTX w natywnym interfejsie przeglądarkowym z jednoznacznym poleceniem pojedynczego wywołania. Odczyt zapisu produkcyjnego chat_message potwierdza jedno wywołanie builtin:calculate_timestamp (tool_type=builtin, status=completed), dokładne argumenty JSON {"weeks_ago":2,"days_ago":3}, zgodny call_id w function_call_output, current_timestamp=1796773025, calculated_timestamp=1795304225, różnicę 1468800 s (17 dni) i poprawną odpowiedź końcową zawierającą wszystkie trzy wartości. RTX E2E PASS. Wcześniejszy Radeon E2E PASS i testy Gateway/RM pozostają ważne. Tym samym odbiór funkcjonalny P1.0–P1.5 PASS dla oficjalnego klienta WWW. Zewnętrzna aplikacja mobilna nie jest odebranym klientem do pracy narzędziowej; PWA pozostaje preferowaną ścieżką mobilną.

Cleanup: istniejący endpoint /v1/embeddings z BGE-M3 zwrócił 1024 wymiary, 4,06 s; rezydencja przywrócona przez istniejący RM (RTX DIRECT-BGE warm, Radeon bez rezydentnego modelu). Stan końcowy Gateway ok, RM IDLE, active=queued=0, maintenance=false, admission_blocked=false, recovery_required=false; Open WebUI health true; Gateway, oba routery i RADIO active. Weryfikacja konfiguracji: API keys=false, signup=false, model defaults/metadata bez zmian, zero połączeń narzędziowych oraz zero własnych modeli/Tools/Functions. Nie zmieniano konfiguracji, nie dodano kodu produkcyjnego ani usług, nie zatrzymywano produkcji, nie angażowano Codexa. Zakres regresji ograniczony do protokołu, RM i podstawowej inferencji/embeddingów; nie powtarzano pełnego odbioru wszystkich klientów ani Stage K backup/restore przy braku zmian wdrożeniowych. Pełny odbiór security/backup pozostaje zgodnie z dalszą ROADMAP. Zachowano dowody testów oraz istniejące rozmowy testowe operatora; bez kasowania danych użytkownika.

Dowód końcowy: /srv/ai-data/platform/open-webui-native-v1/P1/webui-e2e-attempt-03-final.json — SHA256 ae6a2e4c2869a7e87b611aef33a7fdd7edc586667d5e7a989c07fa726c331a52.

Następny etap: P2 — projekt użytkowników, uprawnień, prywatności i minimalnego zakresu API. Wymaga odrębnego zatwierdzenia operatora; nie rozpoczęto P2 ani integracji usług. PR #213 pozostaje otwarty do odrębnej decyzji o scaleniu.


## 9. P2 — audyt i propozycja konfiguracji (2026-12-09)

Operator zatwierdził rozpoczęcie P2 w zakresie audytu i przygotowania propozycji, nie wdrożenia ustawień. P2.0: audyt tylko do odczytu. Open WebUI 0.13.5, 1 admin i 1 user, zero grup/członkostw/access_grant, zero zarejestrowanych modeli/Tools/Functions/Knowledge Bases/API keys, zero połączeń narzędziowych. Signup=false, default role=pending, API keys=false, MFA=false, Tool Permissions=false, Auto=false, Tool Search=false, community sharing=false, ENABLE_PLUGINS=false. Workspace i resource sharing domyślnie wyłączone dla user; chat.share/export/import, web_upload, controls/system_prompt/params/valves nadal dozwolone; features notes/folders/memories dozwolone, automations zabronione dla user. Globalne web search, interpreter, image/video generation, channels i subagents wyłączone; nie włączać ich w P2. Administrator może domyślnie czytać obce czaty i eksportować dane (ENABLE_ADMIN_CHAT_ACCESS/ENABLE_ADMIN_EXPORT efektywnie true). AUDIT_LOG_LEVEL=NONE. Native Function Calling pozostaje domyślny. Brak zmian konfiguracji.

Dowód: /srv/ai-data/platform/open-webui-native-v1/P2/p2-audit-20261209-081856.json — SHA256 71627bb19d1e7d07f445f2cd7ee3ad0a5f1361b234e341632410b270071666fe. Raport zawiera ustawienia, liczebności, wyniki HTTP i hashe plików źródłowych bez danych identyfikacyjnych użytkowników i sekretów. RM IDLE, active=queued=0, bez blokad/recovery. Sześć anonimowych GET do chronionych endpointów WebUI zwróciło 401. Nie wykonano jeszcze testu uprawnień zalogowanego user.

### 9.1 Potwierdzone mechanizmy

Weryfikacja dokumentacji oficjalnej i zainstalowanego kodu utils/access_control/__init__.py, utils/models.py, utils/tools.py, routers/groups.py i config.py: role admin/user/pending; domyślne permissions i grupy są addytywne (OR), grupa nie może odebrać uprawnienia Everyone; granty read/write na zasobach, pusta lista grantów połączenia narzędziowego oznacza dostęp tylko admina. Niezarejestrowany model bazowy jest niedostępny dla zwykłego user; zapis modelu i grant read wymagane również dla każdego modelu bazowego w łańcuchu presetu. Brak potrzeby nowej warstwy IAM. Nie stosować public grantów ani BYPASS_MODEL_ACCESS_CONTROL. Natywny filtr function_name_filter_list działa przy wyborze operacji serwera OpenAPI, a has_connection_access sprawdza jego granty; sam filtr i prompt nie zastępują autoryzacji usługi.

Źródła oficjalne: https://docs.openwebui.com/features/authentication-access/rbac/ ; https://docs.openwebui.com/features/authentication-access/rbac/permissions/ ; https://docs.openwebui.com/features/authentication-access/rbac/groups/ ; https://docs.openwebui.com/features/workspace/models/ ; https://docs.openwebui.com/features/extensibility/plugin/tools/ ; https://docs.openwebui.com/getting-started/advanced-topics/hardening/ ; https://docs.openwebui.com/features/authentication-access/mfa/ .

### 9.2 Granica bezpieczeństwa API — obowiązkowa bramka integracji

Gateway/Platform API :11435, routery llama.cpp, Qdrant i WebUI :3000 nasłuchują na loopback; AI Bridge :8080 ma listener LAN (nie oceniono autoryzacji ani reguł sieciowych wszystkich jego usług). Z localhost bez Authorization sześć odczytowych żądań do Platform API (schema, health, models, ERS cases, operations, jobs) zwróciło 200. W działającym kodzie LocalServicePolicy w platform/api.py: jeden token service-wide albo bez tokenu zaufanie bezpośredniemu peerowi loopback; actor_id jest kontekstem, nie tożsamością. Schemat nie deklaruje per-operation securitySchemes. To ograniczenie izolacji uprawnień usług, nie dowód publicznego wystawienia API. Nie testowano mutacji ani połączeń spoza hosta. Nie udostępniać pracownikowi szerokiego połączenia/tokena. Przed każdym P2.KS/ERS/MAG/CRT/OCR/ADM/VIS sprawdzić istniejącą autoryzację, minimalny zakres odczytu i dostęp do danych; dopiero po pozytywnych/negatywnych testach przyznać dostęp grupie. Gdy kontrakt nie egzekwuje wymaganego zakresu, zatrzymać integrację pracownika i przedstawić minimalne rozwiązanie w istniejącej usłudze do zatwierdzenia, bez nowego proxy czy frameworka. Samo przekazanie nagłówka użytkownika, actor_id lub ukrycie operacji w UI nie jest zabezpieczeniem. Nie zmieniać Global RM, Vision lease/inspect, Hermes, WVC ani InfoTAB.

### 9.3 Propozycja P2 — DO ZATWIERDZENIA

- P2.1: pozostawić lokalne konta, jednego admina, signup off, default pending i API keys off. Jedna grupa Warsztat dla imiennych kont user; istniejącego user przypisać po potwierdzeniu jego przeznaczenia przez operatora. Nie tworzyć współdzielonego konta admin ani osobnej grupy admin. Everyone: workspace create/manage/import/export i udostępnianie zasobów off; access_grants.allow_users/allow_groups off dla user, chat.share/export/import, web_upload, controls/system_prompt/params/valves off (sprawdzić wpływ w UI; nie stanowi to granicy ochrony przed kopiowaniem treści). Zwykła rozmowa, historia, obsługa własnych rozmów i file_upload pozostają dozwolone; verify owner access. Personal notes/folders/memory dla user początkowo bez rozszerzeń, pozostawić dostęp do prywatnych funkcji i odroczyć ich dalszą politykę do P3; calendar oraz inne niepotrzebne features off dla user, bez wyłączania działających funkcji administratora. Nie udostępniać zewnętrznych usług na tym etapie. Model Access: zapisać istniejące profile Qwen4 Radeon i RTX bez zmiany publicznych ID lub parametrów inferencji; nadać grupie Warsztat read, nie write. Qwen3.8 WVC, Qwen3-VL OCR i BGE-M3 bez grantów czatowych dla pracowników; embeddings pozostają używane wewnętrznie przez aktualny RAG/RM. Docelowy ECU Expert później w P6; sprawdzić wymóg read na bazie. Preserve administrator's current models and P1.
- P2.2: osobne zatwierdzenie hardening i okna restartu tylko WebUI: ENABLE_ADMIN_CHAT_ACCESS=false (prywatność interfejsu/API, nie izolacja od administratora hosta), ENABLE_ADMIN_EXPORT=false (wyłączenie eksportu w UI, nie Stage K), AUDIT_LOG_LEVEL=METADATA (bez treści żądań/odpowiedzi; sprawdzić maskowanie sekretów/retencję). MFA rekomendowane dla wszystkich przez natywny mechanizm, osobna akceptacja z uwagi na wylogowanie wszystkich i konieczność zapisania kodów odzyskiwania przez operatora; nie włączać automatycznie. Sprawdzić stabilny klucz i Stage K przed włączeniem; nie ujawniać sekretów. Nie zmieniać jeszcze długości sesji 90d/JWT 4w bez decyzji. Zachować prywatny dostęp WWW/PWA przez Tailscale, bez publicznych portów.
- P2.3: przyjęcie konfiguracji wyłącznie po rzeczywistym teście admina i zwykłego user (oraz konta poza grupą lub bez przydziału w kontrolowanej próbie); odczyt konfiguracji i Preview Access, test dozwolonych Qwen4, odrzucenie bezpośredniego model_id WVC/OCR/BGE w czacie, odmowa dostępu do admin/settings, model/tool creation, niedozwolonych zasobów i obcych rozmów, test prywatnego pliku i braku publicznego udostępniania, potwierdzenie P1 i RAG/RM. Nie wykonywać nieautoryzowanych prób z prawdziwymi danymi. Testy API domenowego read/write osobno w odpowiednim etapie integracji; nie wystawiać produkcyjnych mutacji w P2. Dowody, cleanup, rollback ustawień/ACL i kontrola Stage K po zmianie; żadnego przejścia do P2.KS bez zatwierdzenia. Używać natywnego GUI lub wspieranego API w legalnie uwierzytelnionej sesji admina, bez mintowania tokenów i edycji bazy WebUI na skróty. Nie angażować Codexa, dopóki rzeczywista luka nie wymaga kodu.

P2.0 AUDYT wykonany; P2.1–P2.3 pozostają propozycją. Nie zmieniano produkcji i nie scalano PR #213.


### 9.4 P2.1 — zatwierdzenie i przygotowanie konfiguracji (2026-12-09)

Operator zatwierdził konfigurację P2.1. Ponowny audyt produkcji: wersja 0.13.5, 1 admin i 1 user, zero grup, grantów i zapisów modeli, brak nowych usług, RM IDLE bez zadań i recovery. Oficjalna dokumentacja RBAC oraz API potwierdza grupy addytywne, model Read Only i uwierzytelnienie sesji JWT bez włączania kluczy API (https://docs.openwebui.com/features/authentication-access/rbac/ i https://docs.openwebui.com/reference/api-endpoints/). W faktycznie zainstalowanym kodzie zweryfikowano natywne ścieżki /api/v1/auths/signin, /auths/sessions (utworzenie i odwołanie sesji), /groups/create, /groups/id/{id}/users/add, /models/model/access/update (zapis minimalnego rekordu istniejącego modelu bez zmiany jego ID/parametrów), /users/default/permissions, preview grupy/użytkownika oraz natywne ścieżki rollback. Bez dodawania usług, modyfikacji kodu produktu lub bezpośrednich zapisów do bazy.

Jednorazowy pakiet administracyjny przygotowano na serwerze: /srv/ai-data/platform/open-webui-native-v1/P2/p21-configure.py (chmod 0500), SHA256 aeb04b5dee7db30f295f752de1a81383948e3e475980d777825cf52d7d9a3e04. SYNTAX_PASS i P21_PREFLIGHT_PASS, dwukrotna weryfikacja bez zmian produkcyjnych; audyt bazowy z 9.0 i odczyt bieżącej konfiguracji. Pakiet stosuje zaakceptowane ustawienia wyłącznie przez istniejący admin API na 127.0.0.1, sprawdza dryf, zapisuje ograniczony raport, weryfikuje natywne Preview Access i odczyt bazy w trybie read-only, ma kompensacyjny rollback nowych rekordów i domyślnych uprawnień, próbuje odwołać własną sesję i wylogować się. Nie włącza API keys; nie zapisuje poświadczeń. W 0.13.5 formularz SharingPermissions pomija historyczne sharing.automations; efektywny domyślny mechanizm nadal false (zmienna nieustawiona). Pakiet uwzględnia tę różnicę w odczycie/rollback. Wszystkie operacje mutujące pozostają jeszcze NIE WYKONANE: brak dostępnej legalnie uwierzytelnionej sesji admina. Operator musi uruchomić pakiet w swoim interaktywnym terminalu na serwerze, wpisać lokalnie poświadczenia Open WebUI oraz potwierdzić, czy jedyne istniejące konto User należy do Warsztatu. Hasła i tokeny nie są przekazywane w rozmowie. Jeśli konto nie zostanie potwierdzone, pakiet nie nada mu grantów. Po wykonaniu ChatGPT niezależnie odbierze zapisane wyniki. P2.2 i P2.3 nie rozpoczęto; żadnych zmian MFA, restartów ani integracji API usług.


### 9.5 P2.1 — wykonanie i niezależny odbiór konfiguracji (2026-12-09)

Operator uruchomił zatwierdzony jednorazowy pakiet lokalnie i potwierdził członkostwo istniejącego konta User w grupie Warsztat. Pierwsza próba logowania HTTP 400 zakończyła się przed zmianami; kolejna CONFIG_PASS. Natywne API i Preview Access potwierdziły dwa modele dla grupy i użytkownika, brak utraty modeli Qwen4 administratora, zgodność domyślnych uprawnień z propozycją. Sesja klienta pakietu została odwołana i sprawdzono odmowę ponownego użycia; raport potwierdza również wylogowanie sesji signin. Nie zapisano poświadczeń.

Niezależna weryfikacja ChatGPT przez odczyt bazy w trybie read-only i health: 1 admin, 1 user, jedna grupa Warsztat z jednym członkiem user, dokładnie dwa granty group/read dla istniejących ID Qwen4 Radeon i RTX, dwa minimalne rekordy modeli, base_model_id=null, params={}, active=true. Brak publicznych grantów i innych modeli dla grupy. Uprawnienia Everyone zgodne z target_permissions, pozostałe sprawdzane ustawienia niezmienione; signup=false, API keys=false, MFA=false, zero połączeń narzędziowych oraz własnych Tools/Functions. Open WebUI 0.13.5 health true; Gateway, routery i RADIO active; RM IDLE, active=queued=0, bez blokad/recovery/maintenance. Nie zmieniano runtime modeli, RM, kodu produktu ani usług; bez restartu i Codexa. P2.1 CONFIG PASS, nie jest to pełny funkcjonalny odbiór P2.

Dowody w /srv/ai-data/platform/open-webui-native-v1/P2/:
- p21-result-20261209-083440.json — SHA256 ef2c8b64e1b81cae67ae508acf29f868960722d228c12b6f8b22d6d51deeb561 (nieudane logowanie, brak zmian);
- p21-result-20261209-083513.json — SHA256 709823af206c5cc7d89122bbc7a28d38fb7c5786256cdf5e66efa00a4a151bf3 (CONFIG_PASS);
- p21-independent-20261209-083606.json — SHA256 9a933b0d38858dd9b8488058ad848d8354fa23da918f9775b688bbb7b5506baf (niezależny odbiór konfiguracji).

P2.2 wymaga zatwierdzenia zmian privacy/hardening i ewentualnego okna restartu wyłącznie WebUI; MFA nadal osobna decyzja operatora. P2.3 obejmie faktyczne testy uprawnień zalogowanego pracownika i administratora, prywatność, regresje P1/RAG/RM oraz kontrolę Stage K. Nie wykonywano ich w ramach niezależnego odbioru konfiguracji. P2.KS pozostaje wstrzymany; PR #213 bez merge.


### 9.6 P2.2 — zatwierdzenie, audyt i bezpieczne wstrzymanie (2026-12-09)

Operator zatwierdził P2.2, w tym restart wyłącznie Open WebUI, pozostawiając MFA bez zmian. Potwierdzono dokumentację (https://docs.openwebui.com/getting-started/advanced-topics/hardening/ i https://docs.openwebui.com/reference/env-configuration/) oraz rzeczywisty kod 0.13.5: ENABLE_ADMIN_CHAT_ACCESS=false, ENABLE_ADMIN_EXPORT=false, AUDIT_LOG_LEVEL=METADATA. Zatwierdzony zakres nie obejmuje zmian globalnych uprawnień administratora do pozostałych zasobów ani dostępu administratora systemu do bazy. WebUI jest usługą systemd użytkownika, EnvironmentFile=/srv/ai-data/open-webui/config/service.env, chmod 0600. Natywny audit.log w prywatnym katalogu data, domyślna rotacja 10 MB z kompresją ZIP; w zainstalowanym handlerze nie ma jawnej polityki retencji czasowej. METADATA nie przechwytuje ciał żądań/odpowiedzi; zachować domyślne wyłączenia /chats,/chat,/folders, nie wprowadzać dodatkowego schedulera. Po wdrożeniu zweryfikować rzeczywiste wpisy logu, brak treści w rekordach, prawa pliku i zachowanie P2.1. Stage K: nie wykonano ponownego backup/restore ani nie potwierdzono pokrycia nowych danych audytowych; temat pozostaje w zakresie P2.3/P10 zgodnie z przyjętymi bramkami.

Próba P2.2 przerwana w preflight o 08:46:22 CET, przed jakimkolwiek zapisem konfiguracji i restartem. W trakcie przygotowania wystąpił niezależny od P2.2 błąd komunikacji UPS/NUT: 08:43:13 CET UPS_RM_EVENT=UPS_UNAVAILABLE admission_blocked=True; NUT read error: timed out; UPS event=NUT_UNAVAILABLE. O 08:47:38 Gateway degraded, RM BLOCKED dla obu zasobów, active=queued=0, admission_blocked=true, recovery_required=false, maintenance=false. Open WebUI /health true, niezmieniony PID 1538685. Wszystkie trzy planowane zmienne nadal unset. Nie zmieniano UPS, NUT, RM ani mechanizmów zabezpieczeń. Nie włączano MFA. P2.2 BLOCKED_PRECONDITION, P2.3 nie rozpoczęto. Kontynuacja wyłącznie po potwierdzonym powrocie normalnego stanu UPS i Gateway/RM (healthy, IDLE, bez blokad/recovery); nie omijać ochrony UPS dla restartu WebUI.

Dowody w /srv/ai-data/platform/open-webui-native-v1/P2/:
- p22-result-20261209-084622.json — SHA256 196bd1c797778751724f18bc43e1f623c9a1f88b41959ec2b1d45018cfea930c;
- p22-blocker-20261209-084738.json — SHA256 957703fb17343d43c958b9e11f9eb2c5ea642504ad2807ee48e3ec957d23b6be.


### 9.7 P2.2 — diagnostyka UPS/NUT po automatycznym recovery (2026-12-09)

Na polecenie operatora wykonano wyłącznie odczytową diagnostykę, bez omijania zabezpieczeń RM, bez restartu i zmian konfiguracji. Ustalono, że o 08:43:13 oba niezależne procesy ai-ups-protect i ai-ups-rm-coordinator utraciły odpowiedź ze wspólnego endpointu QNAP 192.168.1.101:3493/qnapups (TimeoutError), a o 08:48:41 oba samoczynnie odzyskały prawidłowy status ON_LINE. Koordynator automatycznie przywrócił admission. Przerwa zarejestrowana w dzienniku: ok. 328 s. Dodatkowy krótkotrwały incydent koordynatora 2026-12-08 13:20:06–13:20:08. Brak dowodu zaniku zasilania; timeout nie jest równoznaczny z OB.

W dostępnym dzienniku NetworkManager/kernel w oknie 08:35–08:55 brak zdarzeń utraty nośnej, resetu łącza enp196s0, blokady UFW związanej z NAS/3493 lub błędów CIFS/NFS. Rejestrowano inny ruch LAN także w czasie incydentu. Aktualne liczniki interfejsu RX/TX errors=0. Bezpośrednie próby GET VAR do NUT zwróciły poprawne OL, battery.charge=100, battery.runtime=4466 s, ups.load=10%, odpowiedzi poniżej 1 ms; połączenie TCP w próbach 0,5–2,5 ms. O 10:08:58 Gateway ok, RM IDLE, active=queued=0, bez blokad/recovery. Usługi UPS zachowały PID, nie ingerowano w ich działanie.

Wniosek: problem dotyczył wspólnej ścieżki QNAP/NUT lub łączności z NAS, a nie udokumentowanego błędu WebUI czy RM. Logi klienta nie rozróżniają timeoutu TCP connect od oczekiwania na odpowiedź NUT, a dzienniki QNAP nie są dostępne w tej diagnostyce; pierwotna przyczyna pozostaje nieustalona. Do dalszej RCA potrzebne zdarzenia QNAP z 08:40–08:50 (QuLog Center, log systemowy UPS, USB i sieci). Nie zmieniać timeoutów, polityki ochronnej, nie wymuszać odblokowania. P2.2 może zostać wznowiony po ponownym zdrowym preflight w ramach wcześniejszej zgody, ale nie wykonano go w tej sesji diagnostycznej.

Dowód: /srv/ai-data/platform/open-webui-native-v1/P2/p22-ups-diagnosis-20261209-100858.json — SHA256 abc496b63acabeb64d9c9fa887a6ad4a3df4c8e774727057b70d18cedd3a5f61.


### 9.8 P2.2 — wykonanie po recovery UPS i odbiór konfiguracji (2026-12-09)

Operator potwierdził kontynuację wcześniej zatwierdzonego P2.2. Ponowny preflight: dwie próby NUT OL, battery.charge=100, Gateway ok, RM IDLE, active=queued=0, bez blokad/recovery/maintenance, brak niedokończonych odpowiedzi WebUI w badanym oknie. Dodatkowa kontrola UPS i RM bezpośrednio przed zapisem i przed restartem. Nie obchodzono zabezpieczeń ani nie zmieniano UPS/RM.

W istniejącym EnvironmentFile /srv/ai-data/open-webui/config/service.env atomowo dodano wyłącznie ENABLE_ADMIN_CHAT_ACCESS=false, ENABLE_ADMIN_EXPORT=false, AUDIT_LOG_LEVEL=METADATA. Zachowano pozostałe bajty i prawa 0600; dowód rollbacku zawiera wyłącznie odwracalną zmianę i hashe, bez kopiowania sekretów. Zrestartowano wyłącznie open-webui.service użytkownika; health-ready po 8,31 s, PID 1538685 -> 1794104, wersja nadal 0.13.5. Gateway, oba routery llama.cpp, RADIO oraz oba procesy UPS zachowały PID i stan active. Sprawdzono rzeczywiste zmienne środowiskowe nowego procesu, konfigurację bazy przed/po (odczyt), P2.1 bez zmian, dwa granty group/read, MFA=false, signup=false, API keys=false, brak nowych Tools/Functions/połączeń narzędziowych. Model ID Qwen4 obu GPU i BGE-M3 nadal dostępne w Gateway.

Natywny /srv/ai-data/open-webui/data/audit.log z prawami 0600 w katalogu 0700. Dwie rzeczywiste sondy HTTP: POST /api/v1/auths/signout bez istniejących poświadczeń (200, bez wylogowania rzeczywistej sesji) oraz POST /api/v1/groups/id/00000000-0000-0000-0000-000000000000/users z nieprawidłowym tokenem (401, brak dostępu). Oba wpisy METADATA, request_object i response_object puste. Zachowano domyślną rotację 10 MB ZIP, bez dodatkowego schedulera. Brak jawnej retencji czasowej w zainstalowanym handlerze; domyślne wyłączenia ścieżek czatów/folderów pozostają. Dziennik audytowy nie jest pełnym rejestrem każdej operacji modelu. Metadane mogą zawierać dane identyfikacyjne użytkownika; nie udostępniać pracownikom. Nie przeprowadzano jeszcze funkcjonalnych testów uprawnień zalogowanych ról, prywatności cudzych rozmów, regresji P1/RAG i kontroli Stage K; te należą do P2.3. Brak potwierdzonego pokrycia nowych danych audytowych przez backup. Nie zmieniano MFA, retencji, kodu produktu ani systemu backupów.

Stan końcowy: P2.2 CONFIG_PASS, Open WebUI health true, UPS OL 100%, Gateway ok, RM IDLE bez aktywnych/zaległych zadań, blokad i recovery. Nie rozpoczęto P2.3 ani integracji P2.KS. PR #213 pozostaje otwarty.

Dowody w /srv/ai-data/platform/open-webui-native-v1/P2/:
- p22-rollback-20261209-102904.json — SHA256 d55a6df220b6755a89cb37f133901626ce90966995aa10d399ac130cfddea727;
- p22-result-20261209-102904.json — SHA256 6f01fa639b06d71b7f0a1ce0c37c785d69397b83c362902a69713aac7c27e748.


### 9.9 P2.3 — zatwierdzony odbiór, przygotowanie testów i audyt Stage K (2026-12-09)

Operator zatwierdził P2.3 oraz kontynuację uwierzytelnionych testów. Weryfikacja rzeczywistej instalacji 0.13.5 potwierdziła utrzymanie P2.1 i P2.2 po restarcie, grupę Warsztat z jednym user, dwa granty group/read, trzy zatwierdzone zmienne prywatności/audytu, MFA i klucze API wyłączone, UPS OL oraz Gateway/RM zdrowy i IDLE. Nie zmieniano produkcji, nie dodawano usług i nie wykonywano restartu.

Pakiet jednorazowy /srv/ai-data/platform/open-webui-native-v1/P2/p23-acceptance.py (0500), SHA256 c251f65811f20c873b6027665bd206b2a403b13867cac09c76356ec9345d8d12. SYNTAX_PASS, P23_PREFLIGHT_PASS, PDF_FIXTURE_PASS i dostępność zainstalowanych requests/socketio/pypdf. Operator uruchamia w swoim terminalu: /srv/ai-data/open-webui/venv/bin/python -I -B /srv/ai-data/platform/open-webui-native-v1/P2/p23-acceptance.py ; logowanie admin i istniejącego członka Warsztat w natywnym API, hasła nie są ujawniane ani zapisywane. Nie włączać API keys, nie generować sztucznego JWT, nie zapisywać bezpośrednio do bazy.

Zakres pakietu: faktyczne listy modeli i uprawnienia, odrzucanie nieprzydzielonych model_id, dostępu do admin API i tworzenia własnych modeli/narzędzi, izolacja syntetycznych prywatnych rozmów w obu kierunkach, globalny eksport administracyjny, share/import. Tymczasowe zwykłe konto bez grupy (unikalny losowy identyfikator/hasło, usuwane po próbie) sprawdza brak dostępu do modeli. Syntetyczne pliki administratora i pracownika, odczyt/retrieval własny i próby odmowy odczytu pliku i kolekcji admina pracownikowi, natywne indeksowanie testowego PDF, RAG i odpowiedź oparta na zawartości. Rzeczywiste uwierzytelnione sesje Socket.IO poprzez natywny endpoint, dwa równoległe testy calculate_timestamp (admin Radeon, user RTX), kontrola skorelowanych rekordów wywołań/rezultatów i odpowiedzi, worker Radeon z testowym PDF. Nie podawać realnych danych. Sprzątanie tylko własnych syntetycznych zasobów, odzyskanie identyfikatorów po utracie odpowiedzi, odwołanie sesji, porównanie konfiguracji i stan RM/BGE warm. Pakiet zatrzymuje próby GPU przy nieprawidłowym UPS/RM. Nie wykonywano jeszcze faktycznych uwierzytelnionych testów; check-only nie jest odbiorem.

W zainstalowanym kodzie wykryto dwa ograniczenia do potwierdzenia testem: GET /api/v1/chats/all eksportuje własne rozmowy zweryfikowanego user bez sprawdzenia chat.export (flaga może blokować tylko GUI); administrator nadal ma dostęp do plików innych użytkowników i ich kolekcji zgodnie z natywnym ACL mimo ENABLE_ADMIN_CHAT_ACCESS=false. Testy status-only na syntetycznych danych, nie odczytujemy rzeczywistych treści. Nie utożsamiać prywatności rozmów z pełną izolacją plików od administratora ani zakazu eksportu w GUI z granicą bezpieczeństwa API. Ewentualne potwierdzone ograniczenia wymagają jawnej decyzji operatora przy odbiorze, bez nowych adapterów.

Stage K: sprawdzono właściwe timery systemd użytkownika daily/weekly/monitor — active, ostatnie uruchomienia usług Result=success/ExecMainStatus=0. Manifesty Platform daily 20261209T013023Z (26 plików), weekly 20261208T173932Z (26 plików), szyfrowany manual secrets 20261208T162015Z (8 źródeł) COMPLETE, wszystkie SHA256 manifestów zgodne. Brak ścieżek Open WebUI/webui.db/audit.log w sprawdzonych manifestach i brak odniesień do nich w bieżącym kodzie deploy/stage-k. Nie potwierdzono odzyskiwania WebUI, jego konfiguracji, danych i dziennika audytowego; status COVERAGE_NOT_ESTABLISHED, nie PASS. Nie zmieniano zakresu Stage K ani nie wykonywano nowego backup/restore. Przed zamknięciem P2 rozstrzygnąć minimalne uzupełnienie istniejącego Stage K i bezpieczną obsługę sekretów/danych, bez nowego schedulera. Dowód /srv/ai-data/platform/open-webui-native-v1/P2/p23-stage-k-audit-20261209-112924.json — SHA256 94ad17e1b7f0bc1bfbf1489a87ee2a2ec115af96e234568fbc526a4d51ef56a0.

P2.3 otwarty; żadnych integracji domenowych ani merge PR #213.


### 9.10 P2.3 — pierwsza próba funkcjonalna i korekta klienta testowego (2026-12-09)

Operator wykonał p23-acceptance.py w legalnie uwierzytelnionych sesjach. Raport z 12:35:27: 34 testy PASS, 1 FAIL (ConnectionError w kliencie Socket.IO), 2 potwierdzone ograniczenia natywne. PASS: lista dwóch Qwen4 dla pracownika i admina, effective permissions, read-only modeli, odmowy admin API, tworzenia modeli/narzędzi (401), odmowy bezpośrednich prób trzech nieprzydzielonych model_id (400), konto poza Warsztatem bez modeli i odmowa bezpośredniego model_id, własne rozmowy, obustronna odmowa obcych prywatnych rozmów i listy rozmów pracownika dla admina (401), globalny eksport administracyjny (401), share (401), import (403), indeksowanie syntetycznych plików/PDF i retrieval właściciela, odmowa pliku/danych admina pracownikowi (404) i kolekcji wektorowej (403). Nie potwierdzono ponownie native tool execution i końcowej odpowiedzi opartej na PDF, ponieważ test przerwał się przed tymi zadaniami. Pozostałe modele Gateway nie były widoczne na liście modeli admina w tym teście; brak dowodu, że jest to zmiana względem poprzedniej konfiguracji połączenia, nie oznacza wyłączenia modeli w Gateway.

Potwierdzone ograniczenia: GET /api/v1/chats/all zwraca 200 na syntetycznym koncie bez grupy mimo chat.export=false (status-only; nie pobierano treści eksportu). Zatem zakaz eksportu własnych rozmów w UI nie jest blokadą API. Admin GET pliku pracownika zwraca 200 (wyłącznie syntetyczny plik, status-only). ENABLE_ADMIN_CHAT_ACCESS=false skutecznie izoluje testowane rozmowy, ale nie odcina natywnego dostępu admina do plików pracowników. Oba ograniczenia wymagają jawnej decyzji przy odbiorze; nie budować dodatkowej warstwy i nie zmieniać polityki bez zatwierdzenia.

Cleanup pierwszej próby PASS: usunięto trzy syntetyczne rozmowy, dwa pliki i tymczasowe konto poza grupą; odwołano trzy natywne sesje i wylogowano sesje signin, zero pozostałości według raportu. Niezależny odczyt bazy: 1 admin + 1 user, Warsztat z jednym user, dwa granty group/read i dwa modele, zero tools/functions/API keys, zero syntetycznych użytkowników, rozmów i plików. RM IDLE, active=queued=0, bez blokad/recovery, RTX DIRECT-BGE warm, Radeon bez rezydencji. WebUI health true. Konfiguracja niezmieniona.

Przyczyna techniczna przerwania: produkcyjny Socket.IO zezwala na transport websocket, nie polling (log Engine.IO Invalid transport, HTTP 400 przy próbie). Dodatkowo połączenie WebSocket przez loopback nie przechodzi istniejącej kontroli Origin (dopuszczony rzeczywisty adres HTTPS Tailscale). Nie zmieniać CORS, transportu serwera ani TLS. Zweryfikowano rzeczywisty transport WebSocket przez istniejący dopuszczony adres HTTPS Tailscale z domyślną weryfikacją certyfikatu: handshake PASS, /api/version 0.13.5. Przygotowano jedną korektę wyłącznie klienta testowego: /srv/ai-data/platform/open-webui-native-v1/P2/p23-retest-native.py (0500), SHA256 348eb6d269251281851b1d851a6dfc22734c8abf65db223bf832e542f1d41c3a. Wrapper weryfikuje hash pierwotnego pakietu i raportu, ponownie wykorzystuje jego funkcje logowania i cleanupu; APPPROVED HTTPS/WebSocket, P23_PREFLIGHT_PASS i PDF_FIXTURE_PASS w check-only. Powtórzyć tylko uwierzytelnione sesje, native function calling admin/Radeon i worker/RTX, syntetyczny PDF, retrieval/grounded answer worker/Radeon oraz cleanup; nie powtarzać zaliczonych testów ACL. Uruchomienie lokalne: /srv/ai-data/open-webui/venv/bin/python -I -B /srv/ai-data/platform/open-webui-native-v1/P2/p23-retest-native.py . Żadnej zmiany produkcyjnej ani nowej usługi.

Dowód pierwszej próby: /srv/ai-data/platform/open-webui-native-v1/P2/p23-result-20261209-123527.json — SHA256 1ceb7f32f5197feb5acabc11b5f1b7fc0f562f76976a178d5294552d07b3ca25. Stage K nadal COVERAGE_NOT_ESTABLISHED z 9.9. P2.3 otwarty, P2.KS wstrzymany, PR #213 bez merge.


### 9.11 P2.3 — powtórka natywnych rozmów i RAG (2026-12-09)

Operator wykonał p23-retest-native.py. Raport 12:44:19: 11/12 PASS, 1 FAIL. Zweryfikowany SHA256 zgodny z raportem operatora. PASS: rzeczywiste uwierzytelnione sesje WebSocket obu ról przez zatwierdzony origin HTTPS, lista modeli pracownika, native admin/Radeon (jedno builtin calculate_timestamp z weeks_ago=2 i days_ago=3, current=1796816539, calculated=1795347739, różnica 1468800 s), indeksowanie syntetycznego PDF i retrieval pracownika, końcowa grounded answer worker/Radeon z prawidłowym kodem kalibracji oraz source_count=1, równoległa aktywność dwóch GPU, cleanup i embedding/BGE warm. Poprzednie 34 PASS z 9.10 zachowują ważność, dwa ograniczenia natywne nadal otwarte.

P1_worker_rtx_native FAIL: raport zapisał call_count=0, bez potwierdzonego wykonania calculate_timestamp. Nie zachowano pełnej odpowiedzi i listy ewentualnych innych wywołań przed usunięciem syntetycznej rozmowy w cleanupie; nie ustalono jednoznacznej przyczyny. Odczyt kodu 0.13.5 potwierdził, że builtin time domyślnie nie zależy od roli/feature permission, oba rekordy modeli mają capabilities=null, params={}, brak override domyślnego modelu, tool permissions/search wyłączone. W dziennikach WebUI/Gateway 12:39–12:45 brak dopasowanych błędów payload, metadata, tool execution, model access, invalid transport, 5xx lub ERROR Gateway. To nie jest dowód, że model otrzymał konkretną listę narzędzi; nie klasyfikować przyczyny jako pewnej wady modelu/kwantyzacji ani ACL. Kolejna, ostatnia ograniczona powtórka: istniejący pracownik zalogowany przez natywny WWW/PWA, tylko Qwen4 RTX, pojedynczy jednoznaczny prompt z argumentami JSON, zachować rozmowę do niezależnego odczytu struktury call/output i odpowiedzi. Bez kolejnego pakietu, bez powtarzania zaliczonych testów i bez zmian produkcyjnych. Jeżeli FAIL, wykonać celowaną analizę zapisanej odpowiedzi i rozstrzygnąć przyczynę przed dalszymi zmianami.

Cleanup niezależnie potwierdzony: brak syntetycznych użytkowników, rozmów i plików, role 1 admin/1 user, dwa granty read, RM IDLE bez zadań/blokad/recovery, RTX DIRECT-BGE warm, WebUI health true. Raport potwierdza odwołanie obu sesji i wylogowanie. Nie zmieniano uprawnień, konfiguracji modeli, CORS ani RM. P2.3 nadal otwarty, także z powodu rozstrzygnięcia Stage K i dwóch ograniczeń z 9.10. Dowód /srv/ai-data/platform/open-webui-native-v1/P2/p23-result-20261209-124419.json — SHA256 24b07fe42fd2e7dd395b273bb11f8aacc81e3d4a71cc89fc11761e599e0ee954.


### 9.12 P2.3 — końcowa ograniczona powtórka WWW pracownik/RTX (2026-12-09)

Operator wykonał jeden test na istniejącym koncie pracownika Warsztatu przez natywną przeglądarkę WWW, z wybranym Qwen4 RTX i dokładnie ustalonym promptem JSON. Niezależny odczyt wyłącznie pasującej syntetycznej rozmowy z bazy read-only potwierdził unikalny prompt, jedną odpowiedź modelu qwen4:35b-a3b-ud-iq2-xs-rtx-32k, done=1, brak error, jedno strukturalne function_call i jedno skorelowane function_call_output, oba completed. tool_id=builtin:calculate_timestamp; arguments={"weeks_ago":2,"days_ago":3}; current_timestamp=1796819205, calculated_timestamp=1795350405, różnica 1468800 s. Odpowiedź użytkowa poprawnie podała obie wartości i różnicę. PASS. Nie zmieniano ACL, runtime, konfiguracji modeli, CORS ani kodu WebUI. Poprzedni FAIL call_count=0 pozostaje w historii (nie ustalono jednoznacznej przyczyny); pojedynczy PASS dowodzi działania natywnej funkcji w praktyce, nie gwarantuje deterministycznego wywołania przy każdym poleceniu. Nie wykonywać dalszych powtórek tego samego scenariusza.

Rozmowę WWW pozostawiono na koncie pracownika do wglądu zgodnie z ustaleniem. Kontrola ról i brak syntetycznych kont/plików PASS. Po WWW RTX utrzymywał Qwen4 warm; w ramach zaakceptowanego cleanupu, po sprawdzeniu UPS OL oraz RM IDLE bez blokad/recovery/maintenance, wykonano jedno istniejące /v1/embeddings BGE-M3 (1024 wymiarów), potwierdzono DIRECT-BGE warm i końcowy RM IDLE, active=queued=0, brak blokad/recovery. Żadnego restartu ani obejścia UPS.

Dowody: /srv/ai-data/platform/open-webui-native-v1/P2/p23-worker-rtx-www-20261209-132810.json — SHA256 ab70defcd3dc7de72c8cbf25429083255cf61723f4c785c5e46124b91da30e22; p23-www-cleanup-20261209-132847.json — SHA256 511f5b395d5b6e1383f875f9d6c957bdf0467b84d3a942a3eca0a370acc30636.

Odbiór funkcjonalny testowanych ACL, prywatności rozmów, RAG, native function calling obu ról/GPU i RM/cleanup zakończony PASS po udokumentowanych powtórkach. P2.3 nie zamknięty formalnie: (1) jawna akceptacja ograniczeń natywnych z 9.10 — admin może czytać pliki pracowników, a blokada eksportu własnych rozmów dotyczy GUI, nie API; (2) rozstrzygnięcie pokrycia Open WebUI przez istniejący Stage K (COVERAGE_NOT_ESTABLISHED z 9.9). Nie utożsamiać odbioru funkcjonalnego z pełnym odbiorem bezpieczeństwa lub backup/restore. Proponowany następny pakiet: minimalny audyt i uzupełnienie zakresu Stage K dla WebUI z istniejącymi mechanizmami, bez nowego schedulera i bez plaintext sekretów; odrębna akceptacja operatora przed zmianą backupu. P2.KS wstrzymany, PR #213 bez merge.


### 9.13 P2 — rozszerzenie istniejącego Stage K o Open WebUI (2026-12-09)

Operator zatwierdził rozszerzenie i walidację odzyskiwania. Zastano aktywny Stage K z K3 i K5, daily/weekly/monitor jako istniejące user-systemd timery; brak WebUI w poprzednich manifestach. Bieżące pliki k3_domains.py, k5_run.py, README.md i k3_recipients.py zgodne z main 500eb277e3d761bd4c8d8cbe677215a3c79088eb mimo historycznego dirty checkoutu (nie resetowano ani nie nadpisywano pozostałych prac). Zachowano politykę age/YubiKey, publiczny zaakceptowany recipient, bez klucza prywatnego na serwerze/NAS.

Rozszerzenie w dotychczasowym K3 Platform snapshot: osobny zaszyfrowany open-webui.tar.gz.age + publiczny open-webui-recipients.txt, PlatformConfig manifest schema 2 z hashami i statusem WebUI. Stare schema 1 pozostają obsługiwane. Ten sam k5_run i retencja 30 daily/12 weekly (manual nietknięte), zero nowych usług/timerów/schedulerów. Legacy secrets automation nadal DEFERRED; osobny zakres WebUI jest szyfrowany automatycznie publicznym recipientem. Nie zapisywać WebUI w plaintext config.tar.gz. Zakres: SQLite webui.db i Chroma (online backup, WAL uwzględniony, bez kopiowania aktywnych WAL/SHM jako osobnych artefaktów), trwałe uploads/vector_db, audit.log i ZIP rotacji, service.env, .webui_secret_key, aktywny context-gauge-v2 z frontendem, jednostka i drop-iny, wykaz wersji pakietów. Cache, venv, nieaktywne overlay i stare kopie konfiguracyjne wyłączone; runtime odtwarzany z zapisanych wersji. Snapshot odczytowy z kontrolą fingerprint plików i PRAGMA data_version obu SQLite, powtórka przy dryfie, fail closed. Prywatne tmpfs 0700, tar/gzip bez plaintextowego pliku archiwum, strumień do age; tmpfs może korzystać ze swap, nie twierdzić, że stanowi ochronę przed administratorem hosta. Bez jawnych danych WebUI na NAS; bez przechowywania kluczy prywatnych. Sprawdzenie przed szyfrowaniem: hashe wszystkich plików, integralność obu SQLite, powiązania uploadów i kolekcji, natywne odtworzenie i query Chroma na kopii lokalnej (istniejące embeddingi, brak inferencji). Szyfrogram weryfikowany po publikacji; tygodniowy automatyczny restore jawnych domen nie jest decrypt WebUI, co jest jawnie raportowane.

Implementacja na osobnej gałęzi feat/stage-k-open-webui-20261209, commit 32ab14c70949ba0bf5141d16d6dd76f3a449186d, PR #214 https://github.com/autoklinika/AI-server/pull/214 (bez merge). Testy Stage K 47 PASS w istniejącym środowisku pytest; test szyfrowanie/decrypt strumieniowy na wyłącznie syntetycznym payloadzie i jednorazowym software test key w tmpfs PASS, klucz testowy usunięty. Dane rzeczywiste szyfrowane WYŁĄCZNIE do istniejącej zaakceptowanej polityki YubiKey. Wdrożenie czterech zatwierdzonych plików w aktywnym checkout Stage K pod istniejącym flock; hash i rollback zachowane. Nie zmieniano pozostałego dirty worktree, usług, timerów, RM, UPS, ACL, kodu Open WebUI.

Rzeczywisty K3 manual backup i niezależna weryfikacja wszystkich trzech manifestów: PASS, backup_id 20261209T124643Z. WebUI 0.13.5, Chroma 1.5.9, 8149 plików, 596564144 bajtów źródłowych, 302394362 bajty szyfrogramu, SHA256 2b660261173d8da576c02338984a800400073f89baf7d9867566cfde806e0ff5. SQLite integrity_check obu ok; 17 chat/104 chat_message, 1 admin i 1 user, 1 grupa i członek, 2 modele/2 granty, 5 uploadów (4 indeksowane), 8 kolekcji/2314 wektorów, native query 8/8; ustawienia ENABLE_ADMIN_CHAT_ACCESS=false, ENABLE_ADMIN_EXPORT=false, AUDIT_LOG_LEVEL=METADATA zachowane. Snapshot zawiera wyłącznie config.tar.gz dotychczasowych jawnych konfiguracji, publiczny recipient i zaszyfrowane WebUI. Prawa plików NAS 0600, staging tmpfs usunięty. Istniejące timery daily/weekly/monitor active/enabled, ExecStart wskazuje wdrożony k5_run.py; pierwszy przyszły cykl automatyczny jeszcze nieobserwowany. Open WebUI health true, RM ok/IDLE bez zadań/blokad. Brak restartu. Evidence /srv/ai-data/platform/open-webui-native-v1/P2/stage-k-webui-deployment-20261209-134643.json SHA256 87bbd696a804d2fd9808730cf76758eb7a8c7970738f20c2d753143df06a90b5. Rollback źródeł z raportu.

Rzeczywisty decrypt/restore walidacja szyfrogramu pozostaje do wykonania: YubiKey niepodłączony w momencie kontroli. Nie obchodzić sprzętowej ochrony, nie zmieniać polityki recipientów, nie generować nowego klucza ani nie używać software recipienta dla danych produkcyjnych. Operator podłącza istniejący zaakceptowany YubiKey i wykonuje w lokalnym terminalu:
```bash
python3 /home/harrypotter/AI-server/deploy/stage-k/k3_openwebui.py /mnt/AI_Platform/Platform/manifests/manual/20261209T124643Z --yubikey
```
Skrypt odczytuje istniejącą identity stub slotu 1, używa age-plugin-yubikey i PIN wpisywanego lokalnie, strumieniowo odszyfrowuje faktyczny szyfrogram NAS do prywatnego tmpfs, weryfikuje uwierzytelnienie szyfrogramu i wewnętrzny spis/hash, integralność SQLite, role/ACL/załączniki, native query Chroma na odtworzonej kopii oraz zgodność z walidacją przed szyfrowaniem. Nie uruchamia ani nie nadpisuje produkcji. Usuwa odtworzone plaintext i tymczasową identity po próbie, pozostawia raport i PASS w istniejącym k3-restore-validation. Pełny host rebuild nie był wykonywany. Stan BACKUP_PASS_EXTERNAL_DECRYPT_PENDING. Do zamknięcia P2 pozostały odbiór tego decrypt oraz akceptacja ograniczeń natywnych (9.10). P2.KS wstrzymany; PR #213 i #214 bez merge.


### 9.14 P2 — rzeczywisty hardware decrypt/restore i niezależny odbiór Stage K WebUI (2026-12-09)

Operator wykonał zatwierdzoną próbę z istniejącym fizycznym YubiKey, bez generowania nowej identity lub zmiany recipient policy. Backup_id 20261209T124643Z; external_decrypt_completed=true; ciphertext_verified=true; status=PASS. ChatGPT niezależnie odczytał dowód z serwera, ponownie sprawdził SHA-256 manifestu i rzeczywistego szyfrogramu na GlobalNAS, porównał restored ze source_validation w manifeście: identyczne. Odtworzono i zweryfikowano 8149 plików (596564144 B), integralność SQLite webui.db i chroma.sqlite3 (ok), 17 rozmów/104 wiadomości, 1 admin i 1 user, Warsztat (1 grupa/1 członek), 2 modele/2 granty, 5 uploadów (4 indeksowane), 8 kolekcji/2314 wektorów, native query 8/8. Zachowane wersje WebUI 0.13.5 i Chroma 1.5.9, trzy flagi prywatności/audytu: false/false/METADATA. Nie uruchamiano produkcji z testowej kopii i nie nadpisywano żadnych danych. production_modified=false; temporary_plaintext_removed=true; niezależna kontrola: zero katalogów stage-k-webui-* w /dev/shm, w evidence tylko PASS, result.json, source-backup.txt. YubiKey obecny po próbie; polecono operatorowi odłączenie zgodnie z polityką. Brak zapisu PIN-u i prywatnego klucza.

Dowód: /srv/ai-data/backups/stage-k/k3-restore-validation/20261209T124643Z-webui-20261209T130047Z-1831338/result.json — SHA256 ecef46a8eb0573e56ea32dff13727041a2a3327c2691351b89ebf58ceffb178a. Manifest SHA256 235fb0b42d10ecf6cba15fe322222252e85103b89329f4f982675bbb3d96dd77; szyfrogram SHA256 2b660261173d8da576c02338984a800400073f89baf7d9867566cfde806e0ff5. Open WebUI health true; Gateway ok; RM IDLE, active=queued=0, bez blokad/recovery; role i granty produkcyjne bez zmian. Timery daily/weekly/monitor aktywne. PR #214, commit 32ab14c70949ba0bf5141d16d6dd76f3a449186d: GitHub Actions AI Platform CI completed/success. PR bez merge, wymaga odrębnej akceptacji. Stage K WebUI BACKUP/RESTORE PASS (rzeczywisty szyfrogram, walidacja odzyskanych danych i native Chroma, nie pełny rebuild hosta ani uruchomienie drugiej instancji WebUI). Pierwszy cykl automatyczny z nowym zakresem pozostaje do obserwacji w istniejącym harmonogramie; nie należy przedstawiać go jako już wykonanego. Nie wprowadzano dodatkowych zmian w tej sesji odbiorowej.

Do formalnego zamknięcia P2 pozostała jawna decyzja operatora co do ograniczeń natywnych z 9.10: (1) admin nadal może odczytywać pliki pracownika; blokada cudzych prywatnych rozmów działa, (2) chat.export=false blokuje funkcję GUI, ale nie endpoint eksportu własnych rozmów. Wcześniejszy FAIL pojedynczego wywołania RTX pozostaje udokumentowany, WWW retest PASS; nie gwarantować deterministycznego tool calling. P2.KS pozostaje wstrzymany, PR #213 i #214 bez merge. Nie wdrażać nowych mechanizmów uprawnień bez zgody.


### 9.15 P2 — końcowa decyzja operatora i formalne zamknięcie (2026-12-09)

Operator: „Akceptuję oba ograniczenia natywne Open WebUI. Zamknij P2 i przygotuj kolejny etap ROADMAP.” Akceptacja dotyczy dokładnie dwóch ustaleń z 9.10: (1) administrator ma nadal natywny dostęp do plików innych użytkowników; dostęp do ich prywatnych rozmów i globalny eksport administracyjny są wyłączone i zweryfikowane, (2) chat.export=false ogranicza GUI, ale nie blokuje odczytu/eksportu własnych rozmów przez GET /api/v1/chats/all. Nie rozszerzać tej akceptacji na nieograniczony dostęp pracowników do wiedzy domenowej, danych ERS, administracji, kluczy lub mutacji. Nie budować dodatkowej warstwy dla tych dwóch zaakceptowanych ograniczeń.

P2 CLOSED/PASS: P2.0 audyt, P2.1 RBAC/grupa Warsztat, P2.2 ustawienia prywatności/audyt METADATA, P2.3 faktyczne testy obu ról, negatywne testy API i konta poza grupą, RAG/native function calling/RM/cleanup z udokumentowanymi powtórkami, Stage K rzeczywisty backup + hardware decrypt/restore oraz CI PASS. Dowody i ograniczenia zachowano w 9.5–9.14. Native tool calling nie jest deterministyczny; pojedynczy wcześniejszy FAIL RTX pozostaje w historii, ostatni rzeczywisty WWW retest PASS. Stage K: backup/odtworzenie danych i Chroma PASS, nie pełny rebuild hosta; pierwszy automatyczny cykl rozszerzonego zakresu do obserwacji w istniejącym harmonogramie. Kontrola odczytowa przy zamknięciu: Open WebUI 0.13.5, Gateway ok, RM IDLE active=queued=0, bez blokad/recovery, hashe wdrożonych k3_openwebui.py/k3_domains.py/k5_run.py zgodne z 9.13. Nie zmieniano produkcji. PR #213 i #214 pozostają otwarte, bez merge do osobnej decyzji operatora. Formalne zamknięcie P2 nie oznacza odebrania kolejnych usług ani całościowego P10.

## 10. P2.KS — Knowledge Service, KS-1 (plan do zatwierdzenia)

Cel: model wybrany w Open WebUI wyszukuje istniejącą firmową wiedzę techniczną w Knowledge Service, odczytuje zwrócone fragmenty i tworzy odpowiedź z rzeczywistymi źródłami. Wiedza, dokumenty, indeks Qdrant, retrieval i reranking pozostają własnością Knowledge Service; Open WebUI jest klientem, a nie drugą bazą lub drugim silnikiem RAG. RAG lokalnych załączników pozostaje bez zmian. Nie dodawać usług, adapterów, proxy, MCP tylko dla wygody, nowych schedulerów ani odrębnych instancji modeli; nie kopiować ani reindeksować Knowledge Service. Native Function Calling pozostaje domyślny.

### 10.1 Potwierdzone mechanizmy i granica bezpieczeństwa

Odczyt aktualnego schematu na działającym Gateway http://127.0.0.1:11435/api/v1/openapi.json: OpenAPI 3.1.0, servers=[{"url":"/api/v1"}], ścieżki względne /knowledge/..., brak components.securitySchemes i globalnego security. Preferowany jedyny początkowy tool: POST /api/v1/knowledge/search, operationId knowledge_search_knowledge_search_post. Body: query wymagane, mode exact/keyword/semantic/hybrid/auto, namespaces, source_types, filters, limit 1–50, rerank. Odpowiedź rzeczywista zawiera request_id/envelope, mode, backend, duration_ms, results: result_id, text, score, source.type/uri/title, metadane m.in. document_id/version_id/chunk_id/page/section. Nie zakładać, że URI jest klikalnym URL dla pracownika; nie tworzyć wymyślonych linków, weryfikować provenance i prawidłowe oznaczenie źródła.

Na podstawie kodu zainstalowanego Open WebUI 0.13.5 (utils/tools.py): native OpenAPI tool server, has_connection_access, function_name_filter_list oraz serwerowe wykonanie execute_tool_server są dostępne. Oficjalna dokumentacja: https://docs.openwebui.com/features/extensibility/plugin/tools/openapi-servers/open-webui/ i https://docs.openwebui.com/features/extensibility/plugin/tools/openapi-servers/faq/ . Aktualna dokumentacja wspiera integrację istniejącego HTTP API; faktyczne zachowanie wersji 0.13.5 pozostaje do odbioru. Zwrócić uwagę na poprawne połączenie bazowego URL i servers, żeby nie zgubić lub nie powielić /api/v1, oraz na schemat zagnieżdżonych argumentów.

Istniejąca granica Platform API (src/ai_bridge/platform/api.py LocalServicePolicy): przy skonfigurowanym tokenie autoryzacja service-wide, w przeciwnym razie bezpośrednie loopback; actor_id i forwarded headers nie są dowodem uprawnień. knowledge_query przekazuje namespaces/source_types/filters z żądania do KnowledgeQuery, a nie ustala zakresu wg uprawnionego principal. Bezpośrednie pobranie dokumentu przez document_id również korzysta z istniejącej ogólnej polityki. Natywny filtr operacji i grant w WebUI to warstwa ograniczania narzędzi, nie serwerowe wymuszenie namespace/endpoint ACL. Nie wystawiać pełnego szerokiego połączenia pracownikom i nie przekazywać im szerokiego tokenu. Konkretny zakres udostępnianej wiedzy i sposób egzekwowania po stronie istniejącego API muszą zostać ustalone przed grantem Warsztat; nie zmieniać polityki globalnych klientów bez zatwierdzenia. W tej sesji odczytano jedynie schemat i źródło, nie uruchamiano search ani połączeń narzędziowych.

### 10.2 Etapy wykonawcze i bramki

| Pakiet | Zakres | Warunek odbioru |
|---|---|---|
| P2.KS.0 | Odczytowy audyt kontraktu i dostępności: routing, rzeczywiste namespacy/source_types i ich przeznaczenie (bez ujawniania treści poufnych), auth, istniejący RM/embedding/rerank, schemat odpowiedzi, możliwość bezpiecznego ograniczenia narzędzia. Przedstawić operatorowi konkretny dopuszczony zakres i minimalną konfigurację. | PLAN/PREFLIGHT PASS; ewentualna luka autoryzacji udokumentowana, bez wdrożenia. |
| P2.KS.1 | Po osobnej akceptacji bezpieczny test administratora (bez grantu Warsztat) przez natywne admin-managed OpenAPI; tylko istniejący operationId search na loopback z prawidłowym base path. Jeżeli nie da się ograniczyć ekspozycji w ramach obecnego kontraktu, STOP zamiast pełnego połączenia. Wyłącznie rzeczywiste dozwolone zapytania odczytowe. | Jedno poprawne wykonanie i odpowiedź oparta na zwróconych fragmentach, poprawne źródła, odmowa/komunikat przy braku danych, brak błędów routingu; test obu GPU i RM. |
| P2.KS.2 | Rozstrzygnąć i odebrać minimalną autoryzację zakresu wiedzy i operacji po stronie istniejącego API, jeśli audyt potwierdzi brak właściwej granicy. Preferować istniejące mechanizmy; jeżeli wymagany kod, osobny plan/zgoda operatora i uzgodniony workflow Codex, bez nowej usługi. | Serwer wymusza zakres, odrzuca niedozwolone operacje/namespaces i próby rozszerzenia zakresu; regresje dotychczasowych klientów. |
| P2.KS.3 | Dopiero po PASS powyższego, natywny grant read grupie Warsztat i rzeczywisty odbiór pracownika; bez grantu wszystkim, bez własnych narzędzi Python. | Zalogowany admin i pracownik: właściwe wyniki/źródła, użytkownik bez grantu odmowa, bezpośrednie API próby poza zakresem odmowa; zero niedozwolonych operacji i ujawnień sekretów. |
| P2.KS.4 | Zbiorczy odbiór, dokumentacja, backup/restore konfiguracji połączenia (sekrety tylko szyfrowane), cleanup, rollback, CI/GH. | Native/P1, RAG załączników, kolejki per GPU, BGE-M3, UPS, wyłączność Vision i stan produkcji bez regresji; test aktualnej wiedzy po późniejszym zatwierdzonym imporcie bez reindeksowania w WebUI. |

W pierwszej wersji nie udostępniać /knowledge/ask (generuje osobną odpowiedź, ryzyko niepotrzebnej drugiej inferencji przez RM), /knowledge/history, /knowledge/history/{history_id}, bezpośredniego original/content ani wszystkich endpointów Platform API. Szczegóły dokumentu/provenance rozważyć dopiero po odebraniu autoryzacji dokumentu, namespace oraz sposobu prezentacji źródeł. Bez wpisów do ERS, ingestion, mutacji, GPU lease, terminala, web search lub przekazywania firmowych danych do zewnętrznego API. Nie uruchamiać modeli czy integracji przed zatwierdzeniem pakietu.

### 10.3 Następna decyzja operatora

P2.KS.0 — zatwierdzenie odczytowego audytu i przygotowania konkretnej minimalnej konfiguracji Knowledge Service. Bez restartu, zapisu konfiguracji WebUI/API, grantu Warsztat i udostępniania narzędzia. P2.KS.1–4 osobno po wyniku poprzedniej bramki. Użytkownik otrzymuje krótkie wyjaśnienia funkcji, a po akceptacji konfigurację wykonuje ChatGPT w ramach uzgodnionego workflow.


### 10.4 P2.KS.0 — audyt i minimalna konfiguracja native OpenAPI (2026-12-09)

Operator zatwierdził odczytowy audyt i przygotowanie konfiguracji. Zweryfikowano działający WebUI 0.13.5, Gateway/RM ok IDLE, active=queued=0, bez blokad/recovery, RTX DIRECT-BGE warm, UPS OL. Brak połączeń tool_server.connections i machines.connections, dwa dotychczasowe model grants. Nie modyfikowano konfiguracji produkcyjnej, nie rejestrowano konektora, nie wykonywano search ani inferencji. Odczyt kodu zainstalowanego wydania oraz oficjalnej dokumentacji OpenAPI (linki w 10.1).

Qdrant: knowledge_dense_bge_m3_1024_v1 GREEN, 18321 punktów, named dense size=1024, Cosine, 8 segmentów, payload indexes domain/namespace/source_type/source_id/document_id/version_id/chunk_profile. Dokładne facety metadanych (bez treści dokumentów): domena ecu-repair=18321. Namespace automotive-electronics=14669: vendor-datasheet=8937, documentation=5499, vendor-application-note=228, vendor-reference-design=5. Namespace ecu-repair=3652: documentation=3038, github=614. To liczby indeksowanych fragmentów, nie liczba dokumentów ani potwierdzona klasyfikacja poufności. PostgreSQL canonical sources/documents zawiera acl_policy_id, ale sprawdzone ścieżki lexical i dense filtrują domain, opcjonalne namespaces/source_types i filtry zapytania bez dowodu egzekwowania ACL principal. Bezpośredni lokalny peer PostgreSQL niedostępny dla bieżącego użytkownika; nie odczytywano sekretów ani nie obchodzono uwierzytelnienia, brak potwierdzenia faktycznych wartości acl_policy_id i klasyfikacji całej bazy. Dla P2.KS.1 proponowany pilotaż admin-only: automotive-electronics, wyłącznie trzy kategorie producentów (9170 punktów). Pozostałe źródła i namespace ecu-repair wymagają klasyfikacji/akceptacji przed grantem pracownikom.

Runtime KnowledgeRuntime używa istniejącego native-BGE acceptance gate, embedding adaptera przez Gateway/RM, Qdrant + canonical lexical/composite oraz TechnicalEvidenceReranker (technical-evidence-v2); brak dodatkowej inferencji LLM w search. Nazwa historycznego adaptera OllamaEmbeddingAdapter nie oznacza uruchomienia Ollamy; runtime korzysta z istniejącego gateway_url. Nie zmieniać runtime ani indeksów.

WAŻNE: Context.domain domyślnie shared w bieżącym API, podczas gdy wszystkie punkty domeny ecu-repair. Jawnie przekazać context.domain=ecu-repair i oddzielnie namespaces=["automotive-electronics"]. Model nie może zakładać, że namespace jest domeną. Actual endpoint POST http://127.0.0.1:11435/api/v1/knowledge/search, operationId knowledge_search_knowledge_search_post. Spec live /api/v1/openapi.json ma względne paths /knowledge/search i servers /api/v1. Zainstalowany execute_tool_server buduje URL z connection.url + route_path, nie dolicza servers; poprawny base URL http://127.0.0.1:11435/api/v1.

Minimalny konektor do P2.KS.1: typ openapi, spec_type=json (natywny inline JSON, zawężony z istniejącego schematu, tylko prawdziwy POST /knowledge/search i istniejące operationId); id knowledge-service-pilot, nazwa Knowledge Service - pilot, base URL jak powyżej, auth_type=none (tylko istniejący lokalny loopback, nie nowa polityka API), forward_cookies=false, headers={}, key="", config.enable=true, config.access_grants=[] (native admin-only), function_name_filter_list=knowledge_search_knowledge_search_post. Żadnego automatycznego przypięcia do modeli, admin wybiera pojedyncze narzędzie w rozmowie. Body udostępnione modelowi: query, context z wymaganym domain=ecu-repair, namespaces z automotive-electronics, source_types (vendor-datasheet/vendor-application-note/vendor-reference-design), mode=hybrid, limit 1–8 (przykład 5), rerank pozostaje true z fabrycznego kontraktu. To ograniczenia schematu dla modelu, NIE serwerowe ACL; model/klient może przekazać inne parametry, serwer ma własne szersze kontrakty. Brak ask/history/documents/original/content, mutacji, GPU lease, terminala, nowych modeli, skryptów Python Tools/Functions. Native Config API POST /api/v1/configs/tool_servers tylko prawdziwa sesja admin, bez API key i bez zapisów SQLite.

Istotny nowy precondition: działający proces ma ENABLE_PLUGINS=false i ENABLE_TOOL_SERVERS=false. Kod env.py 0.13.5: master ENABLE_PLUGINS jest obowiązkowy dla ENABLE_TOOL_SERVERS, ENABLE_TOOLS, ENABLE_FUNCTIONS. Minimalna propozycja env: ENABLE_PLUGINS=true, ENABLE_TOOL_SERVERS=true, ENABLE_TOOLS=false, ENABLE_FUNCTIONS=false. Zachować ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS=false, brak forward user info headers (default false), community sharing off, brak zmian API keys/signup/MFA/CORS/ACL pozostałych funkcji. Potrzebny osobno zatwierdzony restart tylko Open WebUI, preflight UPS/RM i rollback env/connection jak P2.2. Globalny switch tool servers włącza również możliwość osobistych konektorów OpenAPI/MCP przez istniejący Tether u użytkowników z odpowiednio sparowanym urządzeniem; nie znaleziono odrębnego przełącznika tego mechanizmu w wersji 0.13.5. Publiczny tether flag już true przy obecnym wyłączeniu tool servers. Nie stwierdzono żadnego połączenia machines, ale aktywne osobiste urządzenia są ephemeral i nie zostały potwierdzone. Nie konfigurować Tether/terminala; przed aktywacją rozstrzygnąć jawnie ten dodatkowy skutek przełącznika i sprawdzić dostęp zwykłego użytkownika. Jeśli ograniczenie jest nieakceptowalne, STOP bez zmian zamiast zakładać izolację na podstawie GUI.

Wykonano na dokładnych wyodrębnionych funkcjach zainstalowanego utils/tools.py i pydantic ToolServerConnection/ToolServersConfigForm (bez importowania/uruchamiania drugiej instancji WebUI): natywna walidacja formy z spec_type=json PASS, inline JSON import PASS, pojedyncza specyfikacja narzędzia PASS, resolve_schema z context i tablicami PASS, execute_tool_server z mock transport potwierdził dokładny URL i JSON body oraz brak cookies/redirects. Mock nie jest live tool execution. Na podstawie utils/access_control oraz utils/tools, routers/tools potwierdzono sprawdzanie has_connection_access i function_name_filter_list przy liście oraz wykonaniu. Faktyczne negatywne testy ról dopiero w P2.KS.1.

Cytowania: zainstalowany CITATION_TOOL_NAMES nie zawiera knowledge_search_knowledge_search_post (lista ograniczona do kilku builtinów). JSON wyniku zewnętrznego OpenAPI jest przekazywany modelowi, z metadanymi źródła. Nie obiecywać fabrycznego panelu klikalnych cytowań dla tego endpointu. Początkowo odpowiedź ma jawnie podać tytuł, URI/identyfikator i page/section, jeśli zwrócone, i odmówić zgadywania. Potwierdzić zgodność źródeł z rzeczywistym tool output. Nie włączać dodatkowego adaptera tylko dla prezentacji cytowań.

Dowody: /srv/ai-data/platform/open-webui-native-v1/P2.KS/p2ks0-audit-20261209-141440.json SHA256 5a15da7d099065505e5a71bfe9c210fbf5e4c39f177138c6124eda1c61fe03e7; p2ks0-native-draft-20261209-141440.json SHA256 243c9a9cc311c95d9c52eb2e6b11cb4fb3cbf6e613c295b16c75848d5cbb5fe6. Draft nieaktywny, bez sekretów. P2.KS.0 AUDIT_PASS_PLAN_READY.

P2.KS.1 proponowane do odrębnej akceptacji: minimalna aktywacja powyższych czterech env (z uwzględnieniem ujawnionego Tether side effect), restart tylko WebUI, native admin-only konektor i rzeczywiste odczytowe testy (po poprawnym preflight), weryfikacja worker/no-grant i brak innych połączeń/narzędzi. Bez udostępniania Warsztat. Przed P2.KS.3 konieczny P2.KS.2: osobna decyzja po audycie minimalnej autoryzacji po stronie istniejącego Platform API, np. dedykowany ograniczony credential dla search z serwerową kontrolą domeny, namespace, kategorii źródła i limitów, odrzucanie innych operacji; nie wystarcza inline schema ani actor_id. Zachować dotychczasowych klientów i nie zmieniać polityki legacy bez zatwierdzenia; nie tworzyć nowego serwera. Żaden etap wdrożeniowy P2.KS.1–4 nie został uruchomiony.


### 10.5 P2.KS.1 — zatwierdzenie, aktywacja i przygotowany odbiór admin-only (2026-12-09)

Operator zatwierdził minimalną aktywację OpenAPI, ujawniony Tether side effect i restart wyłącznie Open WebUI oraz wykonanie integracji i testów administratora bez udostępniania pracownikom. Preflight: UPS OL, Gateway ok/RM IDLE active=queued=0, bez blokad/recovery/maintenance, brak niedokończonych odpowiedzi WebUI, aktualny draft 10.4 i jego SHA256 zgodne, brak istniejących połączeń/narzędzi/Functions/API keys; P2 flagi i granty bez zmian.

W istniejącym prywatnym service.env zmieniono wyłącznie ENABLE_PLUGINS=false -> true, ENABLE_TOOL_SERVERS=false -> true, dodano ENABLE_TOOLS=false i ENABLE_FUNCTIONS=false. Zachowano ENABLE_PIP_INSTALL_FRONTMATTER_REQUIREMENTS=false, ENABLE_ADMIN_CHAT_ACCESS=false, ENABLE_ADMIN_EXPORT=false, AUDIT_LOG_LEVEL=METADATA, brak forwarding user info, wszystkie pozostałe ustawienia i prawa 0600. Reversible delta zapisany bez jawnej kopii sekretów. Restart wyłącznie open-webui.service użytkownika: 8,35 s, PID 1836175, wersja 0.13.5 health true. Core Gateway/llama.cpp/RADIO/UPS PID i stan bez zmian. Porównanie całej badanej konfiguracji/ACL przed i po identyczne. RM końcowy zdrowy IDLE. Nie konfigurowano Tether/terminala. Stan ACTIVATION_PASS_CONNECTION_PENDING; konektor NIE został jeszcze zapisany, zero grants narzędziowych. Dowód /srv/ai-data/platform/open-webui-native-v1/P2.KS/p2ks1-activation-20261209-142153.json SHA256 7b3380866dc45b21cc9565aafb9af6df498b19825be3c9d9dbce4e3cc87a47fe; odwracalny delta w pliku p2ks1-env-rollback-20261209-142153.json.

Rzeczywisty bezpośredni odczyt POST /api/v1/knowledge/search z zatwierdzonym pilotowym body (query=TJA1051 technical documentation, context.domain=ecu-repair, namespaces=[automotive-electronics], trzy kategorie producentów, hybrid, limit=5, domyślny rerank) przeszedł HTTP 200 w 4,582 s, backend knowledge-primary, pięć trafnych fragmentów vendor-datasheet High-speed CAN transceiver (document_id kdoc_7b45f023f9ec3c8dd7114f5e05959e68, strony 1,5,22,3,13, odrębne chunk_id, metadata i digest tekstu). Wszystkie pięć trafień zawiera TJA1051 w źródle lub fragmencie. Zapisano jedynie metadane, sumy, długości, bez treści dokumentu. Jest to DIRECT_SEARCH_PASS, nie dowód natywnego wywołania przez WebUI ani dostępu pracownika. Dowód p2ks1-direct-search-20261209-142245.json SHA256 73ff877f7fa8ec2f48cf049fc73396a7a4ec96fc3da1e68286aa0f28b56f23cd.

Do legalnego uwierzytelnienia admin i pracownika (pracownik wyłącznie negatywny test ACL) przygotowano jednorazowy pakiet /srv/ai-data/platform/open-webui-native-v1/P2.KS/p2ks1-connect-and-test.py (0500), SHA256 2ca008f5e04080dc14f279895e30f726f9bdbca9bf7b20016edd235e11595bdd; KS1_PREFLIGHT_PASS, native HTTPS/WebSocket handshake check-only i składnia PASS. Pakiet wykorzystuje dokładnie zaakceptowany draft 10.4 (weryfikuje hash) oraz istniejące sprawdzone funkcje lokalnego logowania/cleanupu P2.3. Operator uruchamia lokalnie w swoim terminalu:

```bash
/srv/ai-data/open-webui/venv/bin/python -I -B /srv/ai-data/platform/open-webui-native-v1/P2.KS/p2ks1-connect-and-test.py
```

Po prawdziwym uwierzytelnieniu obu ról, przed zapisem: kontrola runtime feature flags admin, zero istniejących globalnych/osobistych narzędzi w obu sesjach, brak maszyny, stan RBAC i RM/UPS. Następnie native admin API POST /api/v1/configs/tool_servers, jedna zatwierdzona inline JSON spec/operationId, no access_grants, no cookies/keys; roundtrip odczytu i bazy read-only. Admin widzi tylko search; worker nie widzi narzędzia i ma odmowę admin config; kontrolowany test bezpośredniego wskazania tool_id przez worker na wyłącznie bezpiecznym zapytaniu vendor, brak zarejestrowanego niedozwolonego wykonania (sprawdzić również native denial log). W razie niezaliczonej bramki ACL/konfiguracji usuwa jedynie własny konektor przez admin API bez nadpisywania concurrent zmian. Brak grantu Warsztat. Potem na adminie oba GPU i prawdziwe native tool call/output dla TJA1051; kontrola argumentów, dozwolonych źródeł, odpowiedzi JSON z tytułem, document_id/page i krótkim dokładnym cytatem z rzeczywistego zwróconego fragmentu; jedna próba braku dowodu dla syntetycznego nieistniejącego oznaczenia. Brak wymyślonych cytowań, nie zakładać natywnego panelu źródeł. Testy na syntetycznych rozmowach, usuwane po próbie, zapis minimalnych dowodów, odwołanie sesji, przywrócenie BGE warm przez istniejący RM/embedding. W przypadku jakościowego FAIL po przejściu ACL konektor pozostaje tylko admin-only do analizy/powtórki. Pakiet nie wykonał jeszcze uwierzytelnionych testów; nie oznaczać P2.KS.1 PASS przed odbiorem. Nie omijać logowania, nie generować kluczy API, nie zapisywać bezpośrednio SQLite.

P2.KS.2/3/4 pozostają wstrzymane. Nowa konfiguracja podlega istniejącemu rozszerzonemu Stage K; dotychczasowy rzeczywisty restore obejmował stan P2, nie nowy konektor. Zweryfikować kopię nowej konfiguracji w P2.KS.4. PR #213 i #214 bez merge.


### 10.6 P2.KS.1 — rzeczywisty native OpenAPI i częściowy odbiór (2026-12-09)

Operator uruchomił zatwierdzony pakiet. Raport 14:31:34 (10 testów PASS, 2 FAIL w pierwotnym pomiarze). Konfiguracja native OpenAPI zapisana i potwierdzona przez native admin API; niezależny read-only odczyt SQLite dokładnie zgodny z draftem 10.4. Jedno połączenie knowledge-service-pilot, base URL 127.0.0.1:11435/api/v1, inline JSON z jednym POST /knowledge/search, function_name_filter_list zawężony do knowledge_search_knowledge_search_post, auth_type=none, brak kluczy/cookies/headers i access_grants=[] (admin-only). Faktyczna lista administratora: jedno narzędzie. Lista pracownika: brak narzędzi; admin config HTTP 401; próba wymuszenia tool_id w rozmowie pracownika nie wykonała tool call (0), dodatkowo jeden oczekiwany log Access denied to tool server knowledge-service-pilot. ACL PASS, nie tylko ukrycie GUI. Nie udostępniono Warsztat. Pozostałe tools/functions/API keys/machines=0, dwa dotychczasowe model grants. P2.2 flagi i polityki bez zmian. Konektor pozostaje admin-only zgodnie z zaakceptowanym scenariuszem jakościowego FAIL.

Radeon admin native E2E: PASS, jedno completed function_call/function_call_output operationId knowledge_search_knowledge_search_post/tool_id server:knowledge-service-pilot, właściwe argumenty z domain, namespace, vendor source_types, mode hybrid i limit=5, 5 trafień. Finalny JSON zgodny z rzeczywistym tool output: tytuł High-speed CAN transceiver, document_id kdoc_7b45f023f9ec3c8dd7114f5e05959e68, chunk_id kchk_5d6f6696b605e1ab41f640f3b864d5c9, page 1, vendor-datasheet, krótki dokładny cytat potwierdzony. Native source panel count=0 (zgodnie z ograniczeniem CITATION_TOOL_NAMES); odpowiedź zawiera prawidłowe jawne źródło, nie obiecywać fabrycznego panelu. Negative evidence test na Radeon PASS: rzeczywisty search zwrócił 5 wyników podobieństwa, żaden nie zawierał syntetycznego nieistniejącego oznaczenia, odpowiedź BRAK_POTWIERDZENIA. Nie pomylić z pustą listą retrieval.

RTX admin E2E: FAIL (calls=[], result_count=0, brak wywołania, nie dowód błędu API lub RM). Dokładna przyczyna nieustalona, ponieważ automatyczny cleanup usunął testową rozmowę, raport zawiera digest odpowiedzi. Niezależna kontrola logów WebUI 14:25–14:32: jedna oczekiwana odmowa worker; zero dopasowanych API Request Error, tool execution error, payload/metadata error, upstream 5xx. Nie wnioskować o deterministycznej niezawodności ani o pewnej wadzie kwantyzacji. Następny krok: pojedyncza ograniczona powtórka WWW na adminie, Qwen4 RTX, ręcznie wybrane narzędzie Knowledge Service - pilot, dokładne body i krótki cytat z wyniku; pozostawić testową rozmowę do niezależnego odczytu tylko ustalonego promptu i powiązanych tool call/output. Bez kolejnego pakietu, bez powtarzania Radeon i ACL, bez zmian konfiguracji. Jeśli FAIL, zachować materiał i rozstrzygnąć konkretną przyczynę.

Cleanup: 4 testowe rozmowy usunięte, sesje admin/user odwołane i wylogowane, zero synthetic resources. Pierwotny RM_final_idle_BGE_warm FAIL w momencie końcowego pomiaru (RM RUNNING active=1, bez blokad/recovery); nie przepisywać historii. Po zakończeniu niezależna weryfikacja 14:33:11 PASS: RM IDLE active=queued=0, blocked/recovery=false, RTX DIRECT-BGE warm, WebUI health true. Zero znanych syntetycznych chat/chat_message; konfiguracja identyczna z zatwierdzonym draftem, role 1 admin/1 user, pozostałe flagi P2 zachowane. Nie wymuszano kolejnej inferencji ani restartu. 

Dowody: /srv/ai-data/platform/open-webui-native-v1/P2.KS/p2ks1-result-20261209-143134.json SHA256 0714185eb4be97cc0769d0e7fe385787b31ff2b79a8774e1884c838f89df4e5f; p2ks1-independent-20261209-143311.json SHA256 2a7dab1bc8ebbcb919f8f1fb146ff2bd239098a2561e6a4d2413bd56b4458f18. Status PARTIAL_FUNCTIONAL_PASS_RTX_WWW_RETEST_REQUIRED. P2.KS.2–4 nadal otwarte i wstrzymane do odbioru/odrębnej akceptacji. Brak serwerowego namespace ACL pozostaje istotną granicą bezpieczeństwa, którą należy rozstrzygnąć przed worker grant. PR #213 i #214 bez merge.


### 10.7 P2.KS.1 — pojedynczy końcowy RTX WWW retest (2026-12-09)

Operator wykonał zatwierdzony test na istniejącym koncie administratora w przeglądarce, w nowej rozmowie, wybierając Qwen4 RTX i narzędzie Knowledge Service - pilot. Niezależny odczyt SQLite wyłącznie pasującej syntetycznej rozmowy: jeden ustalony prompt, jedna odpowiedź qwen4:35b-a3b-ud-iq2-xs-rtx-32k, done=1, brak error. Dokładnie jedno natywne wywołanie knowledge_search_knowledge_search_post/tool_id server:knowledge-service-pilot, prawidłowe skorelowane completed function_call_output. Argumenty dokładnie zgodne z draftem: query=TJA1051 technical documentation, context.domain=ecu-repair, namespaces=[automotive-electronics], trzy zatwierdzone source_types, mode=hybrid, limit=5. Backend knowledge-primary, request_id req_8e3bf6f0ffbe40c4bf306d9800179541, pięć rzeczywistych fragmentów vendor-datasheet jednego dokumentu High-speed CAN transceiver (kdoc_7b45f023f9ec3c8dd7114f5e05959e68, URI https://cache.nxp.com/docs/en/data-sheet/TJA1051.pdf). Finalna odpowiedź podaje prawidłowy tytuł, document_id, URI, strony 1/3/5/13/22; pięć przytoczonych fragmentów zgodnych dosłownie po normalizacji whitespace/case. Odbiór natywnego wywołania i zgodności źródeł PASS. Native source panel count=0 — nadal ograniczenie zewnętrznego OpenAPI.

Uwagi jakościowe: model stwierdził brak odrębnych application notes/reference designs w całej bazie; top-5 nie dowodzi ich nieistnienia, dopuszczalny wniosek dotyczy tylko zwróconych wyników. Ująć regułę ograniczonego wnioskowania w instrukcjach P6/ECU Expert oraz odbiorze P2.KS.4. Dodatkowe wywołanie recall_memories odnotowano; nie odczytywano jego wyniku, ustawień pamięci nie zmieniano. Poprzedni automatyczny FAIL RTX (zero calls) zachowano; WWW PASS nie dowodzi deterministycznego tool calling. Nie powtarzać już identycznego testu.

Dowód /srv/ai-data/platform/open-webui-native-v1/P2.KS/p2ks1-rtx-www-20261209-144621.json SHA256 47368f7e533582429d0b39ed31e5d7e0b3cd22d38e66f6b0b5283ed1b7bee828. Rozmowa WWW pozostawiona do wglądu operatora. Konfiguracja konektora nadal dokładnie zgodna z zaakceptowanym draftem, access_grants=[] — wyłącznie administrator. Poprzedni cleanup automatyczny PASS po niezależnej kontroli w 10.6. Po WWW kontrola zdrowia: WebUI true, RM ok/RUNNING active=1/queued=0, bez blokad/recovery/maintenance, RTX DIRECT-BGE warm, Radeon DIRECT-QWEN4 obsługuje zadanie. Nie przerywano aktywnego zadania, nie wymuszano kolejnej inferencji ani rezydencji. Dowód p2ks1-www-health-20261209-144658.json SHA256 8e6d98feac4354e4fb30ffe02827223ec3318921b08f3a6cc04a218bfba13cc2. Nie deklarować IDLE przy aktywnym zadaniu; przed następnym wdrożeniem wymagany nowy preflight.

P2.KS.1 FUNCTIONAL_PASS_WITH_ANSWER_CAVEATS: aktywacja, native OpenAPI, rzeczywiste wyszukiwanie i źródła na obu GPU, negatywna bramka worker, odpowiedź przy braku potwierdzenia na Radeon, cleanup udokumentowany. Brak zmian architektury lub ustawień w sesji retestu. Konektor pozostaje admin-only. P2.KS.2 wymaga osobnej akceptacji: zaprojektować minimalną serwerową autoryzację istniejącego Platform API, z ograniczonym credential i wymuszeniem zakresu search, domeny, namespace, source_type oraz limitu; rozstrzygnąć klasyfikację dokumentów i źródeł, nie zakładać że vendor-type sam w sobie jest granicą poufności. Audyt wszystkich istniejących ścieżek dostępu do danych i zachowanie legacy klientów. Jeżeli konieczny kod, zatwierdzić konkretny pakiet i workflow Codex przed zmianą; bez nowej usługi lub proxy. Nie udostępniać pracownikom konektora przed negatywnym odbiorem API. P2.KS.3/4 i kolejne integracje otwarte. PR #213 i #214 bez merge.
