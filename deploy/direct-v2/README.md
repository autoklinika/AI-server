# DIRECT-V2 — snapshot produkcji 2026-12-07

Status: **kandydat synchronizacji repozytorium**, nie nowe wdrożenie. Celem jest odtworzenie w Git kodu działającego na serwerze i wskazanie jednego punktu startowego przed RM Multi-GPU V1. Żadna usługa nie była restartowana ani przełączana podczas sporządzania snapshotu.

## 1. Pochodzenie

Baza Git: `23dd598b0c7225e84607ff8cf14f5da2f90591d7` (dotychczasowe main).

`source-manifest.json` zawiera 182 pliki przejęte bajt w bajt z aktualnej instalacji/aktywnych źródeł, 28 szablonów pochodzących z konfiguracji produkcyjnej oraz 4 pochodne szablony. Wśród nich 155 plików aktywnego drzewa `src/ai_bridge`. Porównanie SHA-256 źródeł lokalnych i kopii zostało wykonane w trakcie przygotowania. Manifest nie zawiera ścieżek prywatnych źródeł ani materiału uwierzytelniającego.

- **captured:** dokładna kopia źródła, nie oznacza samodzielnego instalatora.
- **template:** szablon konfiguracji lub kodu z wartościami wymagającymi lokalnej adaptacji. Niektóre tożsamości sprzętu, adresy LAN i nazwy kont zastąpiono placeholderami.
- **derived-template:** ręcznie wybrane niesekretne ustawienia i rejestry wygenerowane z faktycznego kodu. To nie zrzut całej prywatnej konfiguracji.

Manifest jest punktem odniesienia dla tego wydania. Nie jest nakazem blokowania przyszłych zmian kodu.

## 2. Elementy wydania

| Komponent | Wersja / pochodzenie | Pliki |
|---|---|---|
| AI Bridge i Gateway | Faktycznie wdrożone DIRECT-V2 | `src/ai_bridge/` |
| llama.cpp | b12974, commit `72a780e6a`, Vulkan | `models.json`, `models.ini.example`, unit szablonowy |
| Vision/RADIO | Aktualny supervisor i worker oraz obserwator GPU | `deploy/vision-radio/`, `vision/vision-gpu-observer.py` |
| Hermes | v0.23.6, `a6d60eda2aa6d0bf59189a79647ca8e35600a141`, Python 3.14.9 / SQLite 3.53.1 | `integrations/hermes/`, `tools/hermes_resource_queue.py` |
| Open WebUI | 0.13.5, własna wersjonowana nakładka kontekstu | `integrations/open-webui/context-gauge/` |
| Magazyn | Aktualny adapter OCR RTX w release DIRECT-V2 | `integrations/magazyn/ecu_rtx.py` |
| Qdrant | 1.20.3, przypięty digest OCI | `deploy/stage-j/docker-compose.qdrant.yml`, `qdrant_runtime.sh` |
| Stage K | Aktywne lokalne poprawki backupu/retencji/monitoringu | `deploy/stage-k/` |
| UPS/eGPU HA | Własny monitor, koordynator i helper | `ups/*.example`, `egpu/` |

Nie dołączamy pełnego upstream Hermesa/Open WebUI, gotowych frontendów, binariów, modeli, adapterów LoRA, środowisk Python/Node, baz, danych Knowledge, historii rozmów, sekretów ani całego odrębnego repozytorium Magazynu.

### Model i urządzenie

Pięć publicznych ID modeli, siedem profili natywnych. `models.json` jest dokładnym rejestrem używanym przez Gateway. `models.ini.example` zachowuje kontrolki rzeczywistego routera oraz nazwy plików wag. W części ścieżek występuje historyczna nazwa ollama-models/blobs: te pliki są czytane przez llama.cpp, nie oznaczają działającej usługi Ollama.

| Profil | Device według bieżącej konfiguracji | Kontekst |
|---|---|---:|
| DIRECT-QWEN4 | Vulkan1 (Radeon) | 65536 |
| DIRECT-WVC | Vulkan1 | 65536 |
| DIRECT-OCR-4096 | Vulkan1 | 4096 |
| DIRECT-OCR-LM0 | Vulkan1 | 262144 |
| DIRECT-OCR-RTX | Vulkan0 (RTX) | 4096 |
| DIRECT-BGE | Vulkan0 | 8192 |
| DIRECT-QWEN4-RTX-32K | Vulkan0 | 32768 |

Ordinal nie jest trwałą tożsamością GPU. Nie uruchamiać profilu na nowym urządzeniu bez ponownego potwierdzenia bindingu i odbioru.

## 3. Konfiguracja wdrożenia

Punkty docelowe aktywnej instalacji (layout referencyjny):

- `src/ai_bridge` → `/opt/ai-platform/direct-v2/src/ai_bridge`.
- `deploy/vision-radio/{radio_supervisor.py,radio_worker.py}` → odpowiedni katalog `deploy/vision-radio` w DIRECT-V2.
- `wait_gateway_ready.py` → `deploy/wait_gateway_ready.py` w DIRECT-V2.
- `vision/vision-gpu-observer.py` → `/usr/local/libexec/ai-platform/vision-gpu-observer.py`.
- `tools/hermes_resource_queue.py` → `/usr/local/libexec/ai-server/hermes_resource_queue.py`.
- Rejestr i preset modeli → prywatny katalog konfiguracyjny llama.cpp.
- Szablony unitów → odpowiednie systemd system/user po sprawdzeniu zależności, identyfikacji użytkownika, ścieżek i uprawnień.
- Własny plugin Hermesa i konfiguracja overlay zachowują istniejącą konfigurację, historię i uwierzytelnienie botów. Nie zastępują całego profilu.
- Nakładka Open WebUI powstaje z lokalnego, przypiętego builda 0.13.5. Nie ingeruje w kompakcję ani backend.
- Magazyn: adapter dotyczy istniejącego, oddzielnie wdrażanego wydania aplikacji. Nie jest kompletną aplikacją Magazyn.

**Nie wykonywać automatycznego kopiowania lub instalacji szablonów.** Przed wdrożeniem wymagane: potwierdzenie istniejących ścieżek/modeli, dostępności usług i blokad, kontrolowane zatrzymanie zainteresowanych usług, bezpieczny stan GPU i plan rollback. W `gateway.env.example` celowo pozostawiono `AI_BRIDGE_GATEWAY_MAINTENANCE=true`. Nie kopiować prywatnych env, credential ani identyfikatorów urządzeń do Git.

## 4. Weryfikacja

Odczytowa weryfikacja datowanego snapshotu i całej aktywnej bramki:

```bash
python tools/verify_direct_v2_snapshot.py
python -m pip install -e '.[dev]' 'PyYAML>=6,<7'
python -m pytest -ra
```

Weryfikator sum kontrolnych dotyczy dokładnej kopii z 2026-12-07; w CI jest wykonywany na gałęzi wydania oraz jej PR. Przyszłe zmiany kodu mają własny cykl wersjonowania, a nie obowiązek zachowania niezmiennych sum tego snapshotu.

Lokalny wynik całego aktywnego zestawu na Python 3.14.4: **1095 passed, 9 skipped, 27 subtests passed**. Dziewięć pominięć dotyczy opcjonalnych testów loadera tensorów wymagających torch i safetensors. Brak błędów kolekcji. Znane ostrzeżenia deprecacji nie są ukrywane. Nowy workflow `ai-gateway-tests.yml` obejmuje pełną kolekcję pytest oraz kontrolę składni aktualnego kodu i skryptów.

[TESTING.md](TESTING.md) opisuje jawnie wycofane moduły, dostosowane kontrakty i nieobjęte obszary. Dawne buildy Stage A–O nie są bramką odtworzenia DIRECT-V2. Nie wykonano instalacji z czystego hosta, fizycznych testów GPU ani restartu usług w ramach tej migracji testów.

## 5. Następny projekt

[RM Multi-GPU V1](../../docs/rm-multigpu-v1/ROADMAP.md) rozpoczynamy dopiero z zatwierdzonej i zweryfikowanej bazy DIRECT-V2. Nie przenosimy kodu wcześniejszych eksperymentów Multi-GPU. Aktualna synchronizacja nie zmienia współbieżności, profili ani zabezpieczeń produkcji.
