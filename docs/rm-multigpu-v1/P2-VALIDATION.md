# P2 — wyniki CPU/mock, 2026-12-07

**Bramka pełnej kolekcji P2: PASS po niezależnym audycie A01–A07. Przegląd/scalenie PR i fizyczne odbiory P3–P5 pozostają osobne.**

## Końcowy niezależny audyt — 2026-12-07

| Kontrola | Wynik |
|---|---|
| Red-test A07 przed zmianą | Odtworzony FAIL: ok zamiast degraded |
| Nowe regresje A07 | 26/26 PASS |
| Niezależne reprodukcje A01–A06 | 6/6 PASS |
| Niezależne A07 (Gateway, Platform, systemd readiness) | PASS: przed inferencją degraded/false, zero native load, odczyt pasywny; późniejsze żądanie odrzucone 503, evidence UNKNOWN |
| Pełny pytest CPU/mock w istniejącym środowisku testowym | 1179 passed, 9 skipped, 11 warnings, 27 subtests passed; 30,52 s; exit 0 |
| Składnia i istniejące lokalne kontrole CI | PASS: shell, 273 pliki Python, JavaScript, CONTEXT_GAUGE_LOGIC_PASS |
| Architektura i presety | 0 nowych klas wykonawczych; 11 istniejących plików core; dokładny podział 7 presetów 4+3 |
| Produkcja i Stage K | 155/155 źródeł zgodne; Gateway/llama ok; RM IDLE; 0 active/queued/leases; recovery=false; 4/4 PASS |

W pełnej kolekcji 1188 przypadków wykonano wszystkie wcześniej blokowane
86 testów. Względem bazowych 1101 zaliczonych testów dodano 78:
20 pierwotnych P2 + 32 A01–A06 + 26 A07. Dziewięć pominięć nadal dotyczy
opcjonalnych torch/safetensors. Nie zmieniano istniejących asercji.
Testy w tym samym repo i Python 3.14.4, bez sandboxa Codexa, GPU ani zatrzymania usług.
Surowe dowody w lokalnym katalogu P2/A07, zachowano historię poprzednich prób.
Nadal wymagane: przegląd PR i CI, fizyczna tożsamość PCI/Vulkan, endpoint/cgroup,
markery i prawa, zależności/cache systemd, integracja klientów/Vision w P3;
awarie i stabilność P4 oraz odbiór P5. Brak gwarancji trwałości, gdy storage
odmawia zapisu; brak zgody na aktywację produkcyjną.

## Historyczne wyniki przed końcowym odbiorem

Poniższe BLOCKED dotyczą wcześniejszych prób Codexa, nie końcowej bramki.

Interpreter: `/home/harrypotter/AI-server/.venv/bin/python` (Python 3.14.4),
pytest 9.1.1. `PYTHONPATH="$PWD/src"`. Import `ai_bridge.__file__`:
`/srv/ai-data/staging/rm-multigpu-v1-p2-20261207/src/ai_bridge/__init__.py`.
Branch `dev/rm-multigpu-v1-p2-20261207`; baza `fac4c6dcee2e6f958f6205d20545f53e38110f5f`.


## Aktualizacja: pakiet naprawczy P2-A01–A06

**P2 nadal niezaakceptowane. Pełne wykonanie w tym sandboxie: BLOCKED.**
Baza/branch/HEAD bez zmian. Poprzedni niezależny audyt poza sandboxem wykonał
1121 passed, 9 skipped, 27 subtests passed (11 ostrzeżeń, 15,41 s, exit 0), ale
odtworzył sześć usterek. Ten wynik dotyczy stanu **przed** niniejszą korektą.

Dodano 32 przypadki regresji do istniejącego pliku P2: A01=11, A02=1, A03=4,
A04=9, A05=4, A06=3. Łącznie P2 ma 52 przypadki; cała kolekcja ma **1162**
(przed korektą 1130). Żadnego starego testu ani asercji nie usunięto.
Mapa plików, dowodów i ograniczeń per A01–A06 znajduje się w
[P2-IMPLEMENTATION.md](P2-IMPLEMENTATION.md#korekta-po-niezależnym-audycie-p2-a01a06).

### Przebiegi tej korekty

Logi CPU/mock zapisano lokalnie w ignorowanym katalogu
`data/p2-a01-a06/` w tym worktree; nie są publikowane. Interpreter bez instalacji:
`/home/harrypotter/AI-server/.venv/bin/python`, `PYTHONPATH="$PWD/src"`.
Dla zapisanych przebiegów ustawiono także `TMPDIR="$PWD/data/p2-a01-a06/tmp"`,
aby katalogi fixture i artefakty testów pozostawały w worktree.

- Pełną kolekcję wykonania podjęto **raz**, używając `python -m pytest -ra`
  z `-o faulthandler_timeout=10` i zewnętrznym limitem
  `timeout -s INT -k 3 20`. Po 22 ukończonych testach ponownie zatrzymał się
  setup TestClient z `tests/conftest.py:25`, `anyio.from_thread`, oczekiwaniem
  na future oraz wątkiem portalu w `selectors.select`. Exit **137** po limicie;
  brak końcowego raportu pytest. Dowody: `full.log`, `full.exit`.
  Jest to znany blocker IPC sandboxa (wcześniej potwierdzony EPERM
  `socket.socketpair()`); nie obchodzono go i nie powtarzano identycznej próby.
- Pełne `--collect-only -q`: exit **0**, **1162 przypadki**, `collection.log`
  i `collection.exit`. Kolekcja nie dowodzi wykonania.
- Wczesny szerszy przebieg poza dziewięcioma plikami z blockerami oraz Knowledge:
  **959 passed, 9 skipped, 1 deselected, 27 subtests passed**, 11 ostrzeżeń,
  19,07 s, exit 0 (`broad.log`). Był przed końcowymi dodatkowymi regresjami;
  nie sumujemy go z wynikiem końcowym.
- Końcowy skupiony zestaw P2 + istniejący Vision lifecycle:
  **91 passed, 1 deselected**, 1 ostrzeżenie, 1,98 s, exit 0
  (`focused-final.log`, `focused-final.exit`). Wyłączony test to wyłącznie
  `test_knowledge_uses_bound_native_ticket`, wcześniej zablokowany przez IPC.
- Końcowy szeroki przebieg: **1067 passed, 9 skipped, 86 deselected,
  27 subtests passed**, 11 ostrzeżeń, **23,21 s, exit 0**.
  Rozliczenie kolekcji: 1067 + 9 + 86 = 1162; subtests liczone osobno.
  Wszystkie **32 nowe regresje A01–A06 PASS**.
  Zamiast wyłączać całe pliki zastosowano dokładnie **86 `--deselect=<nodeid>`**
  z istniejącej listy „Wszystkie przypadki BLOCKED” poniżej. Pozostałe testy
  z tych samych plików również uruchomiono. Lista jest zapisana w
  `deselected.txt`, wynik w `final-verified.log`, `final-verified.xml`,
  `final-verified.exit`. Deselected nie są PASS ani SKIP i pozostają do audytu.
- `compileall -q src tests` oraz `git diff --check`: PASS. Nie zmieniano UI ani
  szablonów usług, nie uruchamiano zdalnego CI, GPU, sieci ani P3.

### Usterki wykryte i poprawione podczas testowania

Pierwsze nowe testy inventory wykazały nieobsłużony wyjątek zamiast istniejącej
odpowiedzi 503. Dla skonfigurowanego inventory użyto istniejącego `ResidencyError`;
stary kontrakt jednostkowego `GPUResidency` bez listy expected pozostał zachowany.
Późniejszy szeroki przebieg miał **2 failed, 1065 passed, 9 skipped,
86 deselected, 27 subtests passed**: zbyt wczesna kontrola dostępności executora
naruszała dwa stare testy rezerwacji Vision. Ograniczono nową odmowę przed grantem
do nieaktywnego bindingu GPU, zachowując istniejącą kontrolę wykonawcy przy
begin-use. Stare asercje nie były zmieniane. `final.log/xml` zachowują ten
nieudany przebieg; wynik końcowy jest osobno w `final-verified.*`.

### Granice dowodów i ponowny audyt

- A01: restart to nowe `create_gateway_app` i nowy lifespan na tych samych
  markerach fixture. Testy storage/write/fsync potwierdzają fail closed w RAM
  i `fence_persisted=false`, **nie gwarancję utrwalenia przy niedziałającym storage**.
  Sprawdzono także szerszy zakres zachowany w markerze karty, gdy zawodzi tylko
  globalna ścieżka. Nie testowano realnego zaniku zasilania ani awarii dysku.
- A02: recovery A w teście jest jawnie symulowanym potwierdzeniem dostępności;
  kod nie naprawia GPU automatycznie. Sprawdzono zachowanie właściciela,
  brak częściowego grantu i powrót ochrony legacy przed starvation.
- A03: disabled/unverified i wariant bez modeli powstają przed startup;
  sprawdzono brak wywołań C i zachowanie degradacji przy faktycznej awarii A.
- A04/A05: dowody inventory i klas pracy są CPU/mock/statyczne. Nie dowodzą
  PCI↔Vulkan ani endpoint↔cgroup. Te bramki oraz zależności Vision i cache
  systemd nadal należą do P3, którego nie rozpoczęto.
- A06: limit per GPU nadal 1; stare publiczne `max_concurrency` to teraz
  pojemność całego schedulera, równa `effective_capacity`. Disabled nie zwiększa
  tej liczby; blokady awarii mają osobne pola. UI bez zmian.

Do niezależnego audytora: wykonać pełne **1162** przypadki CPU/mock w normalnym
środowisku (w tym 86 wyłączonych tutaj), sprawdzić wszystkie `test_a01_*`–
`test_a06_*` i ponowić sześć oryginalnych reprodukcji. Ocenić cały zachowany diff
P2 wraz z korektą. Nie traktować wyników poniższego historycznego przebiegu jako
wyników nowego kodu. Brak zgody na merge, P3 lub wdrożenie.

## Historyczny raport pierwotnego pakietu P2 (przed korektą)

## Rzeczywiste wyniki (unikalne przypadki, bez sumowania powtórzeń)

| Wynik | Liczba |
|---|---:|
| Collected | 1130 |
| Passed | 1035 |
| Failed w zakończonych testach | 0 |
| Skipped (dotychczasowe opcjonalne zależności) | 9 |
| BLOCKED / przerwane, bez końcowego wyniku pytest | 86 |
| Subtests passed (dodatkowo) | 27 |
| Subtests failed / skipped | 0 / 0 |

1035 + 9 + 86 = 1130. Zablokowane przypadki **nie są passed, skipped ani
zakończonymi failed**. Nie potwierdzono braku regresji w tych 86 przypadkach.

## Przebiegi i dokładny blocker

1. Wymagane `PYTHONPATH="$PWD/src" /home/harrypotter/AI-server/.venv/bin/python -m pytest -ra`
   podjęto dwukrotnie. Obie próby zatrzymały się po pierwszych 22 ukończonych
   przypadkach, na setup `test_latest_analysis_returns_404_when_source_has_no_result`.
   Pierwszą przerwano (exit 130). Końcową ograniczono przez
   `timeout -s INT -k 3 20`; proces nie zakończył się po SIGINT (exit 137).
   **Nie ma wyniku PASS pełnej kolekcji.**
2. Diagnostyka niezmienionych plików: limit 45 s, ślad faulthandler po 20 s.
   Następnie osobno wszystkie 201 przypadków z 10 plików z blockerem:
   limit 12 s, ślad po 8 s, SIGINT, po kolejnych 2 s zakończenie wyłącznie
   procesu testowego. Zapis hooka `pytest_runtest_logreport` liczył rzeczywiste
   wyniki; nie zmieniał testów, fixture, skipów ani wywołań systemowych.
3. Zbiorczo pozostałe pliki: **915 passed, 9 skipped, 27 subtests passed**.
   Powtórzenie z dodanymi testami P2 na końcowym kodzie:
   **934 passed, 9 skipped, 1 deselected, 27 subtests passed** (10,12 s).
   Deselected to jawnie wskazany test Knowledge, osobno podjęty i BLOCKED.
   Ten ostatni przebieg obejmuje także trzy warianty testu anulowania.
4. Końcowy zestaw `tests/test_rm_multigpu_p2.py -k 'not knowledge'`:
   **19 passed, 1 deselected**, 0 failed (0,46 s). Osobny test Knowledge nie
   dostarczył końcowego raportu; także przy zatrzymaniu `asyncio.run` nie wolno
   uznać go za zaliczony. Pozostałe dodatkowe przebiegi skupione są powtórzeniami
   i nie zwiększają powyższych liczb unikalnych przypadków.

Ślad pierwszego blokera:

```text
starlette/testclient.py:697 in __enter__
anyio/from_thread.py:382 in start_task_soon
anyio/_backends/_asyncio.py:2715 in run_sync_from_thread
concurrent/futures/_base.py:445 in result
threading.py:369 in wait
tests/conftest.py:25 in client
```

Wątek portalu pozostaje w `selectors.py:452 select`. Testy Knowledge/ERS/Radio
z użyciem wątków zatrzymują się również w pętli asyncio lub zamykaniu executora.
Bezpośrednia diagnostyka lokalnego IPC (bez endpointu sieciowego):

```python
import socket
socket.socketpair()
# PermissionError: [Errno 1] Operation not permitted
```

To stwierdzona odmowa środowiska; nie zmieniono sandboxa, Python/AnyIO ani testów,
nie podstawiono mechanizmu IPC. Przypisanie blokad do testów jest poniżej.
Nie instalowano brakujących opcjonalnych zależności.

## Regresje znalezione podczas pracy

- Pierwszy przebieg: test zgodności wykrył natywny identyfikator modelu w historii
  statusu. Naprawiono: binding pozostaje w tickecie, nie w publicznym snapshot.
  Test zgodności po poprawce PASS.
- Test ścisłej listy pól `JobState` wymagał rozszerzenia o dwa zamierzone pola;
  zachowano jego kontrolę i dodano asercję braku prywatnego modelu w snapshot.
  Końcowy plik `test_gateway_jobs.py`: 101 passed.
- Nowe testy początkowo nie respektowały obowiązkowego lease OCR RTX i wykonania
  Vision przed cleanup; skorygowano wywołania zgodnie z obecnym kontraktem.
  Nie osłabiono kontraktów aplikacji ani asercji cleanup.
- Nie pozostał zakończony test failed. Ograniczenia środowiska nadal blokują
  stwierdzenie pełnej zgodności/regresji.

## Aktywna CI i składnia

Odczytano `.github/workflows/ai-gateway-tests.yml`; workflow nie był uruchamiany
zdalnie (brak sieci/publikacji). Lokalnie wykonano jego kroki możliwe bez instalacji:

- `python -m compileall -q src tests integrations deploy/direct-v2 deploy/vision-radio deploy/stage-k`: PASS.
- `bash -n deploy/stage-j/qdrant_runtime.sh` i każdy `deploy/stage-k/*.sh`: PASS.
- AST `deploy/direct-v2/**/*.py.example` oraz `egpu/module_guard`: PASS.
- `node --check` dla panelu i context gauge: PASS.
- `node test-gauge.cjs` we właściwym katalogu: exit 0,
  `CONTEXT_GAUGE_LOGIC_PASS`; dodatkowo 3 komunikaty środowiska
  `Failed to create stream fd: Operation not permitted`.
  Pierwsze wywołanie ze złego cwd miało ENOENT `gauge.js`; poprawione wywołanie
  wykonano z katalogu wskazanego przez CI.
- Walidacja JSON szablonu AcceleratorRegistry i porównanie wszystkich sekcji/opcji
  obu podzielonych presetów z istniejącym presetem: PASS.
- `git diff --check`: PASS.

Instalacji zależności z CI nie wykonywano. Warunkowa weryfikacja historycznego
snapshotu release nie dotyczy tego brancha; manifestu historycznej bazy nie zmieniano.
P3/P4/P5, fizycznych GPU, E2E produkcji i fizycznego rollbacku: NOT RUN.

## Wszystkie pominięcia

Powód wszystkich 9: `CPU tensor tests require torch and safetensors`.
Nazwa „stage_p5” poniżej pochodzi z istniejącej kolekcji i nie oznacza realizacji
P5 projektu RM Multi-GPU.

- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_bad_keys_shapes_or_dtype_fail_before_allocation`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_corrupt_offsets_rejected`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_duplicate_json_rejected`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_headroom_guard_aborts_without_allocation`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_read_failure_closes_file_and_never_assigns_partial_tensor`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_short_reads_and_scalar_tensor`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_stream_matches_checkpoint_and_releases_each_cpu_view`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_truncated_and_path_traversal_fail`
- `tests/test_stage_p5_bounded_loader.py::StreamingLoaderTests::test_unsupported_versions_fail_by_default`

## Pliki z blockerami

| Plik | Passed | BLOCKED |
|---|---:|---:|
| `tests/test_analysis_delivery_api.py` | 0 | 3 |
| `tests/test_api.py` | 0 | 12 |
| `tests/test_control_center.py` | 7 | 14 |
| `tests/test_corestate_extension.py` | 3 | 1 |
| `tests/test_platform_api_v1.py` | 23 | 2 |
| `tests/test_rm_multigpu_p2.py` | 19 | 1 |
| `tests/test_stage_j4_knowledge_api.py` | 0 | 8 |
| `tests/test_stage_l1_ers_api.py` | 2 | 6 |
| `tests/test_stage_m_crt.py` | 9 | 37 |
| `tests/test_vision_radio_executor.py` | 57 | 2 |

## Wszystkie przypadki BLOCKED

- `tests/test_analysis_delivery_api.py::test_latest_analysis_is_get_only_and_no_control_route_is_added`
- `tests/test_analysis_delivery_api.py::test_latest_analysis_returns_404_when_source_has_no_result`
- `tests/test_analysis_delivery_api.py::test_latest_analysis_returns_newest_stored_result_with_safety_flags`
- `tests/test_api.py::test_calendar_and_power_scheduler_extensions_are_accepted`
- `tests/test_api.py::test_duplicate_sample_id_inside_batch_is_rejected`
- `tests/test_api.py::test_extra_unknown_metrics_field_is_rejected`
- `tests/test_api.py::test_health_reports_database_and_no_control_commands`
- `tests/test_api.py::test_ingest_and_retransmit_is_idempotent`
- `tests/test_api.py::test_naive_timestamp_is_rejected`
- `tests/test_api.py::test_openapi_exposes_no_control_endpoint`
- `tests/test_api.py::test_overlapping_batch_stores_only_new_samples`
- `tests/test_api.py::test_oversized_content_length_is_rejected_before_ingestion`
- `tests/test_api.py::test_reusing_batch_id_with_different_payload_is_conflict`
- `tests/test_api.py::test_sensor_bus_null_is_accepted_as_real_core_state_shape`
- `tests/test_api.py::test_unsupported_schema_version_is_400`
- `tests/test_control_center.py::test_control_center_agents_ui_is_live_and_registry_keeps_operations`
- `tests/test_control_center.py::test_control_center_assets_do_not_expose_parent_paths`
- `tests/test_control_center.py::test_control_center_assets_revalidate_and_service_worker_does_not_pin_old_gui`
- `tests/test_control_center.py::test_control_center_benchmark_ui_has_run_deep_links_and_metrics`
- `tests/test_control_center.py::test_control_center_client_uses_only_platform_api_boundary`
- `tests/test_control_center.py::test_control_center_contains_live_knowledge_workflow_and_registry_client`
- `tests/test_control_center.py::test_control_center_deep_links_resolve_to_spa_shell`
- `tests/test_control_center.py::test_control_center_ers_workspace_is_read_only_and_deep_linked`
- `tests/test_control_center.py::test_control_center_flight_recorder_ui_has_deep_links_and_no_payload_rendering`
- `tests/test_control_center.py::test_control_center_incident_timeline_is_read_only_and_deep_linked`
- `tests/test_control_center.py::test_control_center_logs_are_read_only_and_rendered`
- `tests/test_control_center.py::test_control_center_operations_ui_is_live_not_placeholder`
- `tests/test_control_center.py::test_control_center_serves_shell_and_pwa_assets`
- `tests/test_control_center.py::test_control_center_system_map_is_read_only_and_rendered`
- `tests/test_corestate_extension.py::test_integrated_cm5_corestate_is_accepted_by_ingest`
- `tests/test_platform_api_v1.py::test_platform_api_exposes_read_only_ers_projection`
- `tests/test_platform_api_v1.py::test_platform_api_serves_real_ers_artifact_bytes_inline`
- `tests/test_rm_multigpu_p2.py::test_knowledge_uses_bound_native_ticket`
- `tests/test_stage_j4_knowledge_api.py::test_ask_history_keeps_last_ten_and_reopens_full_response`
- `tests/test_stage_j4_knowledge_api.py::test_ask_rejects_unknown_citation_and_skips_llm_when_no_sources`
- `tests/test_stage_j4_knowledge_api.py::test_document_metadata_and_content_are_openable`
- `tests/test_stage_j4_knowledge_api.py::test_document_original_and_provenance_are_openable_inline`
- `tests/test_stage_j4_knowledge_api.py::test_search_can_disable_reranker_for_benchmark_track`
- `tests/test_stage_j4_knowledge_api.py::test_search_is_raw_retrieval_and_ask_is_cited_rag`
- `tests/test_stage_j4_knowledge_api.py::test_technical_conversation_rejects_unrelated_retrieval_before_llm`
- `tests/test_stage_j4_knowledge_api.py::test_technical_conversation_turn_owns_session_context`
- `tests/test_stage_l1_ers_api.py::test_case_create_get_patch_etag_and_stale_conflict`
- `tests/test_stage_l1_ers_api.py::test_case_list_is_bounded_and_newest_first`
- `tests/test_stage_l1_ers_api.py::test_cross_case_ecu_reference_fails_without_advancing_version`
- `tests/test_stage_l1_ers_api.py::test_duplicate_legacy_case_code_is_conflict`
- `tests/test_stage_l1_ers_api.py::test_intake_end_to_end_is_versioned_and_readable`
- `tests/test_stage_l1_ers_api.py::test_lifecycle_requires_valid_transition_and_explicit_reopen`
- `tests/test_stage_m_crt.py::test_all_file_and_artifact_provenance_preserved`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[artifact]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[count]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[duplicate]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[manifest]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[maximum]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[overall]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[path]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[project]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[provenance]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[schema]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[schema_id]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[selection]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[session]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[size]`
- `tests/test_stage_m_crt.py::test_bounded_context_rejected_before_provider[source]`
- `tests/test_stage_m_crt.py::test_canonical_received_wire_hash`
- `tests/test_stage_m_crt.py::test_changed_import_does_not_move_ers_link`
- `tests/test_stage_m_crt.py::test_concurrent_different_selections_assign_revisions`
- `tests/test_stage_m_crt.py::test_concurrent_imports_are_idempotent`
- `tests/test_stage_m_crt.py::test_direct_wire_context_and_untrusted_payload`
- `tests/test_stage_m_crt.py::test_findings_are_advisory_and_provenance_preserving`
- `tests/test_stage_m_crt.py::test_idempotent_versioned_projection`
- `tests/test_stage_m_crt.py::test_links_existing_case_audit_and_idempotency`
- `tests/test_stage_m_crt.py::test_manifest_fails_closed[changes0]`
- `tests/test_stage_m_crt.py::test_manifest_fails_closed[changes1]`
- `tests/test_stage_m_crt.py::test_manifest_fails_closed[changes2]`
- `tests/test_stage_m_crt.py::test_manifest_fails_closed[changes3]`
- `tests/test_stage_m_crt.py::test_manifest_fails_closed[changes4]`
- `tests/test_stage_m_crt.py::test_manifest_fails_closed[changes5]`
- `tests/test_stage_m_crt.py::test_smoke_wire_contract_offline`
- `tests/test_stage_m_crt.py::test_structured_generation_and_closed_unconfigured_boundary`
- `tests/test_stage_m_crt.py::test_wire_manifest_strictness[changes0]`
- `tests/test_stage_m_crt.py::test_wire_manifest_strictness[changes1]`
- `tests/test_stage_m_crt.py::test_wire_manifest_strictness[changes2]`
- `tests/test_stage_m_crt.py::test_wire_manifest_strictness[changes3]`
- `tests/test_stage_m_crt.py::test_wire_manifest_strictness[changes4]`
- `tests/test_vision_radio_executor.py::test_client_uses_root_proof_and_never_worker_sync_as_release`
- `tests/test_vision_radio_executor.py::test_valid_supervisor_proof_is_bound_and_reusable_for_next_session`

## Granice wykonania

Nie zmieniono środowiska Python, zależności, konfiguracji hosta, sekretów ani
usług. Nie używano sudo, sieci, endpointów produkcyjnych ani GPU. Nie wykonano
commita, push, merge lub PR.

Odstępstwo proceduralne: początkowe własne skrypty i logi diagnostyczne zapisano
w `/tmp/p2_*` i `/tmp/p2-*.log`, poza wskazanym worktree. Usunięto te konkretne
pliki; dalsza diagnostyka i wszystkie pozostawione zmiany są w worktree.
Nie były to zmiany konfiguracji ani środowiska. Testy korzystały także ze swoich
istniejących fixture katalogów tymczasowych. Tymczasowe narzędzia diagnostyczne
usunięto po sporządzeniu tego zestawienia; nie są częścią implementacji.
