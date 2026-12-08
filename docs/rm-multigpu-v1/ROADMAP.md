# AI Platform — RM Multi-GPU V1

**ROADMAP V1.0 | aktualizacja 2026-12-08**

Status: **P0–P4 PASS; P5.1–P5.5 — odbiór produkcyjny PASS w uzgodnionym zakresie; produkcja RUNNING. P5.6 — audyt i lokalne CI PASS.** Końcowy odbiór repo potwierdza pozytywny workflow platform-ci i scalenie PR do main. [Odbiór P5](P5-ACCEPTANCE.md). Poniższe decyzje i chronologia są historią realizacji; nie są poleceniami ponownego wdrożenia.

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

Zatwierdzony wariant B (decyzja operatora 2026-12-07): ta sama wersja fabrycznego llama.cpp (od decyzji 2026-12-08 dwa buildy CUDA/ROCm b12974; pierwotny P1 używał jednego pliku Vulkan), jeden router na fizyczne GPU, osobne lokalne endpointy, profile i grupy procesów systemd. W każdej instancji jeden aktywny slot oraz maksymalnie jeden rezydentny model. Pozwala to zachować istniejące mechanizmy procesu potomnego, native load/unload, slot idle i rezydencji.

**Wybór B zatwierdzono w P1** po fizycznym porównaniu obu natywnych wariantów. A również przeszedł testy, lecz B zachowuje prostszy dowód własności router + child i odrębne domeny lifecycle. [Odbiór P1](P1-ACCEPTANCE.md). Nie implementujemy wariantu A.

### Niezmienniki

1. **Statyczny binding.** RM wyznacza kartę na podstawie rzeczywiście rozwiązanego modelu/profilu lub kontrolowanego workload Vision. Klient nie wybiera dowolnego urządzenia ani wewnętrznego URL. Używamy istniejącego rejestru akceleratorów, rozszerzając wyłącznie wymagane pola. Trwała tożsamość sprzętowa i zatwierdzone mapowanie runtime są weryfikowane przed przyjęciem pracy; ordinal Vulkan/CUDA nie jest samodzielnym identyfikatorem.
2. **Jeden scheduler.** Rozszerzamy obecny scheduler o identyfikator wymaganej karty. Priorytety pozostają zgodne z aktualnym kontraktem. Wolny zasób może przyjąć zadanie mimo oczekujących zadań na innej karcie. Nie zwiększamy jedynie globalnego limitu współbieżności: obowiązuje pojemność jednego aktywnego zadania na każde odebrane GPU. Nie ma preempcji.
3. **Spójna rezerwacja.** Przydział, rozpoczęcie i zwolnienie dotyczą tego samego zasobu. Lease klienta tworzony przed żądaniem inferencji musi mieć wystarczające, zweryfikowane powiązanie z docelowym profilem; niezgodność jest odrzucana. Brak jednoznacznego przypisania nie może skutkować uruchomieniem na dowolnej karcie. W P2 rozstrzygamy minimalną zgodną migrację istniejących lease (w razie potrzeby konserwatywny tryb wyłączny dla niejednoznacznych starszych rezerwacji), bez drugiej kolejki i podwójnego acquire.
4. **Lifecycle per GPU.** Używamy istniejącej logiki ładowania, zakończenia streamu, wyładowania i weryfikacji procesów w odniesieniu do właściwego zasobu. Warm residency i aktywna inferencja to osobne stany. Nie usuwamy znacznika blokady tylko dlatego, że zakończyło się HTTP lub licznik VRAM spadł. Obsługa restartu i niepewnego cleanupu musi zachować co najmniej dotychczasowe gwarancje.
5. **Vision/RADIO.** Decyzja 2026-12-08 zachowuje GLOBALNĄ wyłączność Vision także przy braku cross-GPU FD. Nie aktywujemy lokalnego opt-in ani nie zmieniamy obserwatora, DeviceAllow lub recovery.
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
| P3 — integracja rzeczywista | Zintegrować istniejące ścieżki Hermes/Telegram/Discord, Open WebUI, WVC, Magazyn (oba aktywne tory OCR), RAG/BGE i Vision. Przystosować status i zależności usług tylko tam, gdzie konieczne. | Testy E2E wszystkich klientów, streamingu, lease i anulowania; Hermes Radeon + Open WebUI RTX równolegle; globalna wyłączność Vision oraz bezpieczny powrót do LLM; brak regresji API i statusu. |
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
| A05 — Vision | Vision działa na zweryfikowanym Radeonie przy globalnym wstrzymaniu inferencji LLM; oba natywne routery bez dzieci, po zakończeniu bezpieczny powrót do LLM. |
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
| P3 | PASS — [P3.1 PASS techniczny](P3.1-IMPLEMENTATION.md); [P3.2 PASS techniczny](P3.2-IMPLEMENTATION.md); [P3.3 PASS techniczny](P3.3-IMPLEMENTATION.md); P3.4 [odbiór funkcjonalny PASS (12/12)](P3.4-FUNCTIONAL-ACCEPTANCE.md); próba równoczesna Hermes + Open WebUI PASS w P4; pełne wznowienie produkcji PASS w P5; [pakiet integracyjny](P3-PACKAGE.md) |
| P4 | [PASS — stabilność i recovery w uzgodnionym zakresie](P4-ACCEPTANCE.md); P4.1 382/382, P4.2 6/6, klienci równolegle i restart PASS |
| P5 | [Odbiór produkcyjny PASS](P5-ACCEPTANCE.md) — P5.1–P5.5 PASS; P5.6 lokalny audyt 155/155 i 1418 testów PASS; końcowy status repo wg CI i merge PR; produkcja RUNNING |

Zweryfikowana baza produkcyjna DIRECT-V2: `14cd490f974d54f179c142cfbd2f16b0d50f9610`. Audyt na rzeczywistym serwerze i kontrola lokalnego snapshotu zakończyły się pozytywnie. Szczegóły, ograniczenia i plan rollback: [P0-ACCEPTANCE.md](P0-ACCEPTANCE.md). Próby **P1 — fabryczny runtime** zakończone: A i B PASS, przywrócenie DIRECT-V2 PASS. [Wyniki P1](P1-ACCEPTANCE.md) uzasadniają zatwierdzony przez operatora wariant B — osobny natywny router per GPU przy jednym RM. P1 zamknięty. **P2 — minimalna zmiana istniejącego RM** zgodnie z [P2-PACKAGE.md](P2-PACKAGE.md): implementacja i niezależny odbiór A01–A07 PASS, pełne CPU/mock 1179 passed, 9 skipped, 27 subtests passed. Szczegóły: [P2-VALIDATION.md](P2-VALIDATION.md). PR #207 scalony po pozytywnym CI i akceptacji operatora, baza kodu P3: `16c5ed03ce16d0b1b38df53f6eb2733a0681a6d9`. P3.1: przygotowanie i niezależny odbiór konfiguracji PASS, 1183 passed, 9 skipped, 27 subtests. P3.2: leasing klientów i A01 po niezależnym audycie PASS, 1262 passed, 9 skipped, 27 subtests, operator zatwierdził. P3.3: niezależny odbiór A01–A04 PASS, 1373 passed, 9 skipped, 27 subtests, operator zatwierdził. P3.4: [odbiór funkcjonalny 12/12 PASS](P3.4-FUNCTIONAL-ACCEPTANCE.md); pozostałe bramki i decyzja operatora przed P4/P5. Nie aktywować produkcji bez fizycznego preflight i odbioru P3–P5. Przed zmianą każdorazowo odpowiedzieć: **czy istniejący komponent lub producent już realizuje tę funkcję?** Jeżeli tak, użyć go zamiast implementować ponownie.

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


## Decyzja P3.4 — 2026-12-08

Operator zatwierdził natywne ROCm0 (Radeon, gfx1150, ROCm 10.0,
zweryfikowane biblioteki wheel runtime 7.14.1) i CUDA0 (RTX, CUDA 12.8,
istniejący sterownik 615.71.09), oba llama.cpp b12974 / `72a780e6a`.
Qwen4 Radeon wyłącznie lazy-mode=on; RTX pozostaje auto. Profile 4+3,
konteksty, wagi, scheduler i jeden RM bez zmian. Bez preferowania kolejności
ładowania, wymuszania mmap/mlock lub nowych sterowników.

Przekazane wyniki operatora: native mixed **PASS**; CUDA OCR 9/9,
Qwen4 obie kolejności 3/3 (mediany 18.91/85.37 tok/s), BGE 8x1024
powtarzalne, pięć czystych wyjść dzieci, bez obcych właścicieli GPU
w obserwowanych stanach. To nie jest odbiór integracji P3.4 ani produkcji.
P3.4a/b Vulkan pozostają historycznymi PASS, P3.4c OCR RTX Vulkan FAIL.
Dowody lokalne: P3.4c-NATIVE-BACKEND-AB-ACCEPTANCE.md oraz
P3.4c-CUDA-ROCM-LAZY-ACCEPTANCE.md; nie kopiujemy root-only raportów.

Pakiet integracyjny bazuje na `fd12aded698921b92d4870e7bffe1cb64dd7219d`.
Niezależny audyt zmian CPU/mock: 1388 passed, 9 skipped, 27 subtests passed; kod technicznie PASS. Odbiór P3.4 obejmuje Gateway
+ RADIO, jednoczesny cold load obu modeli bez preferowania kolejności,
długie konteksty, pozostałych klientów i Vision global. Produkcja **PAUSED**,
UPS aktywny; bez automatycznego wznowienia. Zachować snapshot DIRECT-V2.
P4/P5 **NOT STARTED**. Szczegóły patcha i preflight w [P3-PACKAGE.md](P3-PACKAGE.md).

### Wynik P3.4 — 2026-12-08

Odbiór funkcjonalny 12/12 PASS; 1403 passed, 9 skipped, 27 subtests passed.
Szczegóły, ograniczenia i następne bramki: [P3.4-FUNCTIONAL-ACCEPTANCE.md](P3.4-FUNCTIONAL-ACCEPTANCE.md).
Produkcja PAUSED, bez commita/push/merge i bez automatycznego wznowienia.

### Rozpoczęcie P4 — 2026-12-08

Operator zatwierdził P4 bez rozbudowy kodu. [P4-PACKAGE.md](P4-PACKAGE.md):
P4.1 PASS, P4.2 READY; produkcja PAUSED, P5 NOT STARTED.

### Odbiór P4 — 2026-12-08

[P4-ACCEPTANCE.md](P4-ACCEPTANCE.md): PASS w uzgodnionym zakresie,
382/382 CPU/mock, 6/6 par, klienci równolegle, restart i cleanup PASS.
Produkcja PAUSED; P5 NOT STARTED, wymagana decyzja operatora.

### Rozpoczęcie P5 — 2026-12-08

Operator zatwierdził kontrolowane wdrożenie. [P5-PACKAGE.md](P5-PACKAGE.md): audyt odczytowy i integralność kandydata 27/27 PASS; pakiet P5.1 przygotowany, wykonanie root preflight NOT RUN. Produkcja pozostaje PAUSED; bez push/merge i bez zmian wykonawczych.

### Odbiór P5.1 — 2026-12-08

Root preflight PASS, 155/155 źródeł i 14/14 krytycznych plików snapshotu, b12974 ROCm0/CUDA0, GPU ownership CLEAR, UPS OL. Niezależny odbiór manifestu 27 plików PASS. P5.2 pakiet trwałej instalacji przygotowany, kontrola składni i test zapisu atomowego PASS. Instalacja NOT RUN, produkcja PAUSED.

### Odbiór P5.2 — 2026-12-08

Instalacja trwała 27/27 PASS, systemd i autostart PASS, stary router i autostart Ollamy wyłączone, GPU CLEAR. Produkcja PAUSED. P5.3 przygotowany z wykorzystaniem procedury readiness P4; przed uruchomieniem ponowna kontrola 27 plików oraz korekta trybu dwóch niesekretnych katalogów drop-in do 0755, bez zmiany zawartości. P5.3 NOT RUN.

### Odbiór P5.3 i rozpoczęcie P5.4 — 2026-12-08

Produkcja RUNNING: systemd 12/12 aktywnych wymaganych usług/timera, Gateway health OK, capacity=2, per_gpu=1, brak recovery. Odczytowa weryfikacja 26/26 jawnych plików instalacji PASS; konfiguracja root-only sprawdzona przez P5.3. Krótki smoke produkcyjny obu Qwen4 i BGE 1024 PASS z zaobserwowanym bindingiem, warm BGE i powrotem IDLE. Telegram middleware PASS bez zewnętrznej wysyłki. InfoTAB API poprawione, firmware przygotowane w osobnej gałęzi bez OTA. P5.4 pozostałe lokalne próby klientów w toku; zewnętrzne E2E i nowy backup nadal OPEN.

### P5.4 lokalny odbiór i rozpoczęcie P5.5 — 2026-12-08

Lokalne próby klientów 7/7 PASS, bez zewnętrznego transportu; końcowy RM IDLE, leases=0, recovery=false. Stage K: minimalne rozszerzenie K3 config o 12 plików oraz szyfrowane sekrety schema 3 (direct-v2.env/native-api-key), bez zmiany polityki YubiKey. Regresje 7/7 PASS, historyczny schema 2 nadal PASS. Kod zaktualizowany w aktywnym checkoutcie oraz gałęzi roboczej. Daily/weekly uruchomiono istniejącymi usługami; wynik i szyfrowany backup wymagają odbioru. P5 nie jest zamknięty.

### P5.5 — aktualizacja odbioru 2026-12-08

Daily PASS, 26 plików konfiguracji, w tym 12/12 native config, bez sekretów w plaintext. Manualny age/YubiKey backup 20261208T162015Z, schema 3, 8 źródeł, oba nowe sekrety 2/2, niezależna weryfikacja offline PASS; fizyczny decrypt NOT RUN. Weekly backup PASS; pierwsza walidacja restore_knowledge FAIL: odtworzony index job zapisał HTTP 400, stary klient wysyłał /api/embed z keep_alive. Skorygowano wyłącznie restore_validate.py: zainstalowany klient DIRECT-V2, zatwierdzony Qwen4 Radeon, bez zmian RM i Gateway. Testy regresji Stage K 10/10 PASS. Istniejący retry systemd rozpoczął się 17:25:51 CET i uzyskał nowy weekly backup PASS; pełny restore w toku. Zachować FAIL pierwszej próby.

### P5.5 — druga korekta recovery (2026-12-08)

Dwie próby po pierwszej korekcie przechodzą reindeksację, lecz zatrzymują się na istniejącej bramce KnowledgeRuntime: native BGE LM0 numerical acceptance required before production RAG. Odczyt efektywnej konfiguracji aktywnych Gateway i Bridge potwierdził jawne true. Druga korekta restore_validate.py przekazuje wyłącznie flagę AI_BRIDGE_KNOWLEDGE_NATIVE_BGE_ACCEPTED z aktywnego Gateway, weryfikując właściciela procesu i niezmienność MainPID/ExecMainStartTimestampMonotonic; bez kopiowania pozostałych zmiennych i bez domyślnej akceptacji. Brak/false/duplikat/zmiana procesu oznacza FAIL. Zachowano izolowane endpointy PostgreSQL/Qdrant. Regresje 15/15 PASS w obu checkoutach. Poprawka zależy od działającego Gateway i dostępu bieżącego użytkownika do jego środowiska; brak dostępu kończy walidację FAIL. Kod produkcyjnego RM i Gateway nietknięty. Istniejący weekly uruchomiony ponownie 18:39 CET, końcowy wynik OPEN.

### P5.5 — odbiór końcowy Stage K (2026-12-08)

PASS: weekly zakończony 18:45:52 CET, pełne recovery PASS, 12283 odtworzone wektory Qdrant, 26 plików konfiguracji, 12/12 nowych native config niezależnie zweryfikowane, produkcyjny Qdrant bez zmian. RAG Qwen4 Radeon, 1 próba, 1 claim i 1 citation. Hermes SQLite 5/5, ERS i adaptery PASS. Monitor odświeżony PASS, issues=0; starsze evidence kwarantanny pozostaje odroczonym cleanup. Manualny szyfrowany backup schema 3 PASS, fizyczny decrypt NOT RUN, dotychczasowa polityka manualna bez zmian. P5.5-FINAL-ACCEPTANCE.json SHA-256 fc26846440c49791490a6af3b66419d7062c2bb360fd69df5c9e0c4e41eae982. P5.6 OPEN, bez merge.

### P5.6 — synchronizacja końcowa (2026-12-08)

Operator zatwierdził porządek w repo, CI i scalenie po pozytywnych bramkach. Niezależny audyt: 155/155 plików źródeł, 27/27 candidate, 26 jawnych celów instalacji, aktywny Stage K zgodny z gałęzią. Lokalny komplet pytest: 1418 passed, 9 skipped, 27 subtests passed, 11 warnings, exit 0; shell/Python/JS i gauge PASS. [Końcowy raport](P5-ACCEPTANCE.md). Wysyłamy tylko źródła, testy, niesekretne szablony i dokumentację; prywatne env, backupy, credential, modele i pełne evidence poza Git. P5.6 wymaga pozytywnego GitHub CI i merge; status potwierdza PR. Bez zmian działającej produkcji.
