# AI Platform — RM Multi-GPU V1

**ROADMAP V1.0 | 2026-12-07**

Status: plan realizacji przyjęty na podstawie uzgodnień z operatorem. Implementacja: **P0 — PASS; P1 — PASS, wariant B zatwierdzony; P2 — PASS, scalony; P3.1–P3.3 — PASS techniczny; P3.4 — PREFLIGHT**. Dokument jest specyfikacją dalszych prac, nie raportem wdrożenia ani zgodą na pominięcie odbiorów.

## 1. Cel i granica projektu

Rozwijamy działający Resource Manager DIRECT-V2 tak, aby zadania wymagające różnych fizycznych GPU mogły wykonywać się równocześnie, a zadania wymagające tego samego GPU nadal podlegały kolejce priorytetowej. Zmiana ma być możliwie mała, stabilna, bezpieczna i sprawna.

**Punktem wyjścia jest rzeczywista, działająca produkcja, a nie wcześniejsze branche eksperymentalne Multi-GPU.** Nie przenosimy z nich kodu, kontraktów, dzienników ani dodatkowych warstw. Nie wykonujemy ich merge. Elementy, które już należą do obecnej produkcji, zachowujemy, o ile spełniają cele projektu.

Nie tworzymy następcy RM, nowego koordynatora ani drugiego systemu kolejkowania. Jeden istniejący RM pozostaje jedynym właścicielem decyzji o przydziale zasobów.

### Cele obowiązkowe

| ID | Cel | Mierzalny rezultat |
|---|---|---|
| C01 | Niezależność GPU | Dwa zadania na różnych kartach mają potwierdzony nakładający się czas rzeczywistej inferencji. |
| C02 | Kolejkowanie per GPU | Jedno aktywne zadanie GPU na kartę; priorytety i FIFO przy równym priorytecie w obrębie zasobu. Oczekiwanie na A nie blokuje wolnej B. |
| C03 | Rezydencja per GPU | Praca na B nie powoduje wyładowania modelu z A; przełączenie modelu na A nie narusza B. |
| C04 | Jeden RM | Jeden punkt przyjęcia zadań, jedna ewidencja zadań i rezerwacji, jeden właściciel lifecycle. |
| C05 | Zgodność klientów | Dotychczasowe adresy API, publiczne identyfikatory modeli, priorytety, streaming, anulowanie, leasing oraz funkcje klientów zachowane. |
| C06 | Stabilność i bezpieczeństwo | Zachowane blokady, dowody własności i zwolnienia zasobu, obsługa UPS oraz rollback. Niepewny stan nie oznacza wolnej karty. |
| C07 | Rozszerzalność | Trzecia karta i następne przez konfigurację i odbiór sprzętowy; bez zmiany kodu schedulera. |
| C08 | Prostota | Wykorzystanie fabrycznych mechanizmów llama.cpp, systemd i obecnych komponentów RM; brak zbędnych usług, algorytmów i powielania kodu. |

Kolejność priorytetów: bezpieczeństwo i stabilność → prostota → brak regresji → niezależna praca GPU → wydajność → dalsza rozbudowa.

## 2. Baza DIRECT-V2

Stan odniesienia z audytu 2026-12-07 (do ponownego potwierdzenia w P0):

- Natywny llama.cpp router, build b12974, `--models-max 1`, jedna instancja wykonawcza; jeden aktywny slot RM i jedna globalna kontrola rezydencji. Rejestr produkcyjny opisuje wspólny zasób `local-primary`.
- Qwen4 na RTX (64k) oraz BGE-M3 mają działającą warm residency w ramach jednego wspólnego slotu RM. Zachować jej semantykę i dowody bezpiecznego zwolnienia; rezydentny bezczynny model nie jest aktywnym zadaniem.
- Vision/RADIO używa Radeona, z kontrolowanym lifecycle i istniejącą weryfikacją właściciela GPU.
- Hermes 0.23.6 korzysta z istniejącego AI Gateway; nie włączamy jego własnego runtime llama.cpp.
- ComfyUI i dedykowane generowanie zdjęć/wideo są usunięte z produkcji. Nie przywracamy ich.
- Nie zmieniamy kwantyzacji, wag, rozmiarów kontekstu, parametrów inference ani polityki context shift w ramach tego projektu.

### Statyczna mapa istniejących profili

| Profil/obciążenie | Zasób docelowy |
|---|---|
| Qwen4 Q4_K_M 64k (m.in. Hermes) | Radeon |
| Model analizy WVC | Radeon |
| Qwen3-VL — profil domyślny OCR oraz LM0 | Radeon |
| Qwen4 IQ2_XS 64k (historyczny ID 32k) | RTX 5060 Ti |
| BGE-M3 — embeddingi | RTX 5060 Ti |
| Qwen3-VL — istniejący profil OCR RTX | RTX 5060 Ti |
| Vision/RADIO | Radeon |
| Przyszłe modele | Jawnie przypisana, odebrana karta |

To mapa logiczna, a nie twardo wpisana lista w schedulerze. Faktyczne identyfikatory, profile i bindingi pochodzą z aktualnej konfiguracji produkcyjnej. Nie zmieniamy przypisania modeli bez uzasadnienia i odrębnej decyzji.

## 3. Docelowy minimalny model wykonawczy

```text
Hermes / Open WebUI / WVC / Magazyn / RAG / Vision
                      |
                AI Gateway
            jeden istniejący RM
       kolejka priorytetowa + lease
          /           |           \
      GPU A        GPU B        GPU C ...
    kolejka A    kolejka B    kolejka C
    lifecycle A  lifecycle B  lifecycle C
    llama.cpp    llama.cpp    llama.cpp
    + Vision
```

Zatwierdzony wariant B (decyzja operatora 2026-12-07): ta sama wersja i ten sam plik wykonywalny fabrycznego llama.cpp, jeden router na fizyczne GPU, osobne lokalne endpointy, profile i grupy procesów systemd. W każdej instancji jeden aktywny slot oraz maksymalnie jeden rezydentny model. Pozwala to zachować istniejące mechanizmy procesu potomnego, native load/unload, slot idle i rezydencji.

**Wybór B zatwierdzono w P1** po fizycznym porównaniu obu natywnych wariantów. A również przeszedł testy, lecz B zachowuje prostszy dowód własności router + child i odrębne domeny lifecycle. [Odbiór P1](P1-ACCEPTANCE.md). Nie implementujemy wariantu A.

### Niezmienniki

1. **Statyczny binding.** RM wyznacza kartę na podstawie rzeczywiście rozwiązanego modelu/profilu lub kontrolowanego workload Vision. Klient nie wybiera dowolnego urządzenia ani wewnętrznego URL. Używamy istniejącego rejestru akceleratorów, rozszerzając wyłącznie wymagane pola. Trwała tożsamość sprzętowa i zatwierdzone mapowanie runtime są weryfikowane przed przyjęciem pracy; ordinal Vulkan/CUDA nie jest samodzielnym identyfikatorem.
2. **Jeden scheduler.** Rozszerzamy obecny scheduler o identyfikator wymaganej karty. Priorytety pozostają zgodne z aktualnym kontraktem. Wolny zasób może przyjąć zadanie mimo oczekujących zadań na innej karcie. Nie zwiększamy jedynie globalnego limitu współbieżności: obowiązuje pojemność jednego aktywnego zadania na każde odebrane GPU. Nie ma preempcji.
3. **Spójna rezerwacja.** Przydział, rozpoczęcie i zwolnienie dotyczą tego samego zasobu. Lease klienta tworzony przed żądaniem inferencji musi mieć wystarczające, zweryfikowane powiązanie z docelowym profilem; niezgodność jest odrzucana. Brak jednoznacznego przypisania nie może skutkować uruchomieniem na dowolnej karcie. W P2 rozstrzygamy minimalną zgodną migrację istniejących lease (w razie potrzeby konserwatywny tryb wyłączny dla niejednoznacznych starszych rezerwacji), bez drugiej kolejki i podwójnego acquire.
4. **Lifecycle per GPU.** Używamy istniejącej logiki ładowania, zakończenia streamu, wyładowania i weryfikacji procesów w odniesieniu do właściwego zasobu. Warm residency i aktywna inferencja to osobne stany. Nie usuwamy znacznika blokady tylko dlatego, że zakończyło się HTTP lub licznik VRAM spadł. Obsługa restartu i niepewnego cleanupu musi zachować co najmniej dotychczasowe gwarancje.
5. **Vision/RADIO.** Wyłączność Vision dotyczy Radeona, lecz dopiero po dowodzie, że istniejący protokół nadzorcy i obserwatora można ograniczyć do tego urządzenia bez osłabienia ochrony. Nie ignorujemy cudzych właścicieli ani zmian rzeczywistego stanu GPU. RTX może pracować podczas Vision tylko po pozytywnym odbiorze.
6. **Granice awarii.** Błąd jednoznacznie ograniczony do karty blokuje tę kartę. Przy nieznanej własności, utracie dowodu izolacji, awarii wspólnego zasobu lub niemożności bezpiecznej identyfikacji stosujemy odpowiednią szerszą blokadę, także globalną. Nie resetujemy GPU automatycznie.
7. **UPS i pamięć hosta.** UPS pozostaje globalną blokadą przyjmowania pracy; zamykanie obejmuje wszystkie aktywne tory. Wspólny RAM, AMD VRAM/UMA i GTT nie mogą być utożsamiane ani sumowane bez potwierdzenia fizycznych granic. W V1 stosujemy zatwierdzone statyczne profile i konserwatywne limity z pomiarów, nie dynamiczny allocator pamięci.
8. **Dowolna liczba kart.** W konfiguracji definiujemy aktywny zasób, trwałą tożsamość, binding runtime, dopuszczone profile i parametry limitów. Nowy zasób pozostaje nieaktywny do weryfikacji sprzętu. Brak automatycznej migracji zadań lub profili na inną kartę.
9. **Zgodne API.** Zachowujemy publiczny Gateway i kontrakty klientów. Status ma czytelnie prezentować stan, kolejkę, aktywność i rezydencję per GPU oraz stan globalny. Nie usuwamy istniejących pól bez sprawdzenia konsumentów (w tym InfoTAB); stare agregaty mają jednoznaczną, udokumentowaną semantykę.

### Poza zakresem V1

- Współbieżne zadania lub wiele różnych aktywnych modeli na jednym GPU.
- Rozdzielanie pojedynczego modelu między karty, dynamiczne rozmieszczanie modeli, gang scheduling, automatyczny failover i balansowanie GPU.
- Klaster, zewnętrzny scheduler, dodatkowy broker, niezależny koordynator, własny runtime inferencji, nowe demony telemetrii.
- Aktualizacje systemu, sterowników, modeli, Hermesa i innych usług niezwiązane z zadaniem.
- Powrót do Ollamy, ComfyUI lub wcześniejszych eksperymentalnych modułów Multi-GPU.

## 4. Workflow i sposób testowania

**Operator zezwala na kontrolowane zatrzymanie produkcji podczas prac.** Nie projektujemy rozwiązania pod wymóg ciągłej dostępności. Nie budujemy kompletnego odizolowanego środowiska AI Platform: bez kopii Gateway/RM, Hermesa, baz i wag modeli. Testy CPU/mock wykonujemy w zwykłym repozytorium i istniejącym odpowiednim środowisku testowym; testy GPU i integracji na realnej AI Platform w oknie serwisowym.

Przed każdym oknem zmian: sprawdzić aktywne/oczekujące zadania i lease, stan UPS oraz recovery, wstrzymać nowe przyjęcia, doprowadzić do kontrolowanego zakończenia pracy, zatrzymać zainteresowane komponenty i potwierdzić stan własności zasobów. Zachować dokładny, odtwarzalny snapshot aktualnego kodu, konfiguracji, unitów i istotnych stanów. Nie uruchamiać alternatywnego wykonawcy równolegle z aktywnym właścicielem tego samego GPU. Backup konfiguracji nie oznacza kopiowania dużych wag ani budowy drugiej produkcji.

Prace wykonywać w małych pakietach, z jednym celem i zapisanym wynikiem. Każdy pakiet: stan wejściowy → minimalna zmiana → testy → niezależna kontrola wyniku → decyzja PASS/FAIL/BLOCKED/NOT RUN → aktualizacja roadmapy i dowodów. Przed przejściem dalej usunąć rozbieżności istotne dla poprzedniego odbioru.

W razie niepowodzenia: przerwać kolejne testy, zabezpieczyć dowody i ustalić własność GPU, a następnie przywrócić znaną dobrą wersję. Nie usuwać znaczników recovery w ciemno, nie maskować błędów i nie wymuszać ponownej inferencji na niezweryfikowanej karcie. Weryfikacja rollbacku jest częścią odbioru, nie deklaracją.

Na GH nie publikujemy sekretów, prywatnych konfiguracji, rzeczywistych danych rozmów, surowych logów ani identyfikatorów lokalnego sprzętu. Publiczne dowody ograniczamy do zanonimizowanych wyników i wersji kodu.

## 5. Roadmapa wykonawcza

| Pakiet | Zakres i wynik | Bramka odbioru |
|---|---|---|
| P0 — baza i projekt | Zamrozić faktycznie wdrożone DIRECT-V2, porównać z Git, ustalić wszystkie ścieżki inferencji/lease, konsumenci statusu, inwentaryzację modeli/profili, zależności UPS i Vision. Przygotować minimalny kontrakt per GPU i odtwarzalny rollback. | Baza potwierdzona hashami; brak nieznanych dróg wykonania; sprawdzony plan rollback; zaakceptowany zakres P1. |
| P1 — fabryczny runtime | W oknie serwisowym ocenić jeden router wielomodelowy vs osobne routery; zweryfikować fizyczne przypisanie, rzeczywistą równoległą inferencję, pamięć hosta, niezależną rezydencję oraz zakończenie pracy. Bez wdrażania własnego schedulera testowego. | Dowód nakładania się pracy dwóch GPU, poprawne wyniki, brak fallbacku CPU niezgodnego z profilem, niezależna rezydencja i poprawny cleanup; wybór jednej architektury. |
| P2 — minimalna zmiana RM | Użyć obecnego schedulera i lifecycle, dodać binding profilu/lease, przydział i stan per GPU. Rozdzielić własność i blokady rezydencji, zachować globalny UPS. Spójne agregaty statusu. | Testy CPU/mock: różne GPU równolegle, to samo GPU szeregowo, priorytety/FIFO, brak blokady kolejki wolnej karty, cancel, timeout, błędny binding i trzeci zasób; brak podwójnego przydziału. |
| P3 — integracja rzeczywista | Zintegrować istniejące ścieżki Hermes/Telegram/Discord, Open WebUI, WVC, Magazyn (oba aktywne tory OCR), RAG/BGE i Vision. Przystosować status i zależności usług tylko tam, gdzie konieczne. | Testy E2E wszystkich klientów, streamingu, lease i anulowania; Hermes Radeon + Open WebUI RTX równolegle; niezależna praca Vision i RTX; brak regresji API i statusu. |
| P4 — stabilność i recovery | Powtarzane przebiegi obciążeniowe, przełączenia modeli, kontrolowane błędy zakończenia procesu/streamu, restart usług i RM, brak/zamiana eGPU, blokada UPS oraz przypadek trzech kart. Błędy sprzętowe symulujemy, jeśli fizyczne wymuszenie byłoby niebezpieczne; realne testy ograniczone do bezpiecznych prób serwisowych. | Żadnego fałszywego zwolnienia lub przydziału, poprawna blokada domeny błędu, odzyskanie pracy tylko po weryfikacji, zachowany globalny STOP przy wspólnym ryzyku; udokumentowany rollback. |
| P5 — odbiór produkcyjny | Kontrolowane przełączenie zatwierdzonego release, odbiór całej platformy, backup Stage K, monitoring/status, dokumentacja operacyjna. | Wszystkie kryteria C01–C08 i testy końcowe PASS; zgodny stan usług, brak aktywnych nieznanych właścicieli, poprawny backup i możliwość powrotu do bazy. |

Nie uruchamiamy kodu P2 przed rozstrzygnięciem P1. Nie scalaj starych branchy. Nie oznaczaj testu pominiętego jako PASS. Do P5 należy przejść po akceptacji poprzednich bramek i decyzji operatora. Zgoda na okna serwisowe nie zastępuje technicznego odbioru.

### Macierz akceptacyjna

| Test | Oczekiwany rezultat |
|---|---|
| A01 — dwa GPU | Niezależne odpowiedzi; telemetria oraz czasy wykonywania dowodzą nakładania pracy fizycznych GPU, a nie tylko dwóch otwartych połączeń HTTP. |
| A02 — kolejka | A1 działa na A, A2/A3 oczekują według priorytetu; B1 rozpoczyna na wolnej B. |
| A03 — warm | Qwen4 RTX pozostaje rezydentny podczas pracy Radeona; potwierdzona tożsamość procesu/modelu i poprawny powrót do rozmowy. |
| A04 — przełączenia | Zmiana modelu na A nie narusza B; właściwy slot i rezerwacja pozostają przypisane. |
| A05 — Vision | Vision posiada wyłącznie zweryfikowany Radeon, RTX realizuje niezależne zadanie; po zakończeniu bezpieczny powrót Radeona do LLM. |
| A06 — klienci | Dotychczasowe nazwy modeli i funkcje, w tym OCR, embeddingi, WVC, Hermes, Open WebUI i RAG działają; SSE kończy się poprawnie. |
| A07 — awaria | Anulowanie, timeout, crash, brak telemetrii nie zwalniają niepewnego zasobu. Współpraca drugiej karty dozwolona tylko przy potwierdzonym braku wspólnego ryzyka. |
| A08 — UPS | Symulowany sygnał awarii zasilania blokuje nowe zadania na wszystkich GPU; kontrolowane zakończenie i odzyskanie pracy według obecnego kontraktu. |
| A09 — trzeci zasób | Trzeci zadeklarowany zasób obsłużony przez ten sam scheduler bez zmiany jego kodu; niezweryfikowana karta nie jest aktywowana. Test fizyczny trzeciej karty dopiero po jej zakupie i montażu. |
| A10 — stabilność | W porównaniu z bazą: poprawność odpowiedzi, czas pierwszego tokenu, przepustowość, szczyty RAM/VRAM, czas oczekiwania i błędy; bez nieuzasadnionej regresji. Przed próbą P1 ustalić liczbę przebiegów, obciążenie i progi na podstawie bazowych pomiarów. |
| A11 — rollback i backup | Odtwarzalna konfiguracja i znana dobra wersja, zgodność model registry, wszystkie wymagane usługi wracają, Stage K potwierdzony po zmianie. |

## 6. Status i przekazanie pracy

| Etap | Status |
|---|---|
| P0 | PASS — [odbiór](P0-ACCEPTANCE.md), operator zatwierdził zakres P1 |
| P1 | PASS — [odbiór A/B](P1-ACCEPTANCE.md), operator zatwierdził B |
| P2 | PASS — [implementacja](P2-IMPLEMENTATION.md), [audyt i testy](P2-VALIDATION.md); [PR #207](https://github.com/autoklinika/AI-server/pull/207) scalony po akceptacji operatora |
| P3 | IN PROGRESS — [P3.1 PASS techniczny](P3.1-IMPLEMENTATION.md); [P3.2 PASS techniczny](P3.2-IMPLEMENTATION.md); [P3.3 PASS techniczny](P3.3-IMPLEMENTATION.md); P3.4 PREFLIGHT, fizyczne próby NOT RUN; [pakiet integracyjny](P3-PACKAGE.md) |
| P4 | NOT STARTED |
| P5 | NOT STARTED |

Zweryfikowana baza produkcyjna DIRECT-V2: `14cd490f974d54f179c142cfbd2f16b0d50f9610`. Audyt na rzeczywistym serwerze i kontrola lokalnego snapshotu zakończyły się pozytywnie. Szczegóły, ograniczenia i plan rollback: [P0-ACCEPTANCE.md](P0-ACCEPTANCE.md). Próby **P1 — fabryczny runtime** zakończone: A i B PASS, przywrócenie DIRECT-V2 PASS. [Wyniki P1](P1-ACCEPTANCE.md) uzasadniają zatwierdzony przez operatora wariant B — osobny natywny router per GPU przy jednym RM. P1 zamknięty. **P2 — minimalna zmiana istniejącego RM** zgodnie z [P2-PACKAGE.md](P2-PACKAGE.md): implementacja i niezależny odbiór A01–A07 PASS, pełne CPU/mock 1179 passed, 9 skipped, 27 subtests passed. Szczegóły: [P2-VALIDATION.md](P2-VALIDATION.md). PR #207 scalony po pozytywnym CI i akceptacji operatora, baza kodu P3: `16c5ed03ce16d0b1b38df53f6eb2733a0681a6d9`. P3.1: przygotowanie i niezależny odbiór konfiguracji PASS, 1183 passed, 9 skipped, 27 subtests. P3.2: leasing klientów i A01 po niezależnym audycie PASS, 1262 passed, 9 skipped, 27 subtests, operator zatwierdził. P3.3: niezależny odbiór A01–A04 PASS, 1373 passed, 9 skipped, 27 subtests, operator zatwierdził. Następny pakiet: [P3.4 — preflight i fizyczne okno integracyjne](P3-PACKAGE.md). Nie aktywować produkcji bez fizycznego preflight i odbioru P3–P5. Przed zmianą każdorazowo odpowiedzieć: **czy istniejący komponent lub producent już realizuje tę funkcję?** Jeżeli tak, użyć go zamiast implementować ponownie.

### Changelog

- V1.0 (2026-12-07): nowy projekt oparty wyłącznie na bieżącym DIRECT-V2; statyczne profile per GPU; trzecia karta przewidziana konfiguracyjnie; kontrolowane okna serwisowe zamiast odtwarzania pełnego środowiska laboratoryjnego. Brak zmian kodu wykonawczego.

- V1.0, aktualizacja stanu bazowego (2026-12-07): RTX 64k, BGE Warm Residency i RAG z ograniczoną równoległością. Zakres, architektura docelowa i status etapów P0–P5 bez zmian.

- V1.0, odbiór techniczny P0 (2026-12-07): potwierdzono bazę produkcyjną, konfigurację modeli, ścieżki klientów i integralność snapshotu. Przygotowano zakres P1 do akceptacji; nie zmieniono kodu wykonawczego ani nie wybrano architektury runtime.

- V1.0, decyzja operatora (2026-12-07): zatwierdzono zakres P1 i zamknięto P0. Rozpoczęto przygotowanie prób natywnego runtime; wyników fizycznych jeszcze nie ma.

- V1.0, odbiór techniczny P1 (2026-12-07): oba natywne warianty PASS, 3/3 fizycznych prób równoległych na wariant, niezależna rezydencja i cleanup PASS, przywrócenie DIRECT-V2 PASS. Rekomendacja B — router per GPU; P2 jeszcze nie rozpoczęto.

- V1.0, decyzja operatora (2026-12-07): B zatwierdzony, P1 zamknięty, pakiet P2 przygotowany. Brak zmian kodu wykonawczego i brak wdrożenia Multi-GPU.

- V1.0, odbiór techniczny P2 (2026-12-07): A01–A07 PASS, 1179 testów PASS; architektura B zachowana. Produkcja bez zmian, przegląd/scalenie PR i P3 pozostają odrębne.

- V1.0, decyzja operatora (2026-12-07): P2 zatwierdzony i scalony, CI PASS. Przygotowano pakiet P3, produkcja nadal DIRECT-V2.

- V1.0, odbiór P3.1 (2026-12-07): niezależny audyt i pełne testy PASS, operator zatwierdził. P3.2 READY; aktywacja fizyczna nadal wymaga P3.3/P3.4 i weryfikacji UPS. Produkcja bez zmian.

- V1.0, odbiór P3.2 (2026-12-07): niezależny audyt A01 PASS, 79/79 regresji P3.2, pełne testy PASS; operator zatwierdził. P3.3 READY. Produkcja bez zmian.

- V1.0, odbiór P3.3 (2026-12-07): niezależny audyt A01–A04 i 111/111 regresji PASS. Operator polecił P3.4. Odczytowy preflight poprzedza kontrolowane okno; trwała aktywacja dopiero P5.
