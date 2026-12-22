# Git — kwalifikacja historycznych gałęzi i PR

22.12.2026 · migawka przed utworzeniem PR etapów A/B/C · main `80725773c81569434c18227ee47ee2d1874cfa93`

## Metoda

Pobrano wszystkie trzy strony listy gałęzi GitHub (204), listę otwartych PR (25), ich head/base oraz lokalny wykaz worktree. Dla każdej gałęzi użyto dokładnego zdalnego SHA i odczytowej kontroli przodka w lokalnym Git. Status UNMERGED oznacza brak relacji ancestor względem main, a nie automatycznie nowy użyteczny kod (np. squash merge wymaga osobnego sprawdzenia). Nie wykonywano fetch, checkout, reset, prune, clean, delete ani merge.

| Klasa | Liczba | Decyzja |
|---|---:|---|
| MERGED_CANDIDATE | 98 | KANDYDAT do późniejszego usunięcia zdalnego refu po ponownej weryfikacji |
| MERGED_WORKTREE | 18 | KEEP — aktywna lub historyczna lokalna kopia robocza |
| MERGED_RETAINED_REF | 1 | KEEP — ref wydania/archiwalny |
| UNMERGED | 85 | KEEP — ustalić wartość i pochodzenie unikatowej historii |
| UNKNOWN | 1 | KEEP — obiektu dokładnego SHA nie ma w lokalnym Git |
| MAIN | 1 | KEEP |
| **Razem** | **204** | **0 usuniętych** |

52 gałęzie mają odpowiadające lokalne worktree; 18 jest już przodkami main, a 34 nie. Otwarty PR #229 jest nowym dokumentacyjnym PR, którego head nie znajdował się w lokalnym Git podczas odczytu. Wszystkie 24 starsze otwarte PR mają head niebędący przodkiem main. Nie zamknięto żadnego wyłącznie na podstawie wieku. Nowe PR A/B/C powstały po migawce; są KEEP.

## Otwarte PR w migawce

| PR | Kwalifikacja |
|---|---|
| #229 | KEEP — aktywny PR dokumentacyjny |
| #215 | KEEP — head nie jest przodkiem main |
| #202 | KEEP — head nie jest przodkiem main |
| #201 | KEEP — head nie jest przodkiem main |
| #200 | KEEP — head nie jest przodkiem main |
| #198 | KEEP — head nie jest przodkiem main |
| #197 | KEEP — head nie jest przodkiem main |
| #196 | KEEP — head nie jest przodkiem main |
| #194 | KEEP — head nie jest przodkiem main |
| #193 | KEEP — head nie jest przodkiem main |
| #192 | KEEP — head nie jest przodkiem main |
| #191 | KEEP — head nie jest przodkiem main |
| #190 | KEEP — head nie jest przodkiem main |
| #189 | KEEP — head nie jest przodkiem main |
| #188 | KEEP — head nie jest przodkiem main |
| #187 | KEEP — head nie jest przodkiem main |
| #186 | KEEP — head nie jest przodkiem main |
| #185 | KEEP — head nie jest przodkiem main |
| #184 | KEEP — head nie jest przodkiem main |
| #183 | KEEP — head nie jest przodkiem main |
| #182 | KEEP — head nie jest przodkiem main |
| #181 | KEEP — head nie jest przodkiem main |
| #180 | KEEP — head nie jest przodkiem main |
| #178 | KEEP — head nie jest przodkiem main |
| #177 | KEEP — head nie jest przodkiem main |

W pierwszej kolejności przeglądać stos Magazyn (13 powiązanych PR), RM MultiGPU oraz dokumentacyjne propozycje. Nie zamykać pojedynczych PR ze stosu bez ustalenia zależności head/base. Granite #182 pozostawić w spokoju; lokalny checkout ma niezapisane zmiany. Wszystkie nowe PR w toku pozostają poza cleanupem.

## Kandydaci (wyłącznie zdalne refy)

Poniżej gałęzie z udowodnioną relacją ancestor do main, bez lokalnego worktree, bez roli head/base otwartego PR, bez oznaczenia protected i bez prefiksów release/backup/archive/sync. To nie jest lista autoryzacji do usunięcia: przed zmianą potwierdzić aktualny SHA, brak nowych powiązań PR, potrzeb retencji, zależności od nazw w dokumentacji i brak unikatowego stanu lokalnego. Usuwanie zdalnego refu wymaga oddzielnej zgody; nie usuwać lokalnych gałęzi i worktree automatycznie.

| Gałąź | HEAD w migawce (12 znaków) |
|---|---|
| `agent/advisory-operator-view-stage2` | `7e07dab9c925` |
| `agent/ai-advisory-no-alerts-stage1` | `a63ba37aaf81` |
| `agent/autopilot-eh-control` | `7a4d9317565e` |
| `agent/autopilot-telegram-discovery` | `7b43994b1644` |
| `agent/discord-technical-rag` | `4d7dd05ec4dc` |
| `agent/gui-0-foundation` | `d8d8411bf018` |
| `agent/gui-01-knowledge` | `6336063d9adb` |
| `agent/gui-agents-live` | `13c2097ac113` |
| `agent/gui-benchmark-details` | `7af0eae4c684` |
| `agent/gui-benchmarks` | `6097968093fb` |
| `agent/gui-ers-workspace` | `bb902c6136ca` |
| `agent/gui-flight-recorder` | `d31ec81f94ed` |
| `agent/gui-incident-timeline` | `3ba624128d68` |
| `agent/gui-knowledge-history` | `2f7e9fc47a52` |
| `agent/gui-knowledge-source-viewer` | `197ce43ec336` |
| `agent/gui-logs-v1` | `3b80fa0740e4` |
| `agent/gui-operations-live` | `8b75149b9245` |
| `agent/gui-original-source-viewer` | `a2961393cdc2` |
| `agent/gui-polish-ai` | `3a136f635d5b` |
| `agent/gui-pwa-cache-refresh` | `15fbc071b69f` |
| `agent/gui-source-fullscreen` | `d327b9d1576d` |
| `agent/gui-system-map` | `14c79b7fabe5` |
| `agent/qwen-semantic-benchmark` | `1d774e6576e3` |
| `agent/stage-e` | `71d88175a428` |
| `agent/stage-f` | `1c2708b1d7b5` |
| `agent/stage-h` | `7f675fa03f3d` |
| `agent/stage-i` | `58118ef99405` |
| `agent/stage-j` | `675872d16df4` |
| `agent/stage-l` | `92da3eb19200` |
| `agent/stage-m` | `8e6d21eff33d` |
| `agent/stage-n0` | `1a00ffdf036b` |
| `agent/stage-o1-conversation` | `b1cc6c576a59` |
| `agent/telemetry-alert-v2-contract-fix` | `8c1625caf4f0` |
| `agent/telemetry-corestate-extension-stage1` | `7deab2feb783` |
| `chore/stage-i-privilege-bridge` | `72083ff824c2` |
| `chore/stage-k-yubikey-recovery` | `75acd4ff672f` |
| `chore/stage-l-root-bridge` | `52a774f8a370` |
| `chore/work-status-v1-v10-20261215` | `df30ff8af489` |
| `cleanup/production-sync-20261020` | `e519ae8902da` |
| `docs/ai-control-center-gui-architecture` | `95ba60d0e542` |
| `docs/architecture-external-accelerator` | `142327b2c9bf` |
| `docs/hermes-discord-voice-20260912` | `d0c5a31b1751` |
| `docs/open-webui-native-v1-p6-ecu-expert-20261210` | `1b0a76e5ba18` |
| `docs/open-webui-native-v1-roadmap` | `63b5ec02dd68` |
| `docs/qwen4-ecu-expert-training-v1` | `73ede176fcae` |
| `docs/qwen4-training-source-audit-v1.1` | `4bd417481149` |
| `docs/qwen4-training-t1-v1.2` | `2f02ce690d16` |
| `docs/qwen4-training-t2a-v1.3` | `30e2e699f412` |
| `docs/rm-multi-gpu-v1` | `23dd598b0c72` |
| `docs/rm-multigpu-v1-p0-acceptance` | `0e70911a9151` |
| `docs/rm-multigpu-v1-p1-acceptance` | `5298cf965fcc` |
| `docs/rm-multigpu-v1-p3-package` | `183b9dce7719` |
| `docs/stage-d0-closeout` | `09e9f28227df` |
| `docs/stage-d-complete-20260922` | `14c487c3a4dd` |
| `feat/hermes-discord-queue-status` | `7c7b276d6e50` |
| `feat/hermes-i2v-quality-stage30` | `f4a9ff349fce` |
| `feat/stage-d0-foundation` | `73061bb8d5fa` |
| `feat/telegram-global-queue-status` | `0e3f133d3059` |
| `fix/autopilot-ci-registration-race` | `7716d354d809` |
| `fix/autopilot-disable-legacy-systemd` | `8a72aa1fdb64` |
| `fix/autopilot-privilege-bridge` | `5301c667c8ba` |
| `fix/autopilot-rc-capture-and-stale-reason` | `5e2ea5165fbd` |
| `fix/autopilot-readonly-preflight-resume` | `a7ae5a77595b` |
| `fix/autopilot-resilient-ci` | `b7d4d09592ed` |
| `fix/autopilot-resilient-ci-v2` | `7f5476525c0b` |
| `fix/autopilot-resilient-ci-v3` | `7f5476525c0b` |
| `fix/autopilot-safe-self-retry` | `edd3ff26e214` |
| `fix/autopilot-stage-e-evidence-boundary` | `883ecb3f2f89` |
| `fix/autopilot-tmux-launcher` | `f9cff0efb6b1` |
| `fix/discord-gate-inplace-plugin` | `1608e670febd` |
| `fix/gui-incident-detail` | `d83cd206bc02` |
| `fix/gui-js-syntax` | `0ea4921d54ac` |
| `fix/privilege-bridge-invocation` | `abb71323b12b` |
| `fix/root-bridge-merged-sha` | `f3f8d2efaf80` |
| `fix/stage-j-gateway-postgres-runtime` | `88a6b91701ea` |
| `fix/stage-j-production-gate-hardening` | `382b331f457b` |
| `fix/stage-k-autofs-monitor-20261004` | `b506cbcd562e` |
| `fix/stage-l-storage-verify` | `a86f98563a1d` |
| `fix/stage-o1-live-drift-guard` | `1ef3f2698f5d` |
| `fix/stage-o1-universal-quality-gate` | `d07a9cd5a288` |
| `fix/stage-o-ers-platform-api` | `82fcb764453c` |
| `fix/stage-o-o1-rollback-contract` | `48bae85713bc` |
| `fix/stage-o-rollback-compat` | `93a334da160b` |
| `fix/stage-o-rollback-smoke-compat` | `434bed6449f7` |
| `stage-c/provider-abstraction` | `ed49c31b2f0c` |
| `stage-j/knowledge-service-foundation` | `30d9c381392f` |
| `stage-j2/embedding-benchmark` | `47b697f30138` |
| `stage-j3/canonical-ingestion` | `afe57c42dc4e` |
| `stage-j3/postgres-fk-fix` | `adee89e66537` |
| `stage-p1/golden-dataset-expansion-v1` | `2643a559189f` |
| `stage-p2/benchmark-runners-v1` | `23edffd42072` |
| `stage-p3/baseline-completion-v1` | `3e4bca636a80` |
| `stage-p3/baseline-v1` | `c2e060a65923` |
| `stage-p3/production-closeout-v1` | `0977767357d2` |
| `stage-p4/benchmark-runtime-profile-v1` | `a49859a8b56e` |
| `stage-p4/gptoss-harmony-structured-v1` | `aaa09a7935a6` |
| `stage-p4/llm-comparative-benchmark-v1` | `099be9cb5bb3` |
| `stage-wvc-adapter-routing-20261004` | `d330178a12aa` |

## Odbiór

Inwentaryzacja i klasyfikacja zamknięte; cleanup destrukcyjny NOT_RUN. Zachowano wszystkie niescalone commity i otwarte PR, bez zmian produkcyjnych. Dokument stanowi kolejkę decyzji, nie skrypt wykonawczy.

## Uzupełnienie kwalifikacji — ponowny odczyt 22.12.2026

Po powstaniu PR A/B/C GitHub zawiera 207 gałęzi i 28 otwartych PR. Wszystkie 98 wcześniej wskazanych kandydatów nadal ma ten sam prefiks HEAD, nie jest protected i nie jest head/base otwartego PR. Odczyt lokalnych refów, worktree i tagów nie wykazał dodatkowych rozbieżności dla tej grupy. Wyszukanie nazw w aktualnym README i docs wykazało 12 odniesień tekstowych (konserwatywne HOLD, nawet jeżeli część jest wyłącznie historyczna):

- `agent/stage-m` — DOC_REFERENCE
- `cleanup/production-sync-20261020` — DOC_REFERENCE
- `feat/hermes-discord-queue-status` — DOC_REFERENCE
- `feat/hermes-i2v-quality-stage30` — DOC_REFERENCE
- `feat/stage-d0-foundation` — DOC_REFERENCE
- `stage-c/provider-abstraction` — DOC_REFERENCE
- `stage-j/knowledge-service-foundation` — DOC_REFERENCE
- `stage-j2/embedding-benchmark` — DOC_REFERENCE
- `stage-j3/canonical-ingestion` — DOC_REFERENCE
- `stage-p2/benchmark-runners-v1` — DOC_REFERENCE
- `stage-p3/baseline-completion-v1` — DOC_REFERENCE
- `stage-p3/baseline-v1` — DOC_REFERENCE

**86** kandydatów bez wykrytych zależności dokumentacyjnych, **12** HOLD do przeglądu odnośników. Stanowi to wstępną kwalifikację do późniejszego usunięcia wyłącznie zdalnych refów; przed wykonaniem ponownie potwierdzić pełny SHA, brak nowych powiązań oraz decyzję operatora. Żadnego refu nie usunięto.

## Wykonanie zaakceptowanego cleanupu — 22.12.2026

Po zgodzie operatora ponownie potwierdzono dokładne SHA 86 refów, relację ancestor do main, brak ochrony i zależności otwartych PR, brak worktree, rozbieżności lokalnych refów, tagów i odniesień dokumentacyjnych. GitHub i `ls-remote` zgodne. Atomic dry-run: 86/86, rc=0. Następnie jedna transakcja atomowa z lease dla każdego dokładnego SHA: rc=0, 86 potwierdzeń usunięcia. Weryfikacja niezależna przez GitHub: 207 → 121 gałęzi, 86/86 usuniętych, 0 innych refów usuniętych, 28 otwartych PR bez zmian, main bez zmian. Nie usuwano lokalnych branchy ani worktree, nie wykonywano merge, checkout, reset, prune ani zmian runtime. Dwanaście odłożonych refów pozostaje zachowanych.

Poniżej pełne SHA usuniętych refów dla zachowania identyfikowalności; ich commity pozostają osiągalne z main.

| Usunięty ref zdalny | Pełny HEAD przed usunięciem |
|---|---|
| `agent/advisory-operator-view-stage2` | `7e07dab9c925624a9c5239855e274b609fd5f63a` |
| `agent/ai-advisory-no-alerts-stage1` | `a63ba37aaf81d4bf78b5622bba5921b00d303740` |
| `agent/autopilot-eh-control` | `7a4d9317565eaf5f9aaac0297054cbac058c97e4` |
| `agent/autopilot-telegram-discovery` | `7b43994b1644763db24e9081b4ac2542349a034b` |
| `agent/discord-technical-rag` | `4d7dd05ec4dc0093963f751c47c4cca834a54b4e` |
| `agent/gui-0-foundation` | `d8d8411bf018d072cb7313d919e5f9f2fe0ce71e` |
| `agent/gui-01-knowledge` | `6336063d9adb7c22590cab7ad2af035869d20e88` |
| `agent/gui-agents-live` | `13c2097ac1136f21c4b4c36c5f054a488f858632` |
| `agent/gui-benchmark-details` | `7af0eae4c684cad3fa773fd0505b4df350c46be7` |
| `agent/gui-benchmarks` | `6097968093fb3ff00217922b0e7f3ce1788b47ef` |
| `agent/gui-ers-workspace` | `bb902c6136ca3f68e5faee44814ec64172533440` |
| `agent/gui-flight-recorder` | `d31ec81f94edad211ab9f5e5931dd60a8e017bee` |
| `agent/gui-incident-timeline` | `3ba624128d68bdc5b606e5f52f99f9e72ecf43f8` |
| `agent/gui-knowledge-history` | `2f7e9fc47a529746226d73600181ca91c495852a` |
| `agent/gui-knowledge-source-viewer` | `197ce43ec336b399acfe842933713107e7b7f800` |
| `agent/gui-logs-v1` | `3b80fa0740e45aad0cc916069572f40cca7169ba` |
| `agent/gui-operations-live` | `8b75149b9245fbedb02ded584e594e277519c1e5` |
| `agent/gui-original-source-viewer` | `a2961393cdc2e9fe0fd93e1a7abfdd209c06077f` |
| `agent/gui-polish-ai` | `3a136f635d5bb3189488d7095513afa1f93e1f8f` |
| `agent/gui-pwa-cache-refresh` | `15fbc071b69f20a9a58704656ff5c02f9dad07d9` |
| `agent/gui-source-fullscreen` | `d327b9d1576d4cc160ced7a4fc1e68d091fc5948` |
| `agent/gui-system-map` | `14c79b7fabe5df8c45f9dd2c7a87c30d0043f508` |
| `agent/qwen-semantic-benchmark` | `1d774e6576e35cb893c0e2b4185efb74329f9ea2` |
| `agent/stage-e` | `71d88175a428a14b61753f1c22150b5eac52dd2c` |
| `agent/stage-f` | `1c2708b1d7b54239d6076dea6931f9b54cefcaa4` |
| `agent/stage-h` | `7f675fa03f3d4cb5e821612877be8827ea014156` |
| `agent/stage-i` | `58118ef99405e6179c841b18d7cf81bad408bde6` |
| `agent/stage-j` | `675872d16df413f03546bfca68b2d6e483056e14` |
| `agent/stage-l` | `92da3eb19200ecd0881a11dd3a361cebc77f963d` |
| `agent/stage-n0` | `1a00ffdf036be4ceb4ff6cb712ca74842e8bde58` |
| `agent/stage-o1-conversation` | `b1cc6c576a59b67a89175a93ac7d34460c5e5bc9` |
| `agent/telemetry-alert-v2-contract-fix` | `8c1625caf4f0040e29e0f777b2acadc99e06fe6c` |
| `agent/telemetry-corestate-extension-stage1` | `7deab2feb783c459961b7c4de9fa76ab5ba43d3e` |
| `chore/stage-i-privilege-bridge` | `72083ff824c237d3a057057659c18fcd1f61d16a` |
| `chore/stage-k-yubikey-recovery` | `75acd4ff672f6cdd128d564fa7a9616e3f1581e5` |
| `chore/stage-l-root-bridge` | `52a774f8a3708bae69a82d6dffbfdd2d0f6be3b4` |
| `chore/work-status-v1-v10-20261215` | `df30ff8af4896e44ee2b1cb448a26d9a7384b388` |
| `docs/ai-control-center-gui-architecture` | `95ba60d0e542fa2da7393769de63857615267410` |
| `docs/architecture-external-accelerator` | `142327b2c9bf0137a3ecf92e21f8c5640bd88cf4` |
| `docs/hermes-discord-voice-20260912` | `d0c5a31b17516fbdf5baeac153ea949b7eed0e12` |
| `docs/open-webui-native-v1-p6-ecu-expert-20261210` | `1b0a76e5ba18b751991e8d16ae74499fb81f60a2` |
| `docs/open-webui-native-v1-roadmap` | `63b5ec02dd68b5b0ec1cb50cf56e282372316f72` |
| `docs/qwen4-ecu-expert-training-v1` | `73ede176fcae2a3c4c87ad06840a33d9901ee2d1` |
| `docs/qwen4-training-source-audit-v1.1` | `4bd417481149d6f84504ef70d37ef9755cb22fb6` |
| `docs/qwen4-training-t1-v1.2` | `2f02ce690d1662395f2bde1bfc616fe9cd29d84f` |
| `docs/qwen4-training-t2a-v1.3` | `30e2e699f412c88e98abdb8e5a32251931ce4a0d` |
| `docs/rm-multi-gpu-v1` | `23dd598b0c7225e84607ff8cf14f5da2f90591d7` |
| `docs/rm-multigpu-v1-p0-acceptance` | `0e70911a91513890a65b311f06f69aa2b670cf9e` |
| `docs/rm-multigpu-v1-p1-acceptance` | `5298cf965fcc977dd873424996c65ba50e35f666` |
| `docs/rm-multigpu-v1-p3-package` | `183b9dce77193c2342b5504f65b685df8714682b` |
| `docs/stage-d0-closeout` | `09e9f28227dfb8af0026a06e516b9263a1858d00` |
| `docs/stage-d-complete-20260922` | `14c487c3a4dd137af492b5011a69f3a14b2b619f` |
| `feat/telegram-global-queue-status` | `0e3f133d30593c085a59ffd134a8155f04e806b8` |
| `fix/autopilot-ci-registration-race` | `7716d354d80968e06fa2a6b6b47d0c3fa49c8fed` |
| `fix/autopilot-disable-legacy-systemd` | `8a72aa1fdb64fccbba9836bd2eeb62235f6c3560` |
| `fix/autopilot-privilege-bridge` | `5301c667c8ba37c461cb8c8f91a86c5fa012b865` |
| `fix/autopilot-rc-capture-and-stale-reason` | `5e2ea5165fbdf4b792d13febb21cad21c040416c` |
| `fix/autopilot-readonly-preflight-resume` | `a7ae5a77595b03ca163c0a07f89d6de7ebd8398f` |
| `fix/autopilot-resilient-ci` | `b7d4d09592ed575c2056c1b7f5db9b7584da6cc5` |
| `fix/autopilot-resilient-ci-v2` | `7f5476525c0b700a753d67f7de5b8ef390c2f8e1` |
| `fix/autopilot-resilient-ci-v3` | `7f5476525c0b700a753d67f7de5b8ef390c2f8e1` |
| `fix/autopilot-safe-self-retry` | `edd3ff26e2148b251c1a28b4be208ddd48a674fe` |
| `fix/autopilot-stage-e-evidence-boundary` | `883ecb3f2f89ec0dfa633fe301e891bad3569975` |
| `fix/autopilot-tmux-launcher` | `f9cff0efb6b170aedb03cea7e225d7e1c336598b` |
| `fix/discord-gate-inplace-plugin` | `1608e670febd0afdd7bad696bf3ec5ba98e9dff3` |
| `fix/gui-incident-detail` | `d83cd206bc02875d3d2f90b63281af4359a5772c` |
| `fix/gui-js-syntax` | `0ea4921d54acd678fbe1c613a3df3f31da26d0fa` |
| `fix/privilege-bridge-invocation` | `abb71323b12be12af520c5624b6884183cca20e7` |
| `fix/root-bridge-merged-sha` | `f3f8d2efaf80b63b081ac4098d6902a07aa45063` |
| `fix/stage-j-gateway-postgres-runtime` | `88a6b91701ea85cca98d495293bfedf104cb5763` |
| `fix/stage-j-production-gate-hardening` | `382b331f457b37a1664c9411a60b1188c59eade3` |
| `fix/stage-k-autofs-monitor-20261004` | `b506cbcd562ecdc3a2ad58f5cf4db337a820cb0c` |
| `fix/stage-l-storage-verify` | `a86f98563a1dab64cc851981b41f5071b3feb1af` |
| `fix/stage-o1-live-drift-guard` | `1ef3f2698f5d72275ddc623f7077f5ed3a283584` |
| `fix/stage-o1-universal-quality-gate` | `d07a9cd5a288efa29519e1f7e1ea6bdc9b8ef3aa` |
| `fix/stage-o-ers-platform-api` | `82fcb764453c18a51c4525cbd5f94f5f97ce8529` |
| `fix/stage-o-o1-rollback-contract` | `48bae85713bc3a37b54db41cc8f89388b762991b` |
| `fix/stage-o-rollback-compat` | `93a334da160b7c9fb1f571a75cae81e71232e1d8` |
| `fix/stage-o-rollback-smoke-compat` | `434bed6449f75566a28950e5cc07e49e320e0f06` |
| `stage-j3/postgres-fk-fix` | `adee89e6653736f64be5ef2b77aa2948617c66bf` |
| `stage-p1/golden-dataset-expansion-v1` | `2643a559189f8822bb37949bab2c7e040f43ab72` |
| `stage-p3/production-closeout-v1` | `0977767357d2306741035e8675882337028d590e` |
| `stage-p4/benchmark-runtime-profile-v1` | `a49859a8b56eb11304650e4fd8d7973f1c70a4f8` |
| `stage-p4/gptoss-harmony-structured-v1` | `aaa09a7935a6a7391810debce119d09718106112` |
| `stage-p4/llm-comparative-benchmark-v1` | `099be9cb5bb3c4dac551ffa437d46a18bcfde90f` |
| `stage-wvc-adapter-routing-20261004` | `d330178a12aa29768e12e41cf78331959ecc7bd0` |
