# RM Multi-GPU V1 — P5 production acceptance, 2026-12-08

**Odbiór produkcyjny P5.1–P5.5: PASS w uzgodnionym zakresie.**
P5.6: lokalny audyt i kompletna kolekcja CI PASS; końcowa bramka GitHub to
pozytywny workflow platform-ci i scalenie tego PR do main po zgodzie operatora.
Stan tej bramki potwierdza sam PR i historia main, nie przewidywanie wyniku.
Produkcja pozostaje RUNNING. Bez kolejnego wdrożenia lub restartu.

## Stan wykonawczy

- Jeden istniejący RM/scheduler, kolejki per GPU, pojemność 2,
  jeden aktywny slot i maksymalnie jeden rezydentny model na router.
- Dwa natywne llama.cpp b12974: ROCm0 (Radeon, port 11437) i CUDA0
  (RTX, port 11438), oba localhost. Gateway port 11435; istniejące API.
- Template ai-llama@.service i per-instance drop-iny, oba routery enabled.
  Historyczny pojedynczy router i autostart Ollamy disabled.
- Rejestr produkcyjny z 4+3 profilami i zweryfikowanymi bindingami PCI;
  przykładowy rejestr w repo nadal disabled/unverified z placeholderami.
  Nie kopiować go bezpośrednio do produkcji.
- Qwen4 Radeon lazy-mode=on; Qwen4 RTX ma zachowany publiczny ID 32k,
  rzeczywisty kontekst 65536. Warm residency RTX dla Qwen4 lub BGE,
  zgodnie z jednym modelem na router. Context shift wyłączony.
- Vision/RADIO zachowuje globalną wyłączność, UPS globalną blokadę
  admission. Brak nowego schedulera, rozdzielania modelu między GPU,
  Ollamy, ComfyUI i dodatkowych usług inferencji.
- Przy odtworzeniu hosta zachować rzeczywiste konto wykonawcze Gateway,
  którego nie wolno bez sprawdzenia zastąpić placeholderem operatora
  z szablonu. Stage K odczytuje wyłącznie flagę akceptacji BGE z aktywnego
  Gateway, z kontrolą UID i inkarnacji procesu. Brak dostępu = FAIL.
  Prywatny direct-v2.env i native-api-key pozostają root:root 0600,
  zabezpieczone w szyfrowanym age bundle. Nie publikować ich w Git.

## Odbiór

| Bramka | Wynik |
|---|---|
| P0–P3.3 | PASS; zaakceptowana baza i implementacja |
| P3.4 | 12/12 funkcjonalne PASS; zob. P3.4-FUNCTIONAL-ACCEPTANCE.md |
| P4 | 382/382 CPU/mock, 6/6 par, kontrolowany restart/cleanup PASS |
| P5.1 | Snapshot 155 źródeł + 14 krytycznych plików, candidate 27/27, preflight PASS |
| P5.2 | 27/27 trwała instalacja, systemd/autostart PASS |
| P5.3 | Native inventory 4+3, RADIO global, maintenance 503, Gateway open i 12 usług/timer PASS |
| P5.4 | Lokalny smoke obu Qwen4, BGE 1024, właściwy binding i warm BGE; 7/7 lokalnych prób klientów PASS |
| P5.5 | Daily/weekly, pełny restore Knowledge/ERS/Hermes/adapterów i szyfrowane sekrety PASS |
| P5.6 lokalnie | 155/155 plików źródłowych zgodnych z produkcją, 27/27 candidate, 26 jawnych celów instalacji, Stage K zgodny; syntax i gauge PASS |
| P5.6 testy | 1418 passed, 9 skipped, 27 subtests passed, 11 warnings; exit 0 |

P5.4: Telegram middleware, oba OCR, WVC synthetic, Platform API, Knowledge,
Discord; bez zewnętrznego transportu wiadomości. Open WebUI HTTP i
produkcyjny Gateway PASS; pełny upload/retrieval/RAG PDF odebrany w P3.4.
Vision odbiór w P3.4/P4, bez ponawiania fizycznej inspekcji w P5.
P5.5: weekly 20261208T173913Z, config 20261208T173932Z, zakończony
18:45:52 CET; 12283 odtworzone wektory, produkcyjny Qdrant bez zmian,
RAG Qwen4 Radeon, 26 plików config (12/12 nowych). Hermes SQLite 5/5,
adaptery 2/2. Manualny zaszyfrowany backup 20261208T162015Z, schema 3,
8 źródeł, 2/2 nowych sekretów, offline verification PASS.
Monitor PASS, zero issues, trzy istniejące timery aktywne.
Stage K dwa błędy walidatora usunięte bez modyfikacji Gateway/RM.
Pierwotne FAIL zachowano w dowodach.

## Granice odbioru

- Fizyczne odłączenie eGPU, zanik zasilania UPS, wymuszony crash GPU
  i trzecia karta nie były wykonywane; odpowiednie przypadki CPU/mock.
- Fizyczny restart całego hosta i instalacja od zera NOT RUN; kontrolowany
  restart usług i autostart zweryfikowane.
- Fizyczne odszyfrowanie YubiKey NOT RUN; automatyzacja szyfrowania
  sekretów pozostaje manualna. Historyczna kwarantanna retencji
  oczekuje na osobne porządki, nie blokuje monitoringu.
- InfoTAB backend raportuje nowe klucze poprawnie; jego osobne firmware
  pozostaje przygotowane, bez build/OTA/merge w tym projekcie.
- Dziewięć pominiętych testów wymaga opcjonalnych torch/safetensors.
  Nie usuwano testów ani nie zmieniano kryteriów CI.

## Dowody i rollback

Dowody wykonawcze pozostają na AI Platform. Repo zawiera podsumowania,
niesekretne szablony i źródła, nie prywatne logi ani archiwa sekretów.
Snapshot DIRECT-V2 2026-12-07 i jego datowany manifest pozostają historycznym
punktem odniesienia; aktualny release zawiera późniejsze zatwierdzone zmiany.
Rollback wymaga kontrolowanego okna, zatrzymania admission, dowodów ownership,
weryfikacji snapshotu i zachowania zabezpieczeń; nie usuwać markerów recovery.
Patrz [P5-PACKAGE.md](P5-PACKAGE.md) i [ROADMAP.md](ROADMAP.md).
