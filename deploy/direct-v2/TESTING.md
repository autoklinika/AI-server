# Migracja bramki testowej DIRECT-V2

Data: 2026-12-07. Baza snapshotu przed porządkowaniem testów: [5ee1d5e](https://github.com/autoklinika/AI-server/tree/5ee1d5e4a033589c82ef27ed1d19c3a4aa1e0f38).

## Zasada

Cała aktywna kolekcja pytest ma przechodzić bez sztucznych pominięć zależnych od obecności Ollama/ComfyUI. Nie wystarczy wybrana lista zielonych testów. Wycofane funkcje nie są pozytywnie testowane jako istniejące; ich niedostępność jest sprawdzana w aktualnym kontrakcie. Historia Git przechowuje pełne oryginały.

## Aktualne kontrakty

Nowa wspólna fikstura `tests/native_gateway_fixture.py` odtwarza HTTP routera llama.cpp (rejestr, load/unload, sloty, tokenizacja, OpenAI chat/embedding). Korzysta z profili snapshotu, tymczasowych znaczników i syntetycznego klucza. Testowany kod Gateway, scheduler, RM, lease i translacja żądań pozostają rzeczywiste. Dowody tożsamości procesów oraz transport do silnika są zastąpione kontrolowanymi danymi testowymi; nie oznacza to dowodu fizycznej gotowości GPU.

Zachowano m.in. kolejki i priorytety, anulowanie, leasing, blokady, dowody własności i zwolnienia, blokadę po błędzie, rezydencję warm, SSE, natywne profile, Vision, Platform API, Hermes, RAG, WVC, backupy oraz testy domenowe. Niedostępne silniki i nieznane modele nie uzyskują grantów. HTTP 503 po niepewnym przejściu rezydencji musi pozostawić blokadę i właściciela zadania.

Dostosowane moduły (pełny diff jest w Git):

- `tests/test_compatibility_migration.py`
- `tests/test_engine_lifecycle.py`
- `tests/test_gateway_api.py`
- `tests/test_gateway_jobs.py`
- `tests/test_gateway_priority_classes.py`
- `tests/test_gateway_resource_api.py`
- `tests/test_gateway_unified_admission.py`
- `tests/test_gpu_residency.py`
- `tests/test_ollama_gateway_headers.py`
- `tests/test_platform_api_provider.py`
- `tests/test_platform_api_v1.py`
- `tests/test_platform_provider_output_limit.py`
- `tests/test_provider_contracts.py`
- `tests/test_provider_registry_contracts.py`
- `tests/test_resource_evidence_b_dev.py`
- `tests/test_rm_generic_engine_states.py`
- `tests/test_stage_j4_knowledge_api.py`
- `tests/test_stage_l1_production_gate.py`
- `tests/test_stage_n0_accelerators.py`
- `tests/test_stage_p5_automotive_v1.py`
- `tests/test_vision_engine_lifecycle.py`
- `tests/test_vision_production_deploy.py`
- `tests/test_wvc_domain.py`

Walidator `deploy/discord-technical/gate.py` dostosowano do aktualnego warunku wyboru platformy w przechwyconej integracji. Nie zmieniano uruchomionego pluginu ani kodu wykonawczego Gateway.

## Wycofane moduły

| Plik w commit 5ee1d5e | Powód wycofania |
|---|---|
| `tests/test_comfy_residency_extension.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_comfy_rm_amd_workflow_minimal.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_comfyui_boot.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_foto_dispatch_global.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_foto_dispatch_stage28.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_foto_media_patch_stage28.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_foto_prompt_compiler_stage28.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_global_resource_patch.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_hermes_video_dispatch_global.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_video_dispatch_stage26.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_video_dispatch_stage27.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_video_dispatch_stage29.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_video_dispatch_stage30.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_hermes_wideo_media_patch_stage29.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_local_video_generator.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_ltx23_generator.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_ltx23_stage29.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_ltx23_stage30.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_ltx23_telegram_wrapper.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_media_admission.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_media_provider_contracts.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_patch_hermes_discord_queue_voice.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_patch_hermes_global_resource_queue_v4.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_qwen_prompt_compiler_stage27.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_qwen_prompt_compiler_stage29.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_qwen_prompt_compiler_stage30.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_stage27_cutover_contract.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_stage27_no_silent_fallback_marker.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_stage28_cutover_permissions.py` | Wycofane generowanie foto/wideo lub kontrakt wykonawczy ComfyUI. |
| `tests/test_stage_c_deploy_scripts.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_c_hermes_isolated_smoke.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_c_hermes_real_smoke.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_d6_client_bundle.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_d6_preparation.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_d_foundation.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_e_autopilot.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_f_messaging.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_g_recovery.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_h_quarantine.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_i_observability.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_j_gate_recovery.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_j_release_runtime_dependencies.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_o_default_model.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_o_reboot_recovery_minimal.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |
| `tests/test_stage_o_rollback_compat.py` | Zastąpiony protokół instalacji, migracji, recovery lub patchowania wcześniejszych wydań. |

Zachowano testy nadal używanych komponentów z historycznymi nazwami plików. W modułach mieszanych zastąpiono mocki starego runtime i historyczną asercję builda Stage L w CI kontraktem pełnej aktywnej bramki, a przypadki dotyczące wyłącznie dawnego instalatora Stage G, pilota Vision i wznawiania ComfyUI po treningu usunięto z aktywnych zestawów. Nie deklarujemy pokrycia jeden-do-jednego historycznych procedur instalacji, rollbacku i recovery. Oryginały wszystkich tych przypadków można odczytać z powyższej bazy.

## Wynik lokalny

- Pierwotna migracja: Python 3.14.4, 1095 passed, 9 skipped, 27 subtests passed.
- Rewizja RAG/RTX64: Python 3.14.4, 1101 passed, 9 skipped, 27 subtests passed; 6 nowych testów BGE Warm Residency oraz dostosowanie dwóch testów kontekstu RTX. Test JS wskaźnika 64k: PASS. Brak niezaliczonych testów.
- 9 pominięć: `test_stage_p5_bounded_loader.py`, opcjonalne torch i safetensors. Nie są to testy RM, Gateway ani Vision.
- Ostrzeżenia: deprecacja Starlette TestClient i konfiguracji Alembic.
- Pełna kolekcja bez GPU i bez dostępu do produkcyjnego routera; nie wykonano odbioru sprzętowego, cutover ani odtworzenia świeżej instalacji.

## CI

Jedna aktywna procedura `.github/workflows/ai-gateway-tests.yml`: Python 3.14, zależności dev oraz PyYAML do testu CLI Hermesa, składnia bieżących skryptów, kompilacja kodu, składnia JavaScript, test logiki wskaźnika kontekstu i cała aktywna kolekcja `pytest -ra`. Dated snapshot hash gate działa tylko dla gałęzi wydania i jej PR. Nie ma dawnych buildów Stage A–O ani listy wybranych testów. Testy opcjonalne nadal podają jawny powód pominięcia.

To bramka źródłowa. Odbiór fizyczny i sprawdzony rollback wymagają oddzielnego planu; nie wolno utożsamiać zielonego CI z wykonanym wdrożeniem.
