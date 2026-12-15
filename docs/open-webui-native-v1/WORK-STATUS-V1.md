# AI Platform — Work Status V1 / WebUI Only

**15.12.2026 — CLOSED / OPERATOR_ACCEPTED_WITH_DOCUMENTED_LIMITATIONS.** Wersja funkcjonalna Work Status V1, nakładka Context Gauge **V10**, aktywna na produkcji Open WebUI 0.13.5. Operator potwierdził działanie V8 (pilot), V9 (rozszerzenie) oraz V10 (TOOL), następnie zatwierdził końcowy odbiór i synchronizację GitHub bez dalszych zmian funkcjonalnych. Nie zmieniamy odrębnego P10 ani historii innych etapów ROADMAP.

## Zakres odebrany

Jedyny zmieniony komponent: istniejąca nakładka frontendu Context Gauge. Natywne zdarzenia chat:active, response:completion i chat:completion; bez dodatkowego API, pollingu, filtra, usługi, uprawnień, trwałego stanu, Gateway/RM/llama.cpp. Pasek, licznik, progi, kolory oraz wygląd pozostają takie jak w dotychczasowym gauge; mała ikona obok procentów.

| Ikona | Znaczenie i źródło |
|---|---|
| ⇣ IN | Oczekiwanie na pierwszy widoczny token po natywnym chat:active. Nie rozróżnia prefill, kolejki ani ładowania. |
| ⟳ THINK | Niepusta natywna delta response.reasoning_text.delta. Animacja z respektowaniem prefers-reduced-motion. |
| 🔧 TOOL | Natywny response.output_item.done dla widocznego function_call bez dopasowanego function_call_output. Oczekiwanie na wynik (może obejmować walidację, dispatch, wykonanie i przetwarzanie wyniku). Nie jest precyzyjnym pomiarem czasu wejścia do funkcji. |
| ⇡ OUT | Niepusta natywna delta response.output_text.delta. |
| Brak ikony | Brak potwierdzonej fazy lub koniec/anulowanie; dokładnego WAIT i prefill nie emulujemy. |

Jedna mapa pięciu istniejących profili: Qwen4 Radeon, ECU Expert Radeon i AI Platform Administrator po 524288 tokenów; Qwen4 RTX i ECU Expert RTX po 65536. Historyczne publiczne ID zachowane. Widoczność ograniczona do bieżącej własnej rozmowy/wiadomości i istniejącego modelu gauge; nie pokazujemy ikony na podstawie starych snapshotów, wewnętrznych/udostępnionych eventów, samego generowania argumentów ani ask_user/oczekującej zgody. Nie potwierdzono każdej ścieżki legacy, Continue, zdarzeń wywołań wewnętrznych ani obciążenia/awarii; gdy brakuje dowodu, ikona może się nie pojawić. Nie jest to monitoring GPU ani całej platformy.

## Odbiór i dowody

- WS.1 i pierwotny WS.2 z dodatkowym filtrem / Gateway whitelist nie zostały wdrożone. Zastąpiła je decyzja WebUI Only.
- 11:50 CET V8: prywatny Administrator, RM IDLE, 12/12 testów JS, test gauge i syntax PASS; operator potwierdził działanie.
- 11:55–11:56 CET V9: wszystkie pięć profili, 13/13 testów JS; HTML identyczny z V8, operator potwierdził działanie.
- 12:02–12:03 CET V10: TOOL, 18/18 testów JS (w tym 5 nowych przypadków: start po zdarzeniu, wiele wyników, replay/snapshot, zgody/ukryte, zakończenie/anulowanie), test licznika i składnia całego chunk PASS; gauge.html/gauge.js identyczne z V9. RM IDLE przed i po, active=queued=0, brak recovery. Wyłącznie restart user unit Open WebUI. Gateway i dwa silniki llama.cpp zachowały PID i timestamp startu. GET /health pozytywny i SHA serwowanego index/chunk zgodne, zero linii error w dzienniku usługi w kontroli po restarcie. Operator potwierdził na żywo działanie narzędzia. Testy JS są syntetyczne, a obserwacja na żywo nie stanowi kompletnej macierzy wszystkich narzędzi/profili.
- Końcowy odczyt 15.12 potwierdził działający V10, aktywny frontend, poprawny HTTP /health, SHA aktywnego chunk i źródeł. Bez dodatkowych zmian na hoście.

| Artefakt | SHA256 |
|---|---|
| Stock index.html | 230d4fc80b3516caf3e67c0cbd6e4f93f2f931f22151cda6a9aa22ea265b8df2 |
| Stock B1EqPYAs.js | 29d6b2a2e76eff38c3bd7602c006459ed8d19c405eeaa06b28da52b81347e31c |
| Zainstalowany middleware.py (dowód semantyki TOOL) | 919b4dc69c6356d65ed1198467710f00933de3b08825f5c5b96a5f3d5f066f7d |
| V10 index.html | 7dcdc9a29c362bd87b8e3e4bc82fa245591cb383cc67b5a8829e56dacbaa1b65 |
| V10 chunk B1EqPYAs.js | a5aa7baad1e680d9b736bfa5fc7cc5aec2779e91aab88869f594842efbe562d2 |
| V10 gauge.js | 52efe803e7bbe97e33a84ba6bd48f0e40799287583a1fe5b03c938b9dc031fb4 |
| V10 gauge.html | c063636f4fcdd52128d739a6402e6822f7b9b29bbe5394c8084d6956deacddc4 |

Natywna semantyka TOOL potwierdzona w zainstalowanym middleware.py: 5775–5814 zakończenie argumentów, 5880–5909 emit_output, 6034–6057 wykonanie po emisji, 6144–6166 wyniki, 6646–6660 natywne rozpoznanie function_call completed bez wyniku przy anulowaniu. Pełnego stock frontendu, bazy, rozmów, sekretów i prywatnych logów nie publikujemy. Źródła i testy: [context-gauge](../../integrations/open-webui/context-gauge/).

## Stan wdrożenia i powrót

Aktywny frontend: `/srv/ai-data/staging/work-status-webui-tools-v10-20261215/frontend`. To katalog aktywny, a nie tymczasowy do usunięcia. Poprzedni działający V9: `/srv/ai-data/staging/work-status-webui-all-v9-20261215/frontend`. Kopia poprzedniego drop-in: `10-context-gauge.conf.before-v10` w katalogu V10. Zachować V7/V8/V9, nie nadpisywać. Rollback wyłącznie po potwierdzonym RM IDLE, zerowych active/queued, braku recovery/native inference, przywróceniu zapisanego drop-in i daemon-reload; restart tylko Open WebUI, następnie weryfikacja HTTP/SHA, procesów Gateway i silników. Nie uruchamiać automatycznie tych operacji z repo.

**WS.BACKUP — OPEN / NOT VERIFIED.** Odczyt faktycznie uruchamianego Stage K (`deploy/stage-k/k3_openwebui.py`: REQUIRED_TREES i kontrole capture/restore) potwierdził, że jego zakres wciąż obejmuje `context-gauge-v2` (V7), nie katalog aktywnego V10 w staging. Sam backup drop-in nie gwarantuje obecności wskazanego frontendu po odtworzeniu. Nie deklarujemy pełnego restore V10; do osobnej decyzji przeniesienie aktywnego artefaktu do objętej kopią lokalizacji lub minimalne dopasowanie istniejącego mechanizmu Stage K i weryfikacja przywrócenia. W tym odbiorze nie zmieniono backupu, jego timerów ani produkcji. Nie usuwać aktywnego staging. Repo i zapisany pakiet źródłowy umożliwiają odtworzenie nakładki z przypiętego stock Open WebUI i rejestru modeli, po weryfikacji SHA, ale nie zastępują pełnej próby odtworzeniowej.

Dalsze zmiany funkcjonalne nie są częścią odbioru. Osobne P10 i Qwen4-performance pozostają nietknięte. Datowane manifesty DIRECT-V2 pozostają historyczne.
