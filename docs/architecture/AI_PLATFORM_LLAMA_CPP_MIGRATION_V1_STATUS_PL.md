# AI Platform — llama.cpp Migration V1 — STATUS

**Data aktualizacji:** 2026-12-05  
**Roadmapa:** ROADMAP.md, v1.0 (LCM-ROADMAP-V1)  
**Stan projektu:** ROADMAP_PROPOSED / APPROVAL_REQUIRED  
**Bieżący etap:** LM0 — NOT_STARTED. Wykonano wyłącznie rozpoznanie do opracowania roadmapy; nie jest to formalny odbiór LM0.
**Zatwierdzenia:** brak zgody na implementację, merge, testy GPU lub produkcję w ramach nowej migracji.

| Etap | Stan | Dowód |
|---|---|---|
| LM0 | NOT_STARTED | Read-only obserwacje zapisane w roadmapie; formalny baseline do przygotowania |
| LM1 | NOT_STARTED | Help b12974 potwierdza część opcji; brak odbioru routera |
| LM2 | NOT_STARTED | Benchmarki Qwen4 dostępne; brak odbioru wszystkich profili |
| LM3 | NOT_STARTED | Istniejący EngineLifecycle w main; brak zmian |
| LM4 | NOT_STARTED | GPU_REUSE_SAFE=NOT_VERIFIED dla nowego runtime |
| LM5 | NOT_STARTED | Macierz klientów do zamrożenia |
| LM6 | NOT_STARTED | Open WebUI niezainstalowane w projekcie |
| LM7 | NOT_STARTED | Brak release candidate |
| LM8 | NOT_STARTED | Brak zgody na cutover |
| LM9 | NOT_STARTED | Ollama pozostaje aktywna |

## Ostatni zweryfikowany stan

- GitHub main: 23dd598b0c7225e84607ff8cf14f5da2f90591d7 (zweryfikowany 05.12; sprawdzać ponownie przy wznowieniu).
- Produkcja: /opt/ai-platform/releases/stage-o-28e3ea214660, z runtime overlay/drop-inami. Nie zakładać zgodności całego effective runtime z main.
- Główny checkout AI-server: feature/granite-router-preview-20261026, cd90254, istniejące zmiany Stage K/Qdrant; nie dotykać.
- RM: odczyt IDLE, active_count=0, queued_count=0, max_concurrency=1. Stan chwilowy, ponownie sprawdzić.
- Brak branch/worktree, PR, zlecenia Codex i modyfikacji produkcyjnej dotyczących tej migracji.
- Znane blokery do rozstrzygnięcia: effective runtime vs main; potwierdzenie recovery Stage K; natywna semantyka routera dla różnych buildów; kompatybilność modeli/embeddingów; fizyczny handoff.

## Następny pakiet

LM0-P01 — audyt read-only i zamrożenie baseline, zgodnie z ROADMAP.md. Warunek startu: zatwierdzenie roadmapy przez właściciela. Nadzorca przygotuje scope na zweryfikowanym main i zleci Codexowi read-only analizę w odizolowanym DEV; sam niezależnie zweryfikuje dowody. Żadnego uruchamiania modeli ani testów GPU w tym pakiecie.

## Rejestr pracy (aktualizować po każdym pakiecie)

| Pakiet | Baza / branch / worktree | Wynik / dowód | Decyzja | Następny krok |
|---|---|---|---|---|
| PLAN | main odczytany 23dd598 | ROADMAP.md + STATUS.md | PROPOSED | Zatwierdzenie roadmapy |

Stany: NOT_STARTED, IN_PROGRESS, READY_FOR_VALIDATION, PASS_DEV, BLOCKED, APPROVAL_REQUIRED, PASS_PROD, DONE. Zapisuj dokładny czas, SHA, ścieżkę raportu, testy i powód BLOCKED. Bez zgody właściciela nie przekształcać gotowości DEV w wdrożenie.

## Prompt do każdej kolejnej rozmowy (kopiuj w całości)

Kontynuujemy projekt AI Platform — llama.cpp Migration V1. Źródło prawdy: /srv/ai-data/platform/llama-cpp-migration-v1/ROADMAP.md oraz STATUS.md w tym samym katalogu na harrypotter-AI-Series. Przeczytaj oba pliki, sprawdź realny stan GitHub, DEV, RM i aktywnych prac. Jeśli dokumenty zostały zatwierdzone i opublikowane w repo, zweryfikuj ich wersję względem lokalnego stanu. Nie zaczynaj projektu od początku i nie powtarzaj zaliczonych testów. Wskaż bieżący etap, pierwszy niezakończony pakiet, dowody PASS/FAIL i rzeczywiste blokery. Pracuj zgodnie z prostym workflow z 14.10.2026: ChatGPT zleca konkretny pakiet, Codex implementuje/testuje w odizolowanym DEV, ChatGPT niezależnie weryfikuje, Codex poprawia tylko potwierdzone błędy. Jeden RM; najpierw natywne funkcje llama.cpp; żadnych dodatkowych schedulerów, koordynatorów i frameworków. Nie używaj brudnego checkoutu. Nie modyfikuj produkcji, nie wykonuj niezatwierdzonych testów sprzętu, nie scalaj main ani nie aktywuj release bez osobnej zgody. Po zakończeniu pakietu zaktualizuj STATUS.md i zapisz dowody. Wznów dokładnie od pierwszego niezamkniętego, zatwierdzonego pakietu.


