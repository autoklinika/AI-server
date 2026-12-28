# AI Platform — DIRECT-V2

Lokalna platforma analityczna AI Bridge z jednym centralnym AI Gateway i Resource Managerem. Aktualna baza kodu jest odtwarzana z działającej produkcji, a nie z dawnych eksperymentalnych branchy.

> **CM5 steruje systemem. Python przygotowuje dane. Qwen interpretuje dane. AI doradza, ale nigdy nie steruje wentylacją.**

## Stan referencyjny — 2026-12-07

- Jeden AI Gateway (port 11435), jeden RM, jedno aktywne zadanie GPU.
- Natywny llama.cpp b12974 / 72a780e6a, prywatny router na loopback:11437. Ollama nie jest silnikiem wykonawczym; historyczne nazwy klientów Python i niektórych ścieżek magazynu wag są zachowane dla zgodności.
- Qwen4 64k na Radeon oraz Qwen4 IQ2_XS 64k na RTX. Warm Residency dla Qwen4 RTX i BGE-M3, jawny load/unload i kontrola własności procesów. Historyczny identyfikator RTX z końcówką 32k pozostaje zachowany dla zgodności klientów.
- Open WebUI: indeksowanie dokumentów z paczkami 8 embeddingów i limitem jednego równoległego zapytania; wskaźnik kontekstu RTX 64k.
- Vision/RADIO przez ten sam RM. Bez ComfyUI i dedykowanego generowania foto/wideo.
- Hermes v0.23.6, Open WebUI 0.13.5, Magazyn, WVC, PostgreSQL, Qdrant 1.20.3, Stage K i globalna blokada UPS.
- Multi-GPU pozostaje planem; nie aktywowano współbieżności wielu kart.

## Właściwe punkty wejścia

| Obszar | Lokalizacja |
|---|---|
| Kod AI Bridge / Gateway / RM | [src/ai_bridge](src/ai_bridge) |
| Wydanie DIRECT-V2, profile, szablony systemd i weryfikacja | [deploy/direct-v2/README.md](deploy/direct-v2/README.md) |
| Zapis pochodzenia i sum kontrolnych | [deploy/direct-v2/source-manifest.json](deploy/direct-v2/source-manifest.json) |
| Hermes, Open WebUI i integracja Magazynu | [integrations](integrations) |
| Work Status V1 (WebUI Only) — odbiór 15.12.2026 | [WORK-STATUS-V1.md](docs/open-webui-native-v1/WORK-STATUS-V1.md) |
| Vision/RADIO | [deploy/vision-radio](deploy/vision-radio) |
| Qdrant | [deploy/stage-j/docker-compose.qdrant.yml](deploy/stage-j/docker-compose.qdrant.yml) |
| Backupy | [deploy/stage-k](deploy/stage-k) |
| Kolejny projekt | [RM Multi-GPU V1 — ROADMAP](docs/rm-multigpu-v1/ROADMAP.md) |

Aktualizacja po odbiorze RAG i RTX 64k: [raport synchronizacji](deploy/direct-v2/RAG-RTX64-ACCEPTANCE.md).

Aktualizacja 2026-12-28: [KnowledgeService — wspólna dokumentacja serwisowa, zakres ACL i odbiór Radeon/RTX](docs/reports/AI_PLATFORM_KNOWLEDGE_SERVICE_UNIFIED_ACCEPTANCE_2026-12-28_PL.md).

## Odbiór i ograniczenia

Snapshot produkcyjny nie jest jeszcze pełną, samodzielnie odtwarzalną dystrybucją. Wagi, bazy, prywatna konfiguracja, klucze, usługi zewnętrzne i dane operatora nie trafiają do publicznego repozytorium.

Pełna aktywna bramka DIRECT-V2: **1101 zaliczonych testów, 27 zaliczonych podtestów, 9 pominiętych testów opcjonalnych** (lokalny Python 3.14.4, bez GPU). GitHub Actions uruchamia całe aktualne `tests/`, bez allowlisty. Wynik GitHub Actions jest niezależny od lokalnego wyniku.

Stare skrypty wdrożeniowe i raporty pozostają dokumentacją historyczną. 45 nieaktualnych modułów testowych wycofano z aktywnego drzewa; ich pełna treść jest zachowana w historii Git. Testy nadal obowiązujących kontraktów dostosowano do DIRECT-V2. [Zakres migracji testów i ograniczenia](deploy/direct-v2/TESTING.md). **Nie uruchamiać dawnych instalatorów jako instalatora aktualnej produkcji.**

Dalsze prace wychodzą z zaakceptowanego snapshotu bieżącej produkcji. Przed zmianą komponentu sprawdzamy, czy istniejący komponent lub producent już realizuje tę funkcję. Nie tworzymy równoległego RM ani nie przywracamy starych eksperymentów.
