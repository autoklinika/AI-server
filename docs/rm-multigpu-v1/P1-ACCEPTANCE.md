# P1 — odbiór natywnego runtime llama.cpp

Data: 2026-12-07. **P1 PASS — zamknięty. Testy fizyczne A i B: PASS. Przywrócenie DIRECT-V2: PASS. Operator zatwierdził wariant B.** P2 — przygotowanie pakietu, bez implementacji.

## Zakres i baza

Produkcja DIRECT-V2: kod bazowy 14cd490f974d54f179c142cfbd2f16b0d50f9610; dokumentacja P0 scalona w PR #205 (9456bbe829d12f4d0c7e104a688b00c63c94cd19). Natywny llama.cpp b12974 / 72a780e6a, Vulkan. Radeon 890M i RTX 5060 Ti. Przypisanie GPU, kontekst 65536 dla obu Qwen4, parametry modeli, warm residency i wyłączony context shift zachowane. P1 używał wyłącznie natywnych endpointów i tymczasowych unitów systemd; brak drugiego RM i nowych komponentów produkcyjnych.

A: jeden router z models-max=2. B: dwa routery z models-max=1, osobne presety per GPU (4 profile Radeon, 3 RTX), prywatne endpointy, osobne cgroup. Diagnostyczna szczegółowość logowania 4 dla trzech modeli testowych była jedyną zmianą opcji tych modeli w tymczasowych presetach; produkcyjne presety pozostały niezmienione.

## Historia prób i kryteria

| Próba | Wynik | Ustalenie |
|---|---|---|
| 01 | FAIL, restoration PASS | Niewystarczający poziom logowania Radeona; brak wymaganego dowodu urządzenia. Dodano trace wyłącznie w presetach testowych, zachowując kryteria fizycznego przypisania. |
| 02 | FAIL, restoration PASS | Oba pomiary solo PASS, przy jednoczesnym załadowaniu modeli wzrost swap 574,61 MiB przekroczył limit 512 MiB. Minimalny dostępny RAM 14,579 GiB, zero próbek poniżej 4 GiB; brak pomiaru historycznego PSI i przypisania swap per cgroup. |
| 03 | PASS, restoration PASS | Dodano PSI, vmstat i per-cgroup memory/swap/OOM. Obie architektury zaliczyły zaplanowane próby. |

W próbie 03 próg 512 MiB pozostawiono jako ostrzeżenie, a próg zatrzymania ustalono na 1024 MiB przyrostu swap, minimum 4 GiB dostępnego RAM, minimum 2 GiB wolnego swap, PSI full avg10 <5% i brak nowych zdarzeń OOM. Dotychczasowe progi VRAM, UPS, dowody własności i cleanup pozostały. Nie zmieniano sysctl, swap ani przydziału UMA. Pierwotne nieudane wyniki zachowano. W próbie 03 rzeczywisty przyrost swap był również poniżej pierwotnego progu 512 MiB. Limity są kryteriami tej kampanii testowej, nie nową polityką produkcyjną RM.

## Wyniki próby 03

Trzy przebiegi solo na model oraz trzy przebiegi równoległe na wariant. Qwen4 Q4_K_M na Radeonie, Qwen4 IQ2_XS na RTX. Krótkie syntetyczne odpowiedzi strumieniowe, max_tokens=512, temperatura 0; kontrola terminalnego SSE, liczby tokenów oraz zgodności pierwszych 16 kolejnych liczb z zadaniem. Wymagano logów natywnego przypisania GPU/PCI, pełnego offloadu warstw i właściwego kontekstu, zgodności procesu oraz telemetrii GPU. Nie jest to benchmark pełnej jakości modelu ani test zapełnienia 64K tokenów.

| Wariant | Radeon solo (mediana t/s) | RTX solo (mediana t/s) | Radeon równolegle (mediana t/s) | RTX równolegle (mediana t/s) | Suma median równoległych |
|---|---:|---:|---:|---:|---:|
| A | 19,77 | 62,30 | 19,62 | 60,30 | 79,92 |
| B | 19,74 | 61,87 | 19,62 | 60,54 | 80,16 |

| Wariant / przebieg | Radeon t/s | RTX t/s | Nakładanie generacji (s) | Próbki aktywności obu GPU |
|---|---:|---:|---:|---:|
| A1 | 19,44 | 58,86 | 8,63 | 31 |
| A2 | 19,62 | 60,30 | 8,44 | 30 |
| A3 | 19,63 | 60,95 | 8,38 | 30 |
| B1 | 19,45 | 58,01 | 8,72 | 32 |
| B2 | 19,62 | 60,54 | 8,39 | 29 |
| B3 | 19,67 | 61,37 | 8,30 | 30 |

Każdy przebieg spełnił ustalone kryterium fizycznej współbieżności: nakładanie przedziałów generacji obu odpowiedzi oraz co najmniej dwie próbki, w których oba GPU były aktywne na poziomie co najmniej 10%. Brak flag przekroczenia progów przeglądu wydajności. Spadek mediany solo względem równoległej: A Radeon 0,76%, RTX 3,21%; B Radeon 0,61%, RTX 2,15%. Różnica A/B jest zbyt mała, by na tej podstawie przypisywać B przewagę wydajnościową. Suma median jest opisową miarą, nie odrębnym benchmarkiem całkowitej przepustowości.

W obu wariantach PASS: zachowanie rezydencji i tożsamości procesu Qwen4 RTX podczas pracy Radeona, przełączenie RTX Qwen4 → BGE → Qwen4 bez naruszenia rezydencji Radeona, powtarzalność dwóch paczek 8 embeddingów 1024 wymiarów (tolerancja 1e-4), selektywny unload, zwolnienie GPU i zamknięcie cgroup. Native slot idle i identyfikacja procesów pozostały wymagane.

Pamięć całej kampanii: 1973 próbki, minimalne MemAvailable 14,387 GiB, maksymalny wzrost użycia swap 84,37 MiB, minimum wolnego swap 7,125 GiB, maksymalny PSI full avg10 0,51%, swap-in 0,39 MiB, swap-out 86,86 MiB, brak wzrostu licznika OOM kill. Maksymalny swap obserwowany w każdym testowym cgroup llama.cpp: 0 MiB. Brak błędów warunków telemetrycznych. Obecny przydział UMA wystarcza dla tych obciążeń; nie dowodzi to wszystkich kombinacji przyszłych modeli ani maksymalnego kontekstu.

## Zatwierdzona architektura

**B — jedna natywna instancja routera llama.cpp na GPU, nadal jeden RM.**

- Zachowuje istniejący dowód właściciela router + najwyżej jeden child i istniejące native load/unload/slot idle, zamiast uogólniać jedną domenę cgroup na wiele modeli i ich procesy.
- Osobne jednostki i cgroup systemd są natywną izolacją lifecycle i podstawą do ograniczania domeny awarii. Nie dowodzą same w sobie pełnej izolacji awarii sterownika, hosta czy wspólnych zabezpieczeń — odbiór w P4.
- Każdy zasób ma niezależną rezydencję, endpoint i statyczny zbiór profili. Nie potrzeba własnego silnika, schedulera per karta, zewnętrznego koordynatora ani globalnego limitu modeli w pojedynczym routerze.
- Dodanie trzeciej karty wymaga docelowo deklaracji zasobu, profili, instancji fabrycznego runtime i odbioru sprzętowego, bez nowego kodu schedulera.
- A jest technicznie działający, ale wspólna grupa procesów wymagałaby większej zmiany istniejącego dowodu tożsamości, cleanup i granic błędów. Nie rozwijamy obu wariantów produkcyjnych.

Decyzja operatora 2026-12-07: zatwierdzono B. P2: rozwinąć istniejące registry, PriorityScheduler, binding model/profil/lease, GPUResidency i guard zwolnienia do zasobów per GPU, przy zachowaniu jednego właściciela RM, istniejącego API i globalnego UPS. Nie rozwiązywać P3 Vision/klientów ani P4 awarii poza niezbędnymi kontraktami P2. Szczegóły implementacji i testy CPU/mock: [P2-PACKAGE.md](P2-PACKAGE.md).

## Powrót do produkcji i ograniczenia

Restoration PASS, potwierdzono ponownie: oryginalny router models-max=1, Gateway /health ok, RM IDLE, active=queued=leases=0, maintenance=false, recovery=false, wymagane usługi i klienci aktywni. Stage K daily, weekly, restore validation i monitor PASS; krytyczne pliki zgodne z archiwum P0. Tymczasowe jednostki zatrzymane. Nie wdrożono Multi-GPU i nie zmieniono produkcyjnego kodu. P1 nie potwierdza jeszcze E2E wszystkich klientów ani ich obsługi per GPU, Vision/RADIO równolegle z RTX, awarii sprzętu, długotrwałej stabilności czy fizycznej trzeciej karty. Obowiązują odbiory P2–P5.

Surowe wyniki, telemetria, logi i konfiguracje pozostają lokalnie na serwerze. W Git publikowane są wyłącznie zanonimizowane wyniki i wnioski.
