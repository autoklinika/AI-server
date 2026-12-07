# P0 — odbiór techniczny i zamrożenie DIRECT-V2

Data: 2026-12-07. Status: **odbiór techniczny PASS; formalne zamknięcie P0 po akceptacji zakresu P1 przez operatora.** Bez zmian kodu wykonawczego i bez rozpoczęcia fizycznych prób P1.

## Zweryfikowana baza

- Baza źródłowa produkcji: `14cd490f974d54f179c142cfbd2f16b0d50f9610` (main, PR #203 i #204).
- GitHub Actions: PASS, run [47869769076](https://github.com/autoklinika/AI-server/actions/runs/47869769076). Poprzedni odbiór 1101 passed, 9 skipped, 27 subtests passed; pełnego zestawu nie uruchamiano ponownie w audycie.
- Ponowne porównanie SHA-256: 216/216 plików manifestu w bazowym Git; 155/155 aktywnych źródeł, bez dodatkowych lub brakujących plików Python. Wszystkie 22 sprawdzone pozatestowe pliki przejętych integracji zgodne.
- Rejestr modeli zgodny SHA-256; siedem sekcji profili i wszystkie klucze zgodne z wzorcem. b12974 / 72a780e6a, Vulkan, jedna instancja, models-max=1, no-models-autoload, parallel=1, split-mode=none, fit=off, context shift wyłączony w profilach generatywnych.
- Qwen4 RTX i Radeon: 65536 tokenów; publiczny identyfikator RTX z historycznym 32k pozostaje niezmieniony. Warm Residency: Qwen4 RTX i BGE. Open WebUI: 11/11 zapisanych ustawień RAG zgodnych, w tym batch 8 i concurrent requests 1.
- Dwie rzeczywiste karty: Radeon 890M, 96 GiB wydzielonej pamięci; RTX 5060 Ti 16 GiB. System widzi ok. 30 GiB ogólnego RAM. Nie sumować dostępnej pamięci Vulkan z RAM hosta.
- Stan po snapshot: RM IDLE, active=queued=leases=0, maintenance=false, recovery=false, brak rezydentnego modelu i blokady UPS. Gateway, llama.cpp, Open WebUI, Qdrant: zdrowe endpointy; PostgreSQL przyjmuje połączenia. Hermes, Magazyn, WVC, Vision/RADIO, obserwator i koordynator UPS pozostają w obecnej konfiguracji. Stage K: daily, weekly, restore validation, monitor PASS.

## Zamrożenie i rollback

Prywatne archiwum root-only utworzono i zweryfikowano niezależnym skryptem operatora; potwierdzony zapis P0_VERIFY_PASS o 18:21 CET. Archiwum: 139520000 bajtów; wszystkie zapisane sumy kontrolne PASS, 155/155 źródeł z wnętrza archiwum, rejestr modeli PASS, 4/4 krytyczne pliki zgodne z produkcją, tar compare PASS. Prywatne ścieżki, hashe archiwum z konfiguracją i dane uwierzytelniające nie są publikowane.

Archiwum obejmuje kod i binaria DIRECT-V2, profile modeli, potrzebne unity/drop-iny, konfigurację i własne integracje w zakresie P1. Nie jest pełnym backupem hosta, wag ani baz. Dane pozostają chronione istniejącym Stage K. Pierwszą niekompletną próbę odrzucono (błąd dekodowania liczbowej wartości SQLite); poprawioną funkcję odczytu przetestowano na 11 ustawieniach, a snapshot ponownie utworzono i zweryfikowano. Nie odtwarzano fizycznie produkcji podczas P0.

Plan okna serwisowego: zatrzymać dopływ pracy klientów i timer analizy; sprawdzić RM/lease/UPS i doprowadzić do kontrolowanego zakończenia zadań. Zatrzymać Gateway przed oryginalnym routerem, uwzględniając zależności systemd: Gateway wymaga llama.cpp, RADIO i bramki eGPU; RADIO wymaga obserwatora; analiza wymaga Gateway. Nie zmieniać polityki eGPU i nie zatrzymywać UPS. Przed alternatywną instancją potwierdzić brak starego właściciela GPU. W razie niepowodzenia najpierw zakończyć wyłącznie instancje testowe i zweryfikować stan własności, następnie przywrócić wyłącznie zmienione pliki i unity z archiwum, usunąć znane pliki testowe, przywrócić kolejność zależności i pierwotny stan usług. Przy niepewnym cleanup zachować blokadę, nie kasować markerów recovery. Po rollback zweryfikować kod i konfigurację, stan RM, UPS, wszystkie wymagane usługi i ścieżki klientów. Faktyczna walidacja przywrócenia produkcji w P1.

## Istniejące kontrakty do zachowania

| Ścieżka | Ustalenie |
|---|---|
| Open WebUI chat, RAG/BGE | Gateway OpenAI-compatible /v1, statyczny profil modelu. |
| Hermes | Gateway /clients/hermes/v1 oraz Platform API conversation; Radeon Qwen4; istniejący lease helper. |
| WVC | /clients/ventilation; wymuszenie modelu, brak dopuszczenia bezpośredniego bypassu w aktywnym kodzie. |
| Magazyn | AMD OCR /api/chat; RTX OCR /clients/magazyn-rtx/v1/chat/completions, rezerwacja przed inferencją. |
| Knowledge i Platform API | Istniejący GatewayLLMAdapter i scheduler, również własne punkty acquire. |
| Vision/RADIO | Wspólny RM i zewnętrzne lease/use; istniejący supervisor, obserwator i dowody własności. |
| InfoTAB | Monitoruje systemd, Docker, sysfs i nvidia-smi; nie konsumuje agregatów RM w sprawdzonym kodzie. |

PriorityScheduler ma jeden globalny heap, słownik active, release_guard i istniejące priorytety/FIFO; GPUResidency oraz native HTTP client są singletonami. NativeModels.resolve już rozwiązuje model i profil. AcceleratorRegistry obsługuje wiele deklaracji, ale produkcja używa local-primary. Wykorzystać te komponenty, nie tworzyć następcy RM. Obecne dowody native identity zakładają router + maksymalnie jeden child. Generic llm lease nie deklaruje konkretnego GPU; wiązanie musi być rozwiązane zgodnie z kontraktem P2. Zachować stare publiczne pola statusu, globalny UPS i semantykę recovery.

Obserwator Vision obejmuje wszystkie renderD i /dev/kfd, a supervisor porównuje zbiory właścicieli przed/przy/po pracy. Nie wolno uznać równoległej pracy RTX za bezpieczną bez dostosowania i odbioru tego istniejącego mechanizmu (P3). Zdalne stanowisko Vision było offline podczas audytu; nie wykonywano nowych fizycznych prób. E2E wszystkich klientów należy do P3.

### Stwierdzone problemy poza zmianą P0

- Osobny backup WVC CM5: dzienny BrokenPipeError, tygodniowy odrzucony z powodu nieaktualnego snapshotu. Stage K AI Platform pozostaje PASS. Rozwiązać oddzielnie; nie maskować.
- Pozostałość historycznej jednostki pilota LM1 ze statusem failed; brak działających procesów Ollama/ComfyUI. InfoTAB ma nieaktualne pozycje tych usług. Nie zmieniano ich w P0.

## Zakres P1 do akceptacji

Porównanie mechanizmów fabrycznego llama.cpp b12974 na realnym sprzęcie w kontrolowanym oknie serwisowym. Zainstalowana binarka potwierdza --models-max, --models-preset, --no-models-autoload, --device, --split-mode none i --parallel. Bez własnego schedulera, rozdzielania modelu, nowych komponentów koordynacji i zmiany produkcyjnej konfiguracji modeli.

- A: jeden router z models-max=2 i jawnym load/unload, autoload wyłączony. Sprawdzić dwa profile związane z różnymi GPU, child identity, targeted unload i możliwość prostego dowodu izolacji.
- B: oddzielne natywne routery z models-max=1, per-GPU presetami, prywatnymi portami i standardowymi cgroup systemd. Wykorzystać identyczną binarkę i API. Wstępnie preferowany z uwagi na obecne dowody router+child, ale decyzja dopiero po porównaniu.
- Minimum trzy krótkie porównywalne przebiegi każdej karty solo i trzy równoległe przebiegi Qwen4 Radeon + RTX dla każdego wariantu. Identyczne ustawienia i obciążenie. Zmierzyć poprawność odpowiedzi, TTFT, tok/s, nakładanie rzeczywistej pracy GPU, szczyty RAM/VRAM, swap i błędy. Ustalić progi liczbowe po pomiarach solo przed próbą równoległą.
- Sprawdzić warm Qwen4 RTX podczas pracy Radeona, BGE na RTX i przełączenie z Qwen4 bez naruszenia Radeona, wyładowanie jednej karty z zachowaniem drugiej, rzeczywiste przypisanie urządzeń i potwierdzony cleanup. Brak automatycznego fallbacku, OOM, niepotwierdzonego zwolnienia ani nieuwzględnionego wzrostu swap.
- Wybór tylko jednej architektury na podstawie bezpieczeństwa, poprawności i minimalnej zmiany RM. Po próbach przywrócić DIRECT-V2 i zweryfikować rollback oraz usługi. Bez P2 przed odbiorem P1.
