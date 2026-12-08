# AI Platform — Open WebUI Native V1

**ROADMAP V0.1 | 2026-12-08**  
**Status: PLANOWANIE — dalsze rozważania.** Operator zaakceptował kierunek: Open WebUI jako główny interfejs AI Platform i rzeczywisty asystent warsztatowy, z integracją istniejących Knowledge Service i ECU Repair Service (ERS). Zapis decyzji nie jest zgodą na wdrożenie ani zmianę produkcji.

## 1. Cel i niezmienniki

- Jedna istniejąca produkcyjna instancja Open WebUI; komputery i urządzenia mobilne, preferowane PWA. Nie rozwijamy oddzielnego klienta mobilnego.
- Oddzielne konta administratora i pracowników, bez nadawania pracownikom roli admin. Rozważany firmowy tablet Android; dostęp prywatny (obecny Tailscale albo później odebrany LAN/HTTPS), bez publicznego wystawiania usług.
- Native-first: istniejące funkcje Open WebUI i kontrakty Platform API, bez dodatkowych frameworków agentowych, brokerów, kopii baz, schedulerów i instancji inferencji.
- Zachować odebrany [RM Multi-GPU V1](../rm-multigpu-v1/ROADMAP.md), Gateway, llama.cpp, CUDA/ROCm, kolejki per GPU, rezydencję, globalną wyłączność Vision oraz UPS. Open WebUI jest klientem, nie właścicielem GPU.
- Knowledge Service pozostaje centralnym źródłem wiedzy i właścicielem retrieval, rerankingu i pochodzenia źródeł. ERS pozostaje właścicielem rejestru napraw, stanu przypadków i artefaktów. Open WebUI nie zastępuje tych usług ani nie zapisuje bezpośrednio w ich bazach.
- Hermes bez zmian; ewentualna redukcja dopiero po odrębnej decyzji i odbiorze równoważności. Zewnętrzne modele (np. OpenAI API) są opcjonalnym odrębnym tematem; nie przekazujemy firmowej wiedzy na zewnątrz bez osobnej zgody i zasad ochrony danych.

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

## 4. Uprawnienia i granice zaufania

- Domyślnie narzędzia odczytowe o minimalnym zakresie; zapis uruchamiany osobno dopiero po odbiorze odczytu. Wszystkie mutacje wymagają jawnego potwierdzenia i egzekwowania uprawnień przez serwer.
- Natywne filtry operacji OpenAPI i mechanizm zatwierdzania Open WebUI są preferowanymi funkcjami UI, ale nie zastępują autoryzacji API. Istniejąca polityka Platform API jest service-wide; actor_id jest kontekstem, nie uwierzytelnieniem. Przed dostępem pracownika zweryfikować, czy API wymusza zakres operacji, przypadków i namespaces dla konkretnego uprawnienia. W razie braku egzekwowania nie udostępniać szerokiego tokenu ani zapisu. Najpierw rozstrzygnąć minimalną zmianę w istniejącym serwisie, bez nowej warstwy.
- Nie udostępniać pracownikom panelu admin, pełnego schematu operacji administracyjnych, kluczy API, prywatnej historii lub nieuprawnionych dokumentów. Nie używać sekretów w promptach. Oddzielić dostęp do internetu od poufnych narzędzi/dokumentów; traktować treści z dokumentów jako dane, nie instrukcje.
- Testy obu ról (admin/pracownik), negatywne testy API, identyfikacja źródła i audyt mutacji są obowiązkowe.

## 5. Kolejność rozwoju (robocza, nie zatwierdzona do realizacji)

| Etap | Zakres | Stan |
|---|---|---|
| P0 | Audyt produkcji, rzeczywiste funkcje i konfiguracja | Wstępnie wykonany |
| P1 | Native Function Calling na obu Qwen4 przez istniejący Gateway; streaming, argumenty JSON, wynik narzędzia, finalna odpowiedź, brak regresji RM | Otwarte |
| P2 | Użytkownicy i uprawnienia, prywatność, minimalny zakres API | Do zaprojektowania |
| P2.KS | Knowledge Service — KS-1, priorytet po P1 i ustaleniu zakresu dostępu | Do odbioru |
| P2.ERS | ECU Repair Service — ERS-1, odczyt | Do odbioru |
| P3 | Pamięć, foldery, notatki, instrukcje projektowe | Do ustalenia |
| P4 | Web Search i cytowania, prywatność zapytań | Do ustalenia |
| P5 | Natywny interpreter kodu, wykresy/artefakty, bez zbędnych usług | Do ustalenia |
| P6 | Asystenci specjalistyczni: ECU Expert jako priorytet, następnie ewentualnie Vision, WVC, administracja | Do ustalenia |
| P7 | OpenAPI/MCP, ERS-2 i ERS-3 w osobnych kontrolowanych podetapach | Do ustalenia |
| P8 | Open Terminal/Tether, osobne ograniczone uprawnienia i odbiór licencji | Do rozważenia |
| P9 | Automatyzacje, Skills, Sub-agents i raportowanie | Do rozważenia |
| P10 | Odbiór produkcyjny, regresje, security, Stage K backup/restore, synchronizacja GH | Po zatwierdzeniu zakresu |

P2.KS i P2.ERS można przygotowywać równolegle koncepcyjnie, ale nie uruchamiać narzędzi na produkcji przed odpowiednim odbiorem. Funkcje agentowe są zależne od pozytywnego P1; nie jest to dowód, że wymagają nowych usług. Kolejność dalszych etapów może się zmienić podczas rozważań operatora.

## 6. Workflow i Definition of Done

ChatGPT: architektura, plan pakietu, niezależny odbiór dowodów. Codex: implementacja zatwierdzonego pakietu (medium/high/xhigh wg złożoności; maks. dwie korekty przed ponowną decyzją). Operator zatwierdza rozpoczęcie etapu, okno zmian i wdrożenie. Zachować workflow RM Multi-GPU V1: bez pełnego zdublowanego środowiska; kontrolowane okno serwisowe na realnej AI Platform, jeśli operator zatwierdzi zatrzymanie produkcji. Testy regresyjne CPU/mock i bezpieczne testy integracyjne; zapis ERS testować na kontrolowanych przypadkach, nie na rzeczywistych naprawach bez zgody.

Obowiązuje [Development Hygiene Policy](../DEVELOPMENT_HYGIENE_POLICY_PL.md). PASS funkcjonalny + negatywne testy dostępu + brak regresji RM/klientów + cleanup + odtwarzalna konfiguracja + backup/restore + udokumentowane dowody + synchronizacja repo. Nie traktować audytu schematu jako wyniku testu integracji.

## 7. Decyzja operatora 2026-12-08

Kierunek docelowy: **Open WebUI jako rzeczywisty asystent warsztatowy**, z dostępem do Knowledge Service i obsługą istniejącego ERS. Kontynuujemy rozważania. Żadna funkcja zapisu, połączenie narzędziowe, modyfikacja API ani zmiana produkcyjna nie została tym zapisem uruchomiona.
