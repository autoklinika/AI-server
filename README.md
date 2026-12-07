# AI Platform — DIRECT-V2

Lokalna platforma analityczna AI Bridge z jednym centralnym AI Gateway i Resource Managerem. Aktualna baza kodu jest odtwarzana z działającej produkcji, a nie z dawnych eksperymentalnych branchy.

> **CM5 steruje systemem. Python przygotowuje dane. Qwen interpretuje dane. AI doradza, ale nigdy nie steruje wentylacją.**

## Stan referencyjny — 2026-12-07

- Jeden AI Gateway (port 11435), jeden RM, jedno aktywne zadanie GPU.
- Natywny llama.cpp b12974 / 72a780e6a, prywatny router na loopback:11437. Ollama nie jest silnikiem wykonawczym; historyczne nazwy klientów Python i niektórych ścieżek magazynu wag są zachowane dla zgodności.
- Qwen4 64k na Radeon oraz Qwen4 IQ2_XS 32k na RTX. Rezydencja warm RTX, jawny load/unload i kontrola własności procesów.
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
| Vision/RADIO | [deploy/vision-radio](deploy/vision-radio) |
| Qdrant | [deploy/stage-j/docker-compose.qdrant.yml](deploy/stage-j/docker-compose.qdrant.yml) |
| Backupy | [deploy/stage-k](deploy/stage-k) |
| Kolejny projekt | [RM Multi-GPU V1 — ROADMAP](docs/rm-multigpu-v1/ROADMAP.md) |

## Odbiór i ograniczenia

Snapshot produkcyjny nie jest jeszcze pełną, samodzielnie odtwarzalną dystrybucją. Wagi, bazy, prywatna konfiguracja, klucze, usługi zewnętrzne i dane operatora nie trafiają do publicznego repozytorium.

Pierwsza bramka DIRECT-V2: 165 zaliczonych testów CPU/mock oraz 27 podtestów. Pełny historyczny zestaw testów i dawne buildy Stage A–O wymagają uzgodnienia z nowym runtime; nie deklarujemy ich zaliczenia. Zobacz [raport zakresu](deploy/direct-v2/README.md).

Stare skrypty wdrożeniowe, testy Ollama/ComfyUI oraz dawne raporty pozostają dokumentacją historyczną. **Nie uruchamiać ich jako instalatora aktualnej produkcji.** Historyczny punkt odniesienia: [23dd598](https://github.com/autoklinika/AI-server/tree/23dd598b0c7225e84607ff8cf14f5da2f90591d7).

Dalsze prace wychodzą z zaakceptowanego snapshotu bieżącej produkcji. Przed zmianą komponentu sprawdzamy, czy istniejący komponent lub producent już realizuje tę funkcję. Nie tworzymy równoległego RM ani nie przywracamy starych eksperymentów.
