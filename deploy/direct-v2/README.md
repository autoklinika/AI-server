# DIRECT-V2 — snapshot produkcji 2026-12-07

Status: **snapshot działającej produkcji, rewizja po odbiorze RAG i RTX 64k**, nie nowe wdrożenie. Zmiany produkcyjne zostały odebrane przed synchronizacją. Podczas tej synchronizacji nie restartowano usług ani nie uruchamiano inferencji. Celem jest odtworzenie aktualnego kodu i konfiguracji przed RM Multi-GPU V1.

## Aktualna produkcja — RM Multi-GPU V1 (2026-12-08)

Poniższy datowany snapshot Vulkan jest zachowany historycznie jako baza i
punkt rollbacku. Aktualna produkcja używa dwóch fabrycznych buildów b12974:
ROCm0 Radeon (11437) i CUDA0 RTX (11438); Gateway (11435) i jeden RM,
kolejki per GPU. Vision/RADIO global exclusive, UPS global gate.
P5.1–P5.5 PASS, oba routery uruchamiane przez systemd, produkcja RUNNING.
Konfigurację odzyskuje się z zaakceptowanego Stage K, z kluczem i prywatnym
env z szyfrowanego backupu. Szablony mają bezpieczne wartości startowe
(disabled/unverified, maintenance=true); nie zastępować nimi żywej konfiguracji.
[Końcowy odbiór](../../docs/rm-multigpu-v1/P5-ACCEPTANCE.md) określa
aktualne profile, zakres testów i ograniczenia. Dalsza część tego README
opisuje snapshot z 2026-12-07 i historycznego kandydata P3.4.

## 1. Pochodzenie

Pierwotna baza snapshotu: `23dd598b0c7225e84607ff8cf14f5da2f90591d7`. Baza obecnej rewizji: `316b2309442f52f26c8eaedb4036d62dbc526bc3` (scalony PR #203). Pierwotne pliki i manifest są zachowane w historii Git.

`source-manifest.json` zawiera 183 pliki przejęte bajt w bajt z aktualnej instalacji/aktywnych źródeł, 28 szablonów pochodzących z konfiguracji produkcyjnej oraz 5 pochodnych szablonów. Wśród nich 155 plików aktywnego drzewa `src/ai_bridge`. Porównanie SHA-256 źródeł lokalnych i kopii zostało wykonane w trakcie przygotowania. Manifest nie zawiera ścieżek prywatnych źródeł ani materiału uwierzytelniającego.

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
| DIRECT-QWEN4-RTX-32K | Vulkan0 | 65536 |

ID natywne DIRECT-QWEN4-RTX-32K i publiczne qwen4:35b-a3b-ud-iq2-xs-rtx-32k zachowano celowo; rzeczywisty kontekst wynosi 65536 tokenów. Context Shift pozostaje wyłączony. Lista Warm Residency obejmuje obecnie ten profil i DIRECT-BGE, lecz nadal istnieje tylko jeden wspólny slot RM i jeden rezydentny model.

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
- Nakładka Open WebUI v2 powstaje z lokalnego, przypiętego builda 0.13.5 i wyświetla 64k dla obu profili Qwen4. Nie ingeruje w kompakcję ani backend. Wybrane niesekretne wartości trwałej konfiguracji RAG opisano w `integrations/open-webui/rag-config.example.json`; nie jest to automatyczny import całej konfiguracji.
- Magazyn: adapter dotyczy istniejącego, oddzielnie wdrażanego wydania aplikacji. Nie jest kompletną aplikacją Magazyn.

**Nie wykonywać automatycznego kopiowania lub instalacji szablonów.** Przed wdrożeniem wymagane: potwierdzenie istniejących ścieżek/modeli, dostępności usług i blokad, kontrolowane zatrzymanie zainteresowanych usług, bezpieczny stan GPU i plan rollback. W `gateway.env.example` celowo pozostawiono `AI_BRIDGE_GATEWAY_MAINTENANCE=true`. Nie kopiować prywatnych env, credential ani identyfikatorów urządzeń do Git.

## 4. Weryfikacja

Odczytowa weryfikacja datowanego snapshotu i całej aktywnej bramki:

```bash
python tools/verify_direct_v2_snapshot.py
python -m pip install -e '.[dev]' 'PyYAML>=6,<7'
python -m pytest -ra
```

Weryfikator sum kontrolnych dotyczy rewizji kopii z 2026-12-07; w CI jest wykonywany na obu datowanych gałęziach wydania oraz ich PR. Przyszłe zmiany kodu mają własny cykl wersjonowania, a nie obowiązek zachowania niezmiennych sum tego snapshotu.

Lokalny wynik całego aktywnego zestawu na Python 3.14.4: **1101 passed, 9 skipped, 27 subtests passed**. Dziewięć pominięć dotyczy opcjonalnych testów loadera tensorów wymagających torch i safetensors. Brak błędów kolekcji. Znane ostrzeżenia deprecacji nie są ukrywane. Nowy workflow `ai-gateway-tests.yml` obejmuje pełną kolekcję pytest oraz kontrolę składni aktualnego kodu i skryptów.

[TESTING.md](TESTING.md) opisuje jawnie wycofane moduły, dostosowane kontrakty i nieobjęte obszary. Dawne buildy Stage A–O nie są bramką odtworzenia DIRECT-V2. Nie wykonano instalacji z czystego hosta ani dodatkowych fizycznych testów GPU i restartów usług podczas tej synchronizacji. Wyniki wcześniejszego odbioru sprzętowego i testu użytkownika: [RAG-RTX64-ACCEPTANCE.md](RAG-RTX64-ACCEPTANCE.md).

## 5. Następny projekt

[RM Multi-GPU V1](../../docs/rm-multigpu-v1/ROADMAP.md) rozpoczynamy dopiero z zatwierdzonej i zweryfikowanej bazy DIRECT-V2. Nie przenosimy kodu wcześniejszych eksperymentów Multi-GPU. Synchronizacja dokumentuje już wdrożoną zmianę kontekstu RTX i listy Warm Residency. Nie zmienia współbieżności ani zabezpieczeń produkcji.


### Kandydat P3.4 (2026-12-08), produkcja PAUSED

Historyczny DIRECT-V2 powyżej pozostaje punktem rollbacku. Przykłady per-GPU
używają teraz dwóch fabrycznych buildów b12974: ROCm0 Radeon i CUDA0 RTX,
Qwen4 Radeon lazy-mode=on. Registry nadal disabled/unverified. Proponowane
per-instance drop-iny `30-native-backend.conf.example` wymagają root-owned
instalacji binarek i bibliotek w osobnych katalogach /opt oraz niezależnego
preflight. Nie instalować ich ani nie uruchamiać usług w ramach patcha.
Kontrakt RADIO/Gateway, wyniki i warunki odbioru:
[P3-PACKAGE.md](../../docs/rm-multigpu-v1/P3-PACKAGE.md#p34--patch-mixed-backend-decyzja-2026-12-08).
Vision zachowuje globalną wyłączność. Native mixed PASS nie jest P3.4 PASS.
