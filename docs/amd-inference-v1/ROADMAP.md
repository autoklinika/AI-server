# AI Platform LAB V1 — AMD Inference

**ROADMAP V1.51 · 20.12.2026 · P3 STOP podczas kontroli Stage K · poprawka LAB · ponowienie NOT_RUN**

Celem jest porównanie Qwen4 AMD HIP EP z produkcyjnym llama.cpp b13171 na zadaniu Volvo ECM4 przy oknie 512K. Wynik NO_CHANGE jest pełnoprawną decyzją. Ten plik jest jedyną roadmapą. Przy kolejnych odbiorach aktualizujemy status, datę, wersje, identyfikatory dowodów, ograniczenia i decyzje w odpowiednim etapie. Gałąź lab/amd-inference-v1 od main. PR do main uruchamia platform-ci. Przed scaleniem sprawdzamy HEAD, CI i osobną zgodę. Bez wdrożeń z gałęzi.

## V1.51 — przerwane połączenie z WebUI LAB

Sesja ai-lab-p3-a74e420de80dac29.service. O 19:00:50 CET kontroler P3 przerwał działanie, gdy jednostka monitorująca Stage K miała aktywne zadanie. Dziennik systemd potwierdza rozpoczęcie i pomyślne zakończenie monitora w tej samej sekundzie. CLEANUP_OK o 19:00:51. LAB 0/8, VRAM 144,14 MiB, brak przyrostu pswpout i oom_kill.

Włączyliśmy w kontrolerze P3 istniejącą procedurę P2. Przy przejściowej zajętości monitora powtarza ona całą kontrolę maksymalnie trzy razy co sekundę. Dalsza zajętość, niewiarygodny raport i kolizja z kopią nadal powodują STOP. Bez zmian Stage K i produkcji. Sześć symulacji OK, rzeczywisty odczyt terminu kopii OK. Następna sesja przez ~/lab-ecm4. Do potwierdzenia ciągłość podczas pracy monitora. SHA256 p3.sha256 6f37f493838be8d8950875491f68fec991aca0d55919886969afb78b9a44b4d4. Wycofanie po zatrzymaniu P3 przez odtworzenie run.py i p3.sha256 z rollback/p3-stage-monitor.

## V1.50 — iPhone przez Tailscale

Po uruchomieniu ~/lab-ecm4 i kontroli API dostęp HTTPS na porcie 12443 hosta MagicDNS przez Tailscale Serve w trybie pierwszoplanowym na czas sesji. Tylko lokalne WebUI 18520, bez dostępu do portu silnika, bez Funnel i zmian reguł zapory. Kontrola tożsamości właściciela Tailscale i oddzielne logowanie LAB. Ograniczenie dotyczy konta, a nie pojedynczego urządzenia. Port nie izoluje ciasteczek. Warstwa wejściowa ASGI odrzuca obce ciasteczka i oznacza własne prefiksem oraz Secure. W Safari używać osobnego profilu LAB, aby rozdzielić również magazyny przeglądarki.

Test hosta przez HTTPS z weryfikacją certyfikatu, /health, HTTP 200, /api/config, WSS oraz powrót do poprzedniego stanu Tailscale OK. Test lokalny WebUI z profilem domyślnym OK. Symulacja obcego konta i Origin zwraca 403. Bez inferencji. Safari i pełny start sesji GPU z dostępem mobilnym NOT_RUN. Zakończenie ~/lab-ecm4 stop. Wycofanie po zamknięciu sesji przez odtworzenie run.py, web.py oraz p3.sha256 z rollback/p3-v149 i usunięcie własnych modułów mobilnych. SHA256 aktualnego manifestu 529cbe059703927aff3c1a540f88b07daaa4f5a5111cf1f86388daa952b2475a.

## V1.49 — sesja ECU Expert i dostęp lokalny

Na hoście ~/lab-ecm4 uruchamia lub dołącza do osobnej sesji tmux z kontrolerem P3. Sudo wyłącznie w terminalu operatora. Zamknięcie klienta pozostawia kontroler w tmux, a jego utrata nadal zatrzymuje FLM. Test na procesie sleep potwierdził przetrwanie zerwania terminala, powrót do tego samego PID i STOP. Bez autostartu, ponowień i omijania Stage K. Zatrzymanie przez Ctrl+C w sesji albo ~/lab-ecm4 stop. Nowy session.jsonl zapisuje zdarzenia nadzoru i powód obsłużonego STOP. Dotychczasowy próg swap pozostaje. Kontrola portów rozróżnia zajęty nasłuch i wygasające połączenia TCP. SHA256 p3.sha256 096e069c9204b3a356ddebe23669a95bc461210d14fbe2f7e799dbdd34cfed62.

Windows w LAN korzysta z istniejącego SSH i lokalnego przekierowania 127.0.0.1:18520 na 127.0.0.1:18520. Bez zmian SSH, zapory i sieci produkcji. Test klienta Windows NOT_RUN. WebUI 0.13.5 zwróciło HTTP 200 na hoście. Potwierdzono logowanie i wylogowanie administratora LAB, brak rejestracji, profil domyślny ecu-expert-ecm4-lab na qwen4-oga-hipep:35b-a3b, native i brak grantów. Nowy prompt systemowy bez odpowiedzi wzorcowych. Bez podłączania narzędzi ECM4, RTX, pamięci i danych produkcji. Przed porównaniem zapewnić ten sam profil i prompt po obu stronach.

Wycofanie po zamknięciu P3 obejmuje przywrócenie run.py, web.py i p3.sha256 z rollback/p3-v148, usunięcie własnego skrótu i skryptu lab-ecm4 oraz wyłączenie profilu przez panel LAB. Bez ingerencji w dotychczasowe dane. Uruchomienie GPU w nowej sesji i odbiór z czatu nadal NOT_RUN.

## V1.48 — P3 po poprawce xclbins

Próba ai-lab-p3-6d880c71135bce89.service, 17:11:06–17:17:43 CET. FastFlowLM 1.0.16 załadował Qwen4 na AMDGPU przez oga-hipep z katalogu HIP EP 0.5.6 i hipBLASLt 1.5.0. Ostrzeżenie o memlock 40613 MB nie zablokowało tej próby. Jeden generator 524288 pozycji, deklarowane 10240 MiB. GET /v1/models i dwa POST /v1/chat/completions HTTP 200. Wejścia 198 i 87 tokenów, wyjścia 26 i 8. Pełne wypełnienie 512K przez FLM NOT_RUN. SHA256 flm.log 4b42942e530e62d2209f7b11d8ea44797648aff0204dca93cec3ef0d907a1c6f.

Syntetyczny test Native Function Calling przez API PASS. Wymuszone lab_check, argument, ID i odpowiedź po zwrocie wyniku zgodne. Drugi krok odtworzył cały prompt po rozbieżności cache. Start Open WebUI 0.13.5 oraz utworzenie gniazda 17:11:48 potwierdzone. Wywołanie narzędzia z czatu i ECM4 NOT_RUN.

310 próbek, maksima VRAM 32,37 GiB, GPU 81%, edge 47°C, minimum MemAvailable 25,18 GiB, swap grupy 0. Ostatnia próbka 17:17:42 pswpout 113. Po zakończeniu o 17:18:24 odczyt 810, oom_kill 0. Powód zakończenia UNKNOWN. Obie jednostki zamknięte poprawnie przez systemd, porty wolne, VRAM 144,14 MiB, LAB 0/8, kontrole konfiguracji i Stage K OK. Bez ponowienia i zmian hosta. Następny krok to odbiór z czatu WebUI.

## V1.47 — P3, pierwsze uruchomienie

Próba ai-lab-p3-950e78016866c4d3.service, 17:06:41–43 CET. GET /v1/models zwrócił HTTP 200, model zgłaszał context_length 524288 oraz tools. Ładowanie domyślne i ponowne przy POST /v1/chat/completions przerwał wyjątek xclbins not found. HTTP 500, brak wyniku funkcji i uruchomienia WebUI. Ostrzeżenie o memlock 40613 MB odnotowano bez zmiany limitów. Jedna próbka 0% GPU i 144,14 MiB VRAM. Wykonanie na GPU i pojemność przez FastFlowLM UNKNOWN. Obie jednostki zakończone, LAB 0/8, porty wolne.

Wspólny kod LM_Config::_resolve_paths wywołuje utils::find_xclbin_path. Test z obiektem utils.cpp.o odtworzył wyjątek bez zmiennej i poprawnie wykrył katalog przy FLM_XCLBIN_PATH wskazującym p3/src/src. Poprawiono środowisko procesu w guard.py, bez dostępu do NPU. SHA256 p3.sha256 26817d7d77a85defb201a6a2a68e51d6741089773510b013ac98d9fec94e1562. Kontrola sum i cztery symulacje OK. Wycofanie przez odtworzenie pary guard.py i p3.sha256 z rollback/p3-v146 po zatrzymaniu P3. Ponowienie na GPU NOT_RUN. Komenda startowa bez zmian.

## V1.46 — przygotowanie P3

Na hoście w katalogu LAB/p3 skompilowano oficjalny FastFlowLM v1.0.16 (4bbd15c1e91b1e10bfaa334910257af880f62cb3), FLM_ENABLE_OGA_HIPEP=ON, FLM_USE_HRX=OFF, audio wyłączone. Zależności XRT 2.21.75 rozpakowane lokalnie. Brak globalnej instalacji. flm list potwierdza installed, tools i oga-hipep dla qwen4-oga-hipep:35b-a3b. Te same wagi AMD z P2, dowiązania w katalogu pakietu i dodatkowy config.json Qwen z rewizji 849378c8db0d4537b7c6731738147378729d8920, blob 9158e5703f20a821b60b0b32ee7f56c228a4ca29. HIPEP_PKG_ROOT wskazuje 0.5.6 z hipBLASLt 1.5.0. Jeden slot, jawne --ctx-len 524288. SHA256 p3.sha256 050b528c215237ee59aab76e46c100f22c21587b3d0d5018d68a8b09d3dc2ae2.

Open WebUI 0.13.5 w osobnym środowisku, baza SQLite, jeden administrator LAB, rejestracja wyłączona, tryb native, RAG bez lokalnego modelu. HTTP 200 na 127.0.0.1:18520 w teście lokalnym, /api/config potwierdza auth i wyłączoną rejestrację. FLM ma nasłuchiwać na 127.0.0.1:18521 tylko we wspólnej prywatnej sieci jednostek. WebUI przez prywatne gniazdo i systemd-socket-proxyd na lokalnym porcie. Bez publikacji poza hostem. Brak integracji narzędzi ECM4, RTX, profili i poprzednich rozmów.

Nadzór P3 korzysta z osobnego procesu w jednostce systemd i sygnału po kontroli zasobów. EOF lub brak odświeżenia przez 15 s rozpoczyna zamykanie. KillMode=control-group, BindsTo dla WebUI, limit do okna Stage K. Symulacje EOF, opóźnienie, stary sygnał i utrata procesu OK. Test systemd użytkownika z procesem sleep potwierdził zamknięcie po EOF. Dotyczy nowego startu P3, stare skrypty P2 pozostawiono bez zmian. Kontrola modelu i bibliotek bez inferencji zakończona, po zwolnieniu blokady LAB 0/8, VRAM 144,14 MiB. Od końca P2 globalny pswpout wzrósł 112 → 113, oom_kill 0.

Start lokalny operatora `sudo -v && ~/lab-p3`. Przed dostępem do UI skrypt testuje /v1/models, deklarację 524288 i tools, syntetyczny lab_check, tool_call_id, powrót wyniku i ścieżki bibliotek. Logi w results/ai-lab-p3-*.service. Próba API na atrapie OK. Rzeczywista inferencja FLM, wspólna przestrzeń sieciowa, wywołania z interfejsu i odbiór ECM4 NOT_RUN. Rekord 512K w API nie dowodzi pełnej pojemności. Hasło lokalne przez ~/lab-p3-password w osobnym terminalu. Ctrl+C kończy P3. Po zatrzymaniu sprawdzić obie jednostki, porty, VRAM, tryb i Stage K. Wycofanie po decyzji operatora obejmuje dwa skróty i własny katalog p3 z bazą. Nie podążać za dowiązaniami do modelu. Bez zmian produkcji.

## V1.45 — wynik 512K

Seria p2-20261220-163231-06739c49. Sonda HIP EP 0.5.6 z hipBLASLt 1.5.0 zakończyła pełne 524 032 + 256 tokenów i zapisała P2_OK. Sprawdzono skrót wejścia, 256 znaczników i odtworzenie trzech kodów w kolejności (PASS). SHA256 probe.log `3bda34da71f33e8e83f154b28f5a479f14878de6d3e7400e65a842a055e684bf`.

Ładowanie 10,47 s. Append 1066,17 s (491,51 tok/s), TTFT od początku Append 1066,17 s, generowanie 14,57 tok/s. Żądanie 1085,87 s. Systemd 18 min 18,217 s. W dostępnych próbkach VRAM do 35,17 GiB, MemAvailable od 23,97 GiB, edge do 82°C. Bez przyrostu pswpout i oom_kill. Pełne maksima i energia UNKNOWN.

Kontroler STOP z błędem sudo (kod 1), terminal odłączony. Telemetria kontrolera kończy się o 16:45:35, niezależny odczyt od 16:47:38. Proces przetrwał utratę nadzoru. Systemd potwierdza samodzielne poprawne zakończenie o 16:50:52. Po próbie jednostka nieaktywna, 144,14 MiB VRAM, LAB 0/8, brak kolejek KFD, NPU uśpione, kontrole konfiguracji i Stage K OK. Pełna kontrola właścicieli urządzeń przez sudo UNKNOWN. Brak pełnego PASS nadzoru. Przed kolejnym obciążeniem zapewnić przerwanie własnej jednostki po utracie nadzoru. Następny cel to P3 i porównanie ECM4, bez benchmarków pośrednich.

## V1.44 — obowiązujący plan do decyzji o ECM4

1. **P2** — jedna bezpośrednia próba pełnego okna 524 288. Bez powrotu do 16K i bez testów pośrednich.
2. **P3** — Open WebUI LAB, wybrany backend, narzędzia i zgodność API. Tylko potrzebne elementy P7. Bez równoległego zarządzania produkcją.
3. **P8** — ten sam B3 COOP V4.1 na kopiach ECM4, identyczne warunki dla AMD i b13171 w LAB. Osobno wynik techniczny, współpraca, czas całkowity i koszt kontekstu.
4. **P9** — decyzja lub NO_CHANGE. P4–P6, pełne P7 i 1M odłożone. Zachowujemy numery dla ciągłości. P1.6E STRICT_FAIL pozostaje ograniczeniem oceny.

### Przygotowanie 512K

Host harrypotter-AI-Series, katalog LAB benchmarks/p2-512k. Operator uruchamia `sudo -v && ~/lab-test-512k`. Wyłącznie lokalny terminal. Bez powtórzeń. Ctrl+C zatrzymuje własną próbę. Po STOP pozostajemy w LAB. Wyniki lokalne w results/p2-*/summary.json i results/ai-lab-p2-524288-*.service/. Wycofanie po zakończeniu polega na usunięciu własnego skrótu i katalogu próby. Starszy P2 zachowany.

Natywna tokenizacja 524 032 + 256, pozycje kodów 52 416, 261 981 i 471 546. Jedno żądanie, chunk_size 2048. SHA256 run.py `e26b6c19ee4a91dd6c917aebb067efe5313cd60d4840e43a185d7e7b87ca6fc4`. Kontrola bez inferencji zakończona kodem 0, zweryfikowano 16 plików modelu i 423 + 1732 pliki środowisk. LAB 0/8, Stage K bez zmian.

MemAvailable 26,75 GiB, wolne VRAM 95,86 GiB. Model na dysku 42 049 039 155 B. Graf text.onnx zawiera 10 par KV FP16 i 30 warstw rekurencyjnych. Przy 2 głowach KV i wymiarze 256 szacunek pojedynczego KV wynosi 10 GiB. Wymiar cache jest dynamiczny. Kontrola przed startem liczy pełny model, 40 GiB KV dla 40 warstw i 1,25 GiB indeksów bez kompresji. Pozostaje 15,45 GiB na pozostałe alokacje w tym scenariuszu. Szczyt RAM, VRAM, bufory robocze i czas UNKNOWN.

Jednostka bez swapu, limity RAM i dotychczasowe kontrole sprzętu, usług i Stage K. Tylko dla tej próby jeden przyrost globalnego swapu do 52 KiB przy PSI full avg10=0,00 jest rejestrowany bez STOP. To wielkość poprzedniego zdarzenia, nie limit producenta. Kolejny przyrost, przekroczenie, swap jednostki lub OOM zatrzymują próbę. Sprawdzono logikę na sztucznych licznikach. Brak zmian parametrów systemowych.

## Historia decyzji i pomiarów

**Decyzja V1.1.** Przyjęto naprzemienne tryby PRODUKCJA i LAB. Zastępują pomysł dołączania eksperymentów do produkcyjnego RM. W V1.2 zatwierdzono przygotowanie narzędzia i trzech poziomów powrotu. Następnie zatwierdzono jedną próbę bez obciążenia. Zatwierdzono poprawki V1.4 oraz symulacje. Zatwierdzono drugą próbę bez obciążenia. Po przerwaniu powrotu operator wznowił restore i potwierdzono działanie produkcji. Zatwierdzono poprawki i wykonanie próby 3 bez obciążenia. Powrót automatyczny potwierdzony. Operator odebrał P0.1 i zatwierdził pobranie HIP EP oraz analizę statyczną. Bez zgody na kolejną przerwę, restart hosta, model lub uruchomienie GPU.

## V1.43 — P2, odbiór pierwszej serii

Seria p2-20261220-160952-8194ec13. STOP. SHA256 summary.json `59b9b96e9141c3f41dda70a8d1aa9bc84b93dff4f5b9a339bf46281993ee7674`. Warunki i konfiguracja wg V1.42. Potwierdzone biblioteki HIP EP 0.5.6 i hipBLASLt 1.5.0. Ograniczenie numeryczne P1.6E STRICT_FAIL pozostaje otwarte.

2K PASS w zakresie pomiaru i odtworzenia. 4 × 1792 + 256 tokenów, 1024 znaczniki czasu, identyczne odpowiedzi i poprawna kolejność wszystkich kodów 4/4. Ładowanie 10,526 s. Pierwsze żądanie TTFT 6,511 s, generowanie 27,02 tok/s, całość bez ładowania 15,973 s. Mediany trzech rozgrzanych prób TTFT 1,738 s, efektywna szybkość Append 1031,22 tok/s, generowanie 31,50 tok/s, żądanie 9,853 s. Maksima z 74 próbek VRAM 21,513 GiB, GPU 99%, edge 70°C, PPT 54,151 W. Minimum MemAvailable 26,02 GiB. Szacunek z próbek PPT 1962 J i 0,522 tokenu wyjściowego/J z ładowaniem, bez pomiaru całego hosta.

16K STOP w czasie przetwarzania 16 128 tokenów wejścia przed pierwszym tokenem wyjścia. Ładowanie 10,554 s. W 25 próbkach odnotowano maksymalnie 21,077 GiB VRAM i 58°C, minimum MemAvailable 25,90 GiB. Globalny pswpout wzrósł z 99 do 112 stron po 4096 B, pswpin i oom_kill pozostały zerowe. MemorySwapMax=0 dla jednostki, zapisane próbki swap grupy równe zero. Kontrola globalna zatrzymała pomiar przed odczytem grupy w chwili zdarzenia. Źródło zapisu UNKNOWN. Brak podstaw do oceny granicy kontekstu. 32K i 64K NOT_RUN.

Po STOP jednostka nieaktywna. VRAM spadła z 6,08 GiB tuż po zatrzymaniu do wyjściowych 144,14 MiB o 16:13:24 CET. LAB 0/8, brak kolejek KFD, NPU uśpione, kontrole instalacji, stanu, Stage K i błędów GPU bez zastrzeżeń. Bez zmian produkcji i bez ponowienia. Zalecenie przed kolejnym 16K to zapis pełnej próbki systemu i grup przy STOP bez osłabiania zabezpieczeń.

## V1.42 — P2, automatyczna seria 2K, 16K, 32K i 64K

Operator wybrał A. [Źródła P2](../../tools/amd-inference-v1/p2). Uruchomienie lokalne `sudo -v && ~/lab-test-p2` przez operatora. Wyłącznie tryb LAB. HIP EP 0.5.6, hipBLASLt 1.5.0, Core 10.2.0, ten sam model AMD i rewizja co V1.41. Ograniczenie P1.6E STRICT_FAIL pozostaje otwarte.

| Okno łączne | Wejście | Limit wyjścia | Pozycje kodów wg długości prefiksu |
|---:|---:|---:|---|
| 2048 | 1792 | 256 | 191, 856, 1521 |
| 16384 | 16128 | 256 | 1616, 8031, 14446 |
| 32768 | 32512 | 256 | 3266, 16231, 29171 |
| 65536 | 65280 | 256 | 6541, 32606, 58671 |

Natywna tokenizacja i konfiguracja wszystkich czterech wejść zweryfikowane bez tworzenia modelu. Cztery osobne jednostki wykonywane kolejno. W każdej jeden start modelu, pierwsze żądanie osobno i trzy rozgrzane z nowym generatorem, chunk_size 2048, bez losowania. W obrębie okna identyczny prompt. Pierwsze wywołanie nie gwarantuje zimnego cache całego systemu. Kody ALFA, BETA, GAMMA oceniane w kolejności w pierwszej linii, potem zadanie wyliczania liczb. Jest to test odtworzenia trzech informacji, bez oceny całej jakości modelu. Mediany tylko przy czterech pełnych identycznych odpowiedziach. Odtworzenie oceniane oddzielnie. P2_REVIEW i REVIEW wymagają analizy wyników.

Czasy ładowania, Append oraz TTFT od początku Append, generacja (N−1)/(tN−t1), czas żądania, monitor pamięci, PSI, swap, OOM, temperatur, aktywności GPU i PPT. Energia metodą trapezów z dostępnych próbek PPT obejmuje także ładowanie w obserwowanym przedziale. Tokeny wyjściowe/J odnoszą się do tego czujnika, nie do całego hosta ani wyłącznie dekodowania. Profil operatorów, ponowne użycie cache i koszty narzędzi wymagają odrębnych prób.

Przed każdym poziomem kontrole integralności, stanu LAB, urządzeń i Stage K. Dodatkowy zapas VRAM na podstawie pełnego KV F16 dla 40 warstw, dwóch głów KV i wymiaru 256 jest oszacowaniem. Pamięć rzeczywista UNKNOWN. Błędy, niepełna generacja, zmiana kampanii lub nieudane zwolnienie zasobów zatrzymują serię. Brak automatycznej zmiany trybu. Ctrl+C przerywa serię i uruchamia sprzątanie. Zachować terminal do końca kontroli. Każda jednostka ma lokalne dowody. Zbiorcze results/p2-*/summary.json aktualizowane po każdym etapie. Po zakończeniu ponownie zweryfikować stan LAB. Wycofanie po zwolnieniu jednostki przez odłączenie ~/lab-test-p2 i archiwizację benchmarks/p2. P1.7D pozostaje bez zmian.

Przygotowanie PASS. Kompilacja, 8/8 symulacji, 423 i 1732 pliki środowisk, 16 plików modelu, LAB 0/8. Inferencja P2 NOT_RUN. SHA256 sondy `2e98225f163d10dc08c7bb440a94f31c59ba0916975dbc07f49c3fa0a175680b`, run.py `6728c42f8d6c2d40eaef689a5fdadbc944a08169257673fb2815d69bbd52992b`, inputs.json `5504c547ec734ae87d9f987eaf71b5448506fa3f72c754c1b0eeeb9753396a0a`.

## V1.41 — Qwen4 speed po aktualizacji hipBLASLt

20.12.2026, 15:59:52–16:00:43 CET. Jednostka ai-lab-p17d-blas150-speed-afc409660b110c8c.service, SPEED_REVIEW i P17_OK. Potwierdzone mapowania HIP EP 0.5.6, hipBLASLt i TensileLite z katalogu wersji 1.5.0. Utworzenie modelu 10,433 s. Cztery pełne próby po 60 tokenów wejścia i 256 wyjścia. Zweryfikowano 1024 znaczniki czasu. Wszystkie odpowiedzi identyczne bajtowo z próbą V1.31 na hipBLASLt 1.4.1. Generacja kolejno 27,483, 32,040, 32,060 i 32,038 tok/s.

| Mediana po rozgrzaniu | 1.4.1 | 1.5.0 |
|---|---:|---:|
| Generacja (tok/s) | 32,009 | 32,040 |
| Append (tok/s) | 301,26 | 303,47 |
| TTFT od Append (ms) | 199,33 | 197,87 |
| Czas żądania (s) | 8,187 | 8,178 |

Różnica generacji +0,096% nie wykazuje istotnej korzyści w tym krótkim teście. PASS dotyczy wykonania pomiaru. Przypisanie operatorów modelu UNKNOWN, P1.6E STRICT_FAIL pozostaje otwarte.

66 próbek, maks. VRAM 21,096 GiB, min. MemAvailable 26,165 GiB, maks. edge 56 °C i GPU 99%. Systemowy licznik PSI full wzrósł o 14,38 ms, bez nowych zapisów swap ani OOM. Brak błędów kontroli końcowej, Stage K OK. Lista infotab_events pusta, rzeczywiste użycie wyjątku niepotwierdzone. Po próbie VRAM 144,14 MiB, LAB 0/8, 42 sumy zgodne, brak kolejek KFD i portów produkcji, NPU uśpione, uprawnienia sondy i narzędzi 0600. Bez ponownego uruchomienia. Rollback zgodnie z V1.40 i V1.33.

Lokalne SHA256

- status.json `2b564d5c3e9b0deded610591409b6de324d0e5aca15b6fedae922f23c2813f83`
- probe.log `4ad8e66e946459311b76b0208462bdf9f6f1d1620a8b7f31f9a79018cd454434`
- monitor.jsonl `1421607e2766b10fb22638f9b0d960f04223a37126ad57ca8874fb2dd8fa536c`

## V1.40 — kontrola odczytu RTX i oddzielne raportowanie STOP

Decyzja A. Nowy skrót `~/lab-test-p17d-guard speed` w LAB. Zmiana działa tylko w procesie P1.7D na Radeonie z hipBLASLt 1.5.0. Oryginalny skrypt diagnostyczny, sterowanie trybem, produkcja, InfoTab i Stage K bez zmian. Sonda pomiarowa identyczna z V1.31.

Kontrola właścicieli przed, podczas i po próbie dopuszcza wyłącznie dokładne wywołanie odczytowe nvidia-smi z InfoTab. Weryfikuje sumy plików InfoTab, aktywną usługę użytkownika, PID rodzica, cgroup, UID, ścieżkę, właściciela, uprawnienia i SHA256 programu, pełne argumenty, stałość identyfikatora startu procesu i zestaw monitorowanych urządzeń ograniczony do /dev/nvidiactl i /dev/nvidia0. Nieweryfikowalny proces pozostaje w kontroli właścicieli. Zdarzenia zapisuje pole infotab_events. Nie ma globalnego wyjątku dla nvidia-smi. Skan jest próbkowany i nie gwarantuje wykrycia obciążenia między odczytami.

Pierwotna przyczyna w primary_error i reason, błędy kontroli końcowych w cleanup_errors. Tylko przy końcowej kontroli zajętego monitora Stage K do trzech dodatkowych sprawdzeń co sekundę. Brak automatycznego ponowienia benchmarku. Nierozwiązany błąd nadal powoduje STOP.

Weryfikacja 27/27 symulacji OK, 423 i 1732 pliki środowisk oraz 16 plików modelu zgodne. Stan LAB 0/8, brak kolejek KFD, NPU uśpione, InfoTab i timer monitora aktywne. Faktyczna równoległa obserwacja InfoTab oraz wydajność GPU NOT_RUN. Po próbie sprawdzić zdarzenia, mapowanie BLAS, odpowiedzi, czasy, zwolnienie urządzeń i stan LAB. Wycofanie przez powrót do poprzedniego skrótu lab-test-p17d-diag i odłączenie nowego po zakończeniu próby.

SHA256 guard.py `7ccdd0004ea25ffde1be072be0bbefead99442d9db08311f8d0906a28acd38ad`, test-guard.py `ec7c9610f4de68b5175a20069bbe2fb7a34dbe21e4cff7dd3c60733c2821b900`.

## V1.39 — powtórzenie z diagnostyką właścicieli urządzeń

20.12.2026, 15:01:35–15:01:41 CET. Jednostka ai-lab-p17d-blas150-speed-499dbd40a1febd8e.service. O 15:01:39,518 skan wykrył dodatkowy PID 47656, nvidia-smi w grupie infotab-services-api.service, z deskryptorami /dev/nvidiactl i /dev/nvidia0. Warunek wyłączności obejmuje wszystkie akceleratory. Kod InfoTab GET /resources wywołuje odczyt parametrów RTX przez nvidia-smi --query-gpu przy odświeżaniu cache (TTL 3,5 s). Nie zapisano argumentów tego konkretnego procesu ani tożsamości klienta. Przyczyna poprzedniej próby V1.38 pozostaje UNKNOWN.

O 15:01:40 zatrzymano własną jednostkę. O 15:01:41 podczas końcowej kontroli uruchomił się monitor Stage K i jego stan przejściowy przesłonił pierwotny powód w polu reason. Monitor zakończył się z sukcesem, raport PASS. Sprawdzono pole device_stop i kolejność zdarzeń. Brak LOAD_S i MEASURE. Generacje 0/4, wydajność UNKNOWN, brak podstaw do porównania z V1.31.

Po zatrzymaniu VRAM 144,14 MiB, bez wzrostu zapisów swap i OOM, LAB 0/8, brak kolejek KFD i portów produkcji, NPU uśpione, kontrole 42 sum i dziennika GPU OK, uprawnienia 0600. Bez zmian InfoTab, Stage K, ochrony i produkcji. Zalecane powtórzenie poza odświeżaniem /resources i oknem monitora. Przy kolejnych pracach oddzielić przyczynę STOP i błędy kontroli końcowej. Rollback skryptu jak w V1.38.

SHA256 status.json `d12a5e4c69878cd2e4a548b24f0700a3789599e35f8c96085eded489e252bdce`, monitor.jsonl `b51b37b3fa89a88b746c1ade302482cf3b248547c5f28e3aecb44c490c287c4c`.

## V1.38 — zatrzymanie P1.7D przed pomiarem

20.12.2026, 14:58:52–14:58:55 CET. Jednostka ai-lab-p17d-blas150-speed-d723d5423879a10b.service. HIP wykrył 0000:c6:00.0. Kontrola właścicieli otwartych urządzeń zwróciła „Obcy właściciel urządzenia”. Brak LOAD_S i MEASURE, 0/4 generacji. Mapowanie hipBLASLt w tej próbie UNKNOWN. Skan obejmuje także inne urządzenia niż Radeon. Nie zapisano PID ani urządzenia, dziennik nie rozstrzyga tożsamości procesu. Brak podstaw do przypisania STOP aktualizacji BLAS.

Zwolniono własną jednostkę i przywrócono uprawnienia 0600. VRAM przed i po 144,14 MiB, bez wzrostu zapisów swap i OOM. LAB 0/8, 42 sumy zgodne, brak kolejek KFD i nasłuchów produkcji, NPU uśpione, kontrole Stage K i błędów GPU OK.

Osobny skrót ~/lab-test-p17d-diag speed zachowuje sondę i warunki STOP. W razie powtórki odczytuje PID ze skanu, po czym próbuje ustalić nazwę, cgroup i widoczne urządzenia z /proc bez dodatkowych uprawnień. Proces może wcześniej zniknąć. 21/21 testów symulacyjnych OK. Bez automatycznego ponowienia. Wycofanie przez odłączenie skrótu diagnostycznego, oryginał zachowany.

SHA256 diag.py `4efd5d08aa53c6c27c2b9c1dbddc0ea4581fac00f86415488ccf85d2f214aa16`, status.json `dd49550bb20ae4365ce53778df68f70515df11b65b143cc758568049ebf2d730`, probe.log `a0e6380229687c103c087e476b5718f979e03846321c4ca803e43e0afb8e5ae9`.

## V1.37 — kontynuacja Qwen4 z ograniczeniem FP16

Operator wybrał C. Kontynuujemy pomiary w LAB. Wynik P1.6E pozostaje STRICT_FAIL, wpływ na jakość Qwen4 UNKNOWN. P1.6F odłożone. Bez zmiany tolerancji, wdrożenia i powrotu do produkcji.

Następna próba to P1.7D speed na hipBLASLt 1.5.0 zgodnie z V1.30. Potwierdzono identyczny SHA256 sondy jak w V1.31, ścieżkę skrótu do wariantu 1.5.0 oraz zgodność 423 plików środowiska i 1732 bazowych. LAB 0/8, Radeon 34 °C, 144,14 MiB zajętej VRAM. Lokalny start wymaga terminala i sudo. Po zakończeniu sprawdzić mapowanie BLAS, identyczność odpowiedzi także względem V1.31, TTFT, medianę trzech pełnych rozgrzanych generacji względem 32,0091 tok/s, pamięć i stan LAB. Rollback zgodnie z V1.33.

## V1.36 — P1.6E, powtarzalne reszty zależne od układu składników

20.12.2026, 14:51 CET. Jednostka `ai-lab-p16e-4fff3ddae7f3f209.service`. Wszystkie 11 rund wykonane. STRICT_FAIL. W każdej rundzie zgodne bajtowo A, B i referencja z próbą CPU, pre i post identyczne, synchronizacja rc=0. Każdy oczekiwany wynik niezerowy zgodny dokładnie. Rozbieżności wyłącznie w postaci liczb subnormalnych FP16 przy oczekiwanym zerze.

| Runda | Wariant | Różnice na 65 536 | Maks. błąd bezwzględny |
|---|---|---:|---:|
| 1, 2, 3, 11 | Bazowa i powtórki | 2412 każda | 3,159046 × 10⁻⁶ |
| 4 | Odwrócone K | 2418 | 3,874302 × 10⁻⁶ |
| 5 | Negacja A | 2417 | 3,159046 × 10⁻⁶ |
| 6, 7, 8, 9 | Bez ujemnych, A zerowa, B jednostkowa, znaki naprzemienne | 0 każda | 0 |
| 10 | Dwa bloki znaków | 65 536 | 2,384186 × 10⁻⁷ |

Powtórki identyczne bajtowo także z P1.6D 1.5.0. Odwrócenie K zmienia 2406 wartości względem bazowej. Po skorygowaniu znaku w rundzie 5 zmienia się 121. W rundach 9 i 10 każdy iloczyn skalarny składa się ze 128 składników +1 i 128 składników −1. W 9 wszystkie zera dokładne, w 10 każdy wiersz ma cztery pasy po 64 kolumny o wartościach kolejno −2⁻²², +2⁻²², −2⁻²², +2⁻²². Potwierdzono każdą komórkę.

Ślad ORT wskazuje 11 wykonań LAB-HIP. hipBLASLt 1.5.0 wskazuje rozwiązanie 1124, MT64x32x64, FP16 na wejściu i wyjściu, COMPUTE_32F, alfa 1, beta 0. Dokładna nazwa kernel_name odnaleziona w pliku .co gfx1150. Analiza statyczna potwierdza instrukcje v_wmma_f32_16x16x16_f16 i v_cvt_f16_f32. Rozkład reszt odpowiada szerokości kafla. Problem zależy od rozmieszczenia składników w tej ścieżce GEMM. Same dokładne działania na tych małych liczbach całkowitych i końcowa konwersja zera nie wyjaśniają reszt. Nie ustalono instrukcji wprowadzającej odchylenie ani wpływu na Qwen4. Do rozdzielenia przyczyn wskazana próba bez ORT z bezpośrednim hipBLASLt i kontrolą innym kernelem.

Po teście LAB 0/8, VRAM 144,14 MiB, brak kolejek KFD i portów produkcji, NPU uśpione, kontrole 42 sum, Stage K i dziennika GPU OK, sonda 0600. Bez zmian hosta podczas analizy. Wycofanie jak w V1.35.

Dowody lokalne SHA256

- status.json `f05f640f0e425c2d4a11f755a2a086895c319f186b4d77ffe582358172addd9d`
- blas.log `ca77fed283215d4fc0dea75d9a3936c5f768d7d172b3bd57ae3c64d1cdb872dc`
- profil ORT `788de7ca61eaf69c33efcc632d86d0a6e49361c00e3cf52d19577b5e1fd051e0`
- round10-post.bin `d1237898b9cac58e266e3edfd8fbdd82ca02ebc65e7a74ab61ebf742ac36e2d5`

## V1.35 — P1.6E, diagnostyka numeryczna

Decyzja B. Osobna sonda benchmarks/p16e dla hipBLASLt 1.5.0. Pozostawiono P1.6D bez zmian. Zakres obejmuje 11 wywołań 256 × 256 w jednej sesji. Rundy 1–3 i 11 powtarzają identyczne dane z P1.6D. Runda 4 odwraca wspólną oś K obu macierzy, 5 neguje A, 6 używa wartości bezwzględnych, 7 zerowej A, 8 jednostkowej B. Przy A złożonej z jedynek rundy 9 i 10 porównują znaki naprzemienne i dwa bloki przeciwnych znaków. Obie mają dokładne zero na całym wyjściu. Test nie narzuca kolejności wewnętrznych instrukcji GPU.

Ścisła równość liczbowa pozostaje wymagana dla STRICT_PASS. Sonda kontynuuje zbieranie danych tylko dla stabilnych reszt subnormalnych przy oczekiwanym zerze. Każda taka reszta oznacza STRICT_FAIL i kod 1 po zebraniu danych. Inne niezgodności lub problem synchronizacji przerywają próbę. Zapisy A, B, ref, pre, post, profil ORT, próba rejestracji szczegółów hipBLASLt. Walidator P1.6E wiąże przypisanie pojedynczego MatMul z nazwą podgrafu LAB-HIP, typem, kształtami i liczbą wykonań. Dostępność nazwy kernela UNKNOWN.

CPU 11/11, 720 896 zgodnych wyników. Celowo uszkodzony wynik zatrzymał sondę. Walidator rozpoznał ślad z V1.34, odrzucił m.in. provider CPU, błędny operator i zmiany po synchronizacji. Symulacja na danych z V1.34 zachowała 2412 różnic jako FAIL. Weryfikacja 1732 i 423 plików OK, LAB 0/8. GPU NOT_RUN, lokalny start przez sudo -v && ~/lab-test-p16e. Po teście sprawdzić zwolnienie urządzenia, stan LAB i sumy produkcji. Wycofanie przez odłączenie skrótu i archiwizację benchmarks/p16e po zakończeniu jednostki.

SHA256 sondy `1119d1b56c1c01f005bd137a3fd83c5d38c2d8a64e953610a06cf85a9061d8b5`, run.py `28d846857c479674297c4a3533cfede42ec7ea5c4311ace699961874ca5e81f1`.

## V1.34 — P1.6D po aktualizacji hipBLASLt

20.12.2026, 14:46 CET. Jednostka `ai-lab-p16d-blas150-d064ded296d66417.service`. Potwierdzone mapowanie libhipblaslt.so.1 zgodnej z SHA256 V1.33, TensileLite i danych gfx1150 z nowego środowiska. Graf przypisał MatMul do LAB-HIP, profil ORT potwierdził jedno wykonanie podgrafu LAB-HIP. STOP po pierwszej rundzie wskutek ścisłego porównania w C. Rundy 2 i 3 NOT_RUN.

Macierze A, B i referencja identyczne bajtowo z próbą V1.32. W obu próbach dokładne wszystkie 63 079 wyników niezerowych, różnice wyłącznie wśród 2457 oczekiwanych zer. Obrazy przed i po synchronizacji jednakowe wewnątrz każdej próby.

| Metryka rundy 1 | 1.4.1 | 1.5.0 |
|---|---:|---:|
| Rozbieżności na 65 536 | 2417 | 2412 |
| Dokładne zera | 40 | 45 |
| Maksymalny błąd bezwzględny | 3,457069 × 10⁻⁶ | 3,159046 × 10⁻⁶ |
| Średni błąd bezwzględny całej macierzy | 2,648994 × 10⁻⁸ | 2,580509 × 10⁻⁸ |

Porównanie pozycji wykazało 2390 wspólnych rozbieżności, 27 zniknęło i 22 pojawiły się po aktualizacji. Zjawisko pozostaje. Pojedyncza para prób nie rozstrzyga powtarzalności ani przyczyny zmiany. Przed przypisaniem różnicy wersji biblioteki zalecane powtórzenie na tym samym środowisku. Wpływ na Qwen4 UNKNOWN.

Po próbie 144,14 MiB VRAM, LAB 0/8, brak kolejek KFD i nasłuchów produkcji, NPU uśpione, kontrole 42 sum, Stage K i dziennika GPU OK. Bez zmian hosta podczas analizy. Rollback zgodnie z V1.33.

Lokalne SHA256

- round1-pre.bin i round1-post.bin `13c8ebf7ff4b99f5f5c5af4ab169342e7b34f5ec726ab7cde94b767645f12676`
- probe.log `be893d55cde064a074b54cb45f583683261fe2e5a34ff8b906ebb45319c9c079`
- profil ORT `8d4472331b80608056abfde9d52ba672f95235631d1f965816811eb55966f1d5`

## V1.33 — aktualizacja hipBLASLt w LAB

Na polecenie operatora przełączono skróty lab-test-p16d i lab-test-p17d na katalogi benchmarks/p16d-blas150 i benchmarks/p17d-blas150. HIP EP 0.5.6 i ROCm Core 10.2.0 pozostają w tej samej wersji. Izolowany katalog runtimes/hipep-0.5.6-blas150/lib zawiera hipBLASLt 1.5.0 (kod wersji 100500), Tensile gfx1150, libtensilelite-host, Origami, rocRoller i libomp. Poprzedni hipBLASLt 1.4.1 (100401) pozostał w oryginalnym środowisku. Bez zmian systemowych, instalacji DEB, zmian usług i wykonania obliczeń GPU.

[Oficjalne repozytorium AMD](https://stable.repo.amd.com/rocm/core/packages/ubuntu2604/), wersja 10.2.0-2. Podpis InRelease AMD, SHA256 Packages.gz i pakietów zweryfikowane. Skróty SHA256

- amdrocm-blas-host10.2 `6cb10dc88d92c281b15f2e8e69955f6d650a8d65a77213c372d9eb59721517a8`
- amdrocm-blas10.2-gfx1150 `14ff0e22837b507a4f8c3f2bf3044cf526df9d8e315e8e8739aff38745556122`
- amdrocm-llvm10.2 dla libomp `f7aef5f955d375680fb7ebdbb40f245230fbd7ef303593968dec67c7366916e2`
- libhipblaslt.so.1 `723a5cd897af5ced5a5bf4783f79c5606e5bc54f4a09ba217736e8eedb2e8873`
- manifests/blas150/runtime.sha256 `55141a1bd8256114cbdd6b59dcc59cd9790010cefd522c87033779ceb1aba360`

Kontrola 423 plików nowego środowiska, 1732 bazowych, 16 modelu i 20/20 symulacji P1.7D OK. Zweryfikowano rozwiązywanie zależności, jawne załadowanie obu nazw BLAS do jednego mapowania oraz polecenia systemd bez uruchamiania jednostek. Potwierdzenie mapowania przy MatMul, wpływ na reszty i wydajność UNKNOWN. Kryterium ścisłej zgodności i ograniczenie walidatora z V1.32 pozostają bez zmian. LAB 0/8, bez nowych zapisów swap i OOM.

Rollback przy bezczynnych sondach pod blokadą kampanii przez przywrócenie obu dowiązań zgodnie z manifests/blas150/previous.json (SHA256 `b690c92a1d5a169e8d2e4398136877baee4b262eadb7d669daa43a3b42586ad4`). Zachować wyniki historyczne.

## V1.32 — P1.6D, analiza MatMul FP16

20.12.2026, 14:25 CET. Jednostka `ai-lab-p16d-973c0cf12d3d7b44.service`. STOP w pierwszej rundzie z powodu wymagania dokładnej równości. Rundy 2 i 3 NOT_RUN. Macierze A, B i referencja identyczne bajtowo z próbą CPU. Niezależne przeliczenie zliczające dodatnie i ujemne iloczyny potwierdziło 65 536 wartości referencyjnych. Graf przypisał MatMul LAB_MM do LAB-HIP, profil potwierdza jedno zdarzenie wykonania w LAB-HIP. Nie zaobserwowano węzła CPU. To dowód dla sondy syntetycznej, nie dla sesji Qwen4.

- Wszystkie 63 079 niezerowych wyników dokładne. Spośród 2457 oczekiwanych zer 40 dokładnych i 2417 niezerowych wartości subnormalnych FP16 po skasowaniu dodatnich i ujemnych składników. Zakres od −50 do +58 jednostek 2⁻²⁴. Maksymalny błąd bezwzględny 0,0000034570694. Bez NaN i nieskończoności.
- Synchronizacja HIP zwróciła 0, zmienionych elementów 0, pozostałości znacznika 999 brak. Obrazy przed i po mają ten sam SHA256. Zwykła konwersja dokładnego zera na FP16 nie wytwarza tych wartości. Precyzyjne źródło reszt wewnątrz ścieżki LAB-HIP UNKNOWN. Samo załadowanie hipBLASLt nie identyfikuje użytego kernela.
- Dodatkowy problem walidatora. Profil podaje nazwę podgrafu LAB-HIP_15705877480078229111_0 zamiast MatMul. Walidator literalny odrzuciłby taki ślad nawet po zgodnych obliczeniach. Obecny STOP wystąpił wcześniej w sondzie C. Bez zmian kryteriów i kodu. P1.6 nadal FAIL dla ścisłej zgodności.
- Dalsza diagnostyka wymaga identyfikacji kernela, porównania z bezpośrednim wywołaniem tej samej implementacji GEMM i kontroli bez kasowania składników. Osobno ocenić dokładność i przypisanie operatora. Bez automatycznego luzowania tolerancji.

Po teście LAB 0/8, VRAM ponownie 144,14 MiB, brak kolejek KFD i portów produkcji, NPU uśpione, kontrole 42 sum, Stage K, zasilania i dziennika GPU OK. Bez zmian hosta podczas analizy. Lokalne SHA256

- round1-pre.bin i round1-post.bin `b74bc01abcbdc4abd01459b96f28f3c9942c9741e3ff2024017df1d92264d1ee`
- round1-ref.bin `c5af5eeb7db681a7886879cf2655c408eaba28ac43be8d3fa097b6f6a6143da2`
- probe.log `2934ef83078907e60b900c9b741b18b5a7989af755456aa1d06a330b09d9b24c`
- profil ORT `fdffde4e7d200ddbc3f254f867f3327145217745dcc973818c63904ca1fca607`

## V1.31 — P1.7D, wyniki speed

20.12.2026, 14:20–14:21 CET. Operator wybrał B, pomiar bez profilowania. Jednostka `ai-lab-p17d-speed-d8d000be88b35189.service`, HIP EP 0.5.6, Radeon 0000:c6:00.0, model i procedura V1.30. SPEED_REVIEW i P17_OK. PASS dla wykonania i powtarzalności tego pomiaru. Utworzenie modelu 10,527 s, jednostka 50,994 s, od uruchomienia rejestracji do końca kontroli 52,643 s. Każda próba 60 tokenów wejścia i 256 wyjścia. Cztery identyczne poprawne początki sekwencji liczb, zakończenie przez limit. Niezależnie przeliczono 1024 znaczniki czasu.

| Próba | TTFT od Append (s) | Append (tok/s) | Generacja (tok/s) | Żądanie (s) |
|---|---:|---:|---:|---:|
| Pierwsza | 5,073 | 11,83 | 27,50 | 14,368 |
| Rozgrzana 1 | 0,203 | 295,90 | 32,05 | 8,179 |
| Rozgrzana 2 | 0,198 | 303,47 | 31,99 | 8,191 |
| Rozgrzana 3 | 0,199 | 301,26 | 32,01 | 8,187 |
| Mediana rozgrzanych | 0,199 | 301,26 | 32,01 | 8,187 |

67 próbek. Maksimum VRAM 21,094 GiB, przed i po 144,14 MiB. Minimum MemAvailable 26,087 GiB. Szczyt aktywności GPU 99%, edge 57 °C, GTT 31,87 MiB. Bez wzrostu PSI, zapisów swap i OOM. Engram w cache plikowym od 0 do 10,46 MiB po próbie, szczyt obserwowanego RSS mapowania 10,33 MiB. Zgodne z selektywnym dostępem. Przypisanie operatorów UNKNOWN. Produkcja 0/8, 42 sumy zgodne, brak kolejek KFD i portów produkcji, NPU uśpione, Stage K i kontrola błędów GPU OK. Jednostka zwolniona, uprawnienia przywrócone do 0600. Pozostaje LAB.

Historyczne około 16,5 tok/s llama.cpp na innej kwantyzacji i innym zadaniu nie daje kontrolowanego porównania. Również Append dla 60 tokenów nie jest porównywalny z prefill 29K. Profilowanie i diagnostyka FP16 nadal otwarte. Bez decyzji migracyjnej.

Lokalne dowody SHA256

- status.json `3fb1d42301f8b81f4e1d4abb04ac2159368c494dbd6d817502fb71a4865521c0`
- monitor.jsonl `5b0ad01b1a91d423b9dfc0527941e863fb1ec3414bf16296f0cf40423f76f564`
- probe.log `adad9639c732f175181482b859cdcd4b7ebdcc208ed0b3c92efff91f1de9c846`

## V1.30 — P1.7D, profil sesji i osobny pomiar szybkości

**Pamięć.** Cztery pliki danych mają 39,141 GiB. Engram FP8 zajmuje 19,074 GiB. W engram.onnx operacje NGramHashMapping i GatherBlockQuantized, adnotacja cpu_embedding, w konfiguracji cache_capacity 4096. Pomiar mincore przed kolejną weryfikacją SHA wykazał w cache systemu 2 850 816 B pliku Engram, pozostałe trzy pliki w całości. Dekoder 18,284 GiB, embedding 0,947 GiB i vision 0,836 GiB dają 20,067 GiB. Maksymalny przyrost VRAM o 20,953 GiB jest spójny z selektywnym dostępem do Engram i narzutem wykonania. Nie jest to dowód dokładnego położenia tensorów ani wykonania operatora CPU EP. W P1.7 szczyt file cgroup 20,26 GiB nie oznacza drugiej kopii Engram. Monitor P1.7D rejestruje również RSS mapowań wag, GTT i aktywność GPU oraz cache plików przed i po próbie.

**Profil.** W P1.7 opcja generatora na poziomie wywołania nie pozostawiła pliku. Przyczyna wewnątrz backendu UNKNOWN. W [P1.7D](../../tools/amd-inference-v1/p17d) ustawiamy [enable_profiling](https://onnxruntime.ai/docs/genai/reference/config.html) w opcjach czterech sesji przed budową modelu. Oddzielne prefiksy, logi i podsumowanie operatorów per provider. Ta sama kontrola 391. STOP przy braku zdarzeń AMD dekodera. Ręczna ocena kompletności śladu i operacji CPU przed odbiorem. Brak wywołań vision dla tekstu jest dopuszczalny.

**Pomiar.** Oddzielne wywołanie speed bez profilowania, jeden model i cztery świeże generatory, identyczne polecenie wyliczania liczb, maks. 256 tokenów na próbę, limit 2048. Pierwsze wywołanie oddzielnie, trzy kolejne rozgrzane. Czas utworzenia modelu, Append i jego efektywna szybkość, TTFT od początku Append, dekodowanie (N−1)/(tN−t1) bez EOS i pustych kroków, czas od przygotowania sekwencji do dekodowania tekstu. Mediana tylko dla czterech pełnych identycznych odpowiedzi. Wynik nie ocenia jakości ani długiego kontekstu.

**Odbiór przygotowania.** Kompilacja, parser OgaConfigOverlay bez tworzenia modelu, 20/20 symulacji, 1732 pliki środowiska i 16 modelu OK. SHA256 sondy f0ec1486e8f967e2e375d9bce5d18463c71d978aa32199e560f848beb3765e35. LAB 0/8, dziennik kampanii bez zmian. Profil i pomiar rzeczywisty NOT_RUN. Zachowano kontrole P1.7, izolację systemd i STOP. Wycofanie po zwolnieniu jednostki przez odłączenie ~/lab-test-p17d i archiwizację benchmarks/p17d. P1.7 pozostaje dostępne. Bez powrotu do produkcji.

## V1.29 — P1.7, pierwsza odpowiedź Qwen4 na Radeonie

20.12.2026, 14:09:41–14:10:00 CET, jednostka `ai-lab-p17-7cbcdee095e30bee.service`, model i kontrola integralności jak w V1.27. Próba po ponowieniu autoryzacji zakończona poprawnie, P17_OK, GENERATED_REVIEW. Dla 17 × 23 otrzymano dokładnie 391. PASS dotyczy jednej odpowiedzi. Utworzenie modelu 10,566 s, 41 tokenów wejścia, pierwszy token po 5,524 s od rozpoczęcia podania wejścia. Cztery wywołania generacji do 6,878 s, przyrost sekwencji 3 tokeny. Czas jednostki 18,996 s. Limit 2048 nie stanowi testu kontekstu. Brak podstaw do rankingu prędkości.

Radeon 0000:c6:00.0, załadowany HIP EP 0.5.6 i hipBLASLt. Odczyt obciążenia GPU podczas próby 53%. Konfiguracja czterech sesji wymaga AMDGPU hip i wyłącza fallback CPU EP. Pomimo wywołania enable_profiling brak pliku p17profile w LAB. Przypisanie operatorów UNKNOWN. P1.6 FAIL pozostaje otwarte, P1.6D na GPU NOT_RUN. Następny krok to diagnostyka profilowania oraz wyjaśnienie rozbieżności FP16 przed P2.

27 próbek. VRAM przed i po 144,14 MiB, obserwowane maksimum 21,094 GiB z 96 GiB, minimum MemAvailable 25,608 GiB, maksimum edge 45 °C. Szczyt pamięci cgroup 20,634 GiB, w tym znaczący udział pamięci plikowej (maks. 20,26 GiB). Bez wzrostu PSI, pswpout i OOM. Po zakończeniu jednostka zwolniona, uprawnienia sondy i narzędzi 0600, LAB 0/8, brak kolejek KFD i nasłuchów produkcji, NPU uśpione, kontrole 42 sum, reguł, zasilania, Stage K i błędów GPU prawidłowe. Pozostawiono LAB bez automatycznego powrotu do produkcji.

Dowody lokalne SHA256 w katalogu wyników jednostki

- status.json `786228c49579321eea96138bf44d9b5956a720e9d024cd5d8d5a593a7b8dd3bf`
- monitor.jsonl `553fb8d6f5c2708751103b57d615316cf490d2a83577b884af1f4f984178a284`
- probe.log `26579329b61f9c3b9789b45786b0bf33f9ba6da04e69e2d141489ed9d4ab517e`

## V1.28 — kontrola po lokalnej próbie P1.7

O 14:04 CET brak katalogu results/ai-lab-p17-*.service, procesu sondy i wpisu startowego jednostki w bieżącym rozruchu. W dzienniku o 14:00:05 przerwana autoryzacja sudo -v. Jest to polecenie używane po weryfikacji wag, przed utworzeniem katalogu wyników. Brak identyfikatora procesu nadrzędnego łączącego jednoznacznie to zdarzenie z P1.7. Przyczyna dokładna UNKNOWN. Brak danych o odpowiedzi, profilu i wydajności. Nie ponawiano automatycznie.

Tryb LAB 0/8, brak klientów KFD i nasłuchów produkcji, NPU uśpione, 144,14 MiB VRAM zajęte. Kontrole konfiguracji, dostępności sprzętu, UPS, harmonogramu i dziennika kernela prawidłowe. Ostatni monitor Stage K PASS. Ponowienie lokalne z autoryzacją sudo przed weryfikacją plików. Zachować konto operatora dla skryptu.

## V1.27 — P1.7, przygotowanie pierwszej inferencji Qwen4

**Decyzja.** Operator zatwierdził pobranie oficjalnego modelu AMD i przygotowanie próby przed dalszą diagnostyką P1.6. P1.6 pozostaje FAIL, P1.6D GPU NOT_RUN. Wyniku Qwen4 nie wolno traktować jako dowodu poprawności całej ścieżki obliczeń.

**Model PASS dla pobrania i integralności.** [Repozytorium AMD](https://huggingface.co/amd/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32/tree/ddd740721c058a6cb261f39b37251c7f224fc874), rewizja `ddd740721c058a6cb261f39b37251c7f224fc874` potwierdzona przed i po pobraniu. Katalog models/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32/ddd740721c058a6cb261f39b37251c7f224fc874 w LAB. Wszystkie 16 plików, 42 049 039 155 B, w tym 42 027 384 832 B w czterech plikach onnx.data. Transfer zakończony o 13:45:48 CET, niezależny ponowny odczyt o 13:46:15. Dla 9 obiektów LFS zgodne SHA256, dla 7 zwykłych plików zgodne Git blob ID. Lokalne SHA256 dla wszystkich. SHA256 manifests/p17/SHA256SUMS to `b41859ef5506f62cd467972ab5fa798a49ca202b65935defcd04c62ef0770032`. Repozytorium zawiera wyłącznie [kod P1.7](../../tools/amd-inference-v1/p17). Oryginały AMD bez zmian.

**Przygotowanie PASS.** Natywne API C ONNX Runtime GenAI, nagłówek Microsoft v0.20.0, zgodność 28 symboli. Sonda 87bc10ec39508bad8cf59ec068407cc97c88794ccc642455a9ad77f0471fb27d. Testy symulacyjne 16/16, ponowna kontrola 1732 plików runtime. Kontroler w LAB, 0/8 aktywnych, brak zmian dziennika kampanii. Pojedynczy odczyt statusu podczas kontroli sum zastał zajętą blokadę, po zakończeniu ponownie LAB. Podczas pobrania odnotowano 99 stron swapu (396 KiB), bez OOM. Brak przyrostu podczas końcowej kontroli. VRAM zajęta 144,14 MiB, czujnik GPU 37°C. Rzeczywiste wymagania RAM i czas ładowania UNKNOWN.

**Uruchomienie lokalne.** ~/lab-test-p17 w wolnym oknie poza kopiami. Bez dodatkowej frazy. Przed sudo weryfikacja plików. W pamięci procesu ustawiono max_length i chunk_size na 2048, generowanie zachłanne, bez myślenia według szablonu AMD, jedno wejście tekstowe 17 × 23 i maksymalnie 32 nowe tokeny. 2K to limit sekwencji. Brak rozgrzewki, Vision i P2. Wszystkie cztery sekcje modelu wymagają ustawienia blokującego CPU fallback. Prywatna sieć, urządzenia obliczeniowe KFD i renderD128, blokady LAB i Stage K. MemorySwapMax=0, MemoryMax według MemAvailable, próg MemoryHigh pomniejszony o większą z wartości bieżącego użycia systemu i sumy wysokich progów pamięci jądra. Błąd, presja pamięci anonimowej, przyrost pswpout lub OOM zatrzymują próbę. Ograniczenia cgroup nie eliminują ryzyka resetu GPU ani presji na wspólną pamięć.

**Odbiór i wycofanie.** Wymagana odpowiedź 391, zakończony proces, zwolnienie urządzeń, zgodne sumy, brak alarmów i analiza profilu dostawców ORT. GENERATED_REVIEW wymaga niezależnego odbioru. Wyniki lokalne w results/ai-lab-p17-*.service. Przy STOP nie ponawiać automatycznie. Po zamknięciu jednostki można usunąć własne dowiązanie, benchmarks/p17 i katalog konkretnej rewizji, zachowując wyniki i manifesty do decyzji operatora. Bez przełączenia produkcji.

## V1.26 — przegląd zgłoszeń i artefaktów P1.6

Odczyt bez uruchamiania GPU, aktualizacji bibliotek ani zmian usług. Nie znaleziono potwierdzonej reprodukcji 2417 niezgodności dla pojedynczej pary macierzy 256 × 256 FP16 na gfx1150. Zgłoszenia użytkowników w oficjalnych repozytoriach mają różny zakres potwierdzenia.

- [HIP EP #2043](https://github.com/ROCm/hip-ep/issues/2043) dotyczy braku danych Tensile gfx1150 na Ubuntu 26.04, błędu doboru algorytmu i starszego HIP EP. [PR #2058](https://github.com/ROCm/hip-ep/pull/2058) zawiera późniejszy test działających żądań tekstowych i obrazowych na 890M. W LAB obecny TensileLibrary_lazy_gfx1150.dat.zlib, obie nazwy libhipblaslt mają ten sam skrót, a P1.5 potwierdził mapowanie biblioteki LAB. Wykorzystanie konkretnego kernela przez P1.6 UNKNOWN.
- [HIP EP #1967](https://github.com/ROCm/hip-ep/issues/1967) wymaga rozgłaszania lewego argumentu. Brak tego warunku w P1.6. [Wydanie 0.5.6](https://github.com/ROCm/hip-ep/releases/tag/v0.5.6) zawiera poprawkę odczytów hosta po zapisach asynchronicznych. Nie ustalono związku z naszym wynikiem.
- [Zależności HIP EP](https://github.com/ROCm/hip-ep/blob/v0.5.6/cmake/deps.txt) wskazują TheRock Linux 10.1.0, podczas gdy LAB dostarcza zewnętrzne HIP i COMGR z 10.2.0. [ROCm 10.2](https://rocm.docs.amd.com/en/latest/about/release-notes.html) opisuje poprawki hipBLASLt 1.5.0. W 16 plikach TensileLibrary_HH*dat.zlib gfx1150 odczytano 597 unikalnych długich nazw rozwiązań. Żadna nie ma PLR2, wszystkie mają SK0. Nie stanowi to śladu wykonania. [TensileLite #17412](https://github.com/ROCm/rocm-libraries/issues/17412) opisuje kombinację nieobecną według autora w wysyłanych konfiguracjach gfx11.

**Decyzja techniczna.** Zachować zestaw do kontrolowanej próby P1.6D. Oceniać osobno błędy przed synchronizacją, po synchronizacji, pozostawione 999 i profil ORT. Jeżeli błąd się utrzyma, porównać bezpośrednio hipBLASLt na tych samych wejściach. Zmiany wersji dopiero po uzyskaniu punktu porównania. Bez nowej próby GPU w tej wersji.

## V1.25 — P1.6, błąd wyniku w pierwszym mnożeniu

20.12.2026, 12:53:17–12:53:20 CET. Dowody lokalne w results/ai-lab-p16-fc81f56973899b3f.service. SHA256 probe.log `96eecc23e5b216b85967ad76bd505697df9bd945ec7047fce695706a2f80bd56`. ORT przypisał LAB_MM do LAB-HIP, przejście na CPU wyłączone w konfiguracji. Run powrócił bez błędu API. CHECK 1 65536 2417, rozbieżność 3,688% elementów, wielkość odchyleń UNKNOWN. Kryterium poprawności FAIL, próby 2 i 3 NOT_RUN. Wczesne wyjście przed SessionEndProfiling pozostawiło profil 0 B. Faktyczna ścieżka wykonania niepotwierdzona profilem, przyczyna UNKNOWN. Bez przejścia do Qwen4.

**Stan po próbie.** VRAM przed i po 144,14 MiB. Maksimum z pięciu próbek 294,89 MiB oraz 35°C. Brak pozostałego procesu, klientów KFD i nowych alarmów filtra jądra. NPU uśpione, 8/8 usług zatrzymanych, 42/42 sumy zgodne. LAB pozostaje aktywny.

**Przygotowanie diagnostyki.** [diagnostic.py](../../tools/amd-inference-v1/p16/diagnostic.py) generuje osobny benchmarks/p16d. Weryfikacja CPU 3 × 65536 bez błędu, trzy zgodne SHA256 macierzy referencyjnych przy niezależnym obliczeniu NumPy. Wstrzyknięty błąd CPU wykryty w pozycji (0,7) i profil zapisany mimo STOP. Weryfikacja wstępna 1732 plików OK. Po osobnej decyzji ~/lab-test-p16d zachowa wejścia, wzorzec, wynik bezpośrednio po Run i po hipDeviceSynchronize, profil ORT oraz liczbę zmienionych wartości. Rozbieżność nadal kończy próbę. Bez zmiany oryginalnego testu i progów. Wycofanie po zakończeniu jednostki obejmuje własne dowiązanie, pliki diagnostic.py i lab-test-p16d w benchmarks/p16 i katalog benchmarks/p16d. Zachować wyniki.

## V1.24 — przygotowanie P1.6, syntetyczny MatMul FP16

**Cel i wejście.** Po P1.5 OK przygotowano [kod P1.6](../../tools/amd-inference-v1/p16) w benchmarks/p16. Wymagany dotychczasowy LAB po restarcie i niezmieniony łańcuch V1.22. Bez Qwen4, pobierania danych, instalacji zależności i modyfikacji produkcji. build.py generuje graf ONNX w pamięci programu i kompiluje dwa oddzielne warianty, korzystając z pliku benchmarks/p15/p15.c i nagłówków ORT 1.31.0. SHA256 sondy GPU `fae7d7b5c4fa52486d28e11140ad93539486a2eae49457c6254b347c99d4b661`.

**Kontrola.** W wariancie CPU osobno wykonano trzy mnożenia 256 × 256 na dwóch zmiennych wejściach z wartościami −1, 0, 1. Wszystkie 196608 wyników zgodne z referencją całkowitą. Profil CPU zawiera także Cast. Walidator odrzucił taki przebieg jako dowód GPU. Na hoście 11/11 testów walidatora i budowania komendy, 1732 pliki P1.5 zweryfikowane. Wykonanie na GPU NOT_RUN.

**Próba.** Jednorazowe ~/lab-test-p16 w terminalu operatora, bez dodatkowej frazy. Systemowe sudo pozostaje wymagane. Blokady operatora i Stage K, kontrola stanu LAB, temperatur, zasilania, dostępności urządzeń, czasu, procesów, konfiguracji i sum. Jednostka tymczasowa bez sieci, tylko KFD i renderD128 dla GPU. Wyniki w results/ai-lab-p16-*.service, pliki probe.log, monitor.jsonl, profil ORT i status.json. Bez zapisu do pending.json. Nie powtarzać po STOP bez analizy.

**Odbiór.** Wymagane wyłączenie CPU fallback, przypisanie LAB_MM do LAB-HIP, trzy zdarzenia MatMul na LAB-HIP w profilu ORT, zero rozbieżności, P16_OK, zakończenie jednostki, zwolnienie urządzenia i ponowna kontrola LAB. Brak dowodu lub niezgodność oznacza STOP. Profil ORT wskazuje dostawcę operatora, nie mierzy oddzielnych instrukcji GPU. Test nie rozstrzyga wydajności, QMoE, INT4, FP8 ani działania Qwen4.

**Wycofanie.** Po zakończeniu jednostki usunąć wyłącznie dowiązanie ~/lab-test-p16 po sprawdzeniu celu i własny katalog benchmarks/p16. Zachować wyniki diagnostyczne. Nie zmieniać operatora P1.5 ani stanu produkcji.

## V1.23 — inicjalizacja Radeona i rejestracja HIP EP

**PASS w zakresie P1.5.** Po poprawce V1.22 operator uruchomił drugą próbę. O 12:41:10 CET systemd uruchomił jednostkę ai-lab-p15-9c246754f5aee77f.service, o 12:41:11 zakończyła się prawidłowo. P15_OK i zapis kontrolera OK o 12:41:12. Zachowano dowód pierwszego STOP. HIP zgłosił jedno urządzenie AMD Radeon 890M Graphics, PCI 0000:c6:00.0, wolne 95,85 z 96 GiB. Przeszły hipInit, wybór GPU, odczyt pamięci oraz utworzenie i zwolnienie uchwytu hipBLASLt. ONNX Runtime 1.31.0 po rejestracji biblioteki wykrył LAB-HIP typu GPU 1002:150e. Wyrejestrowanie poprawne. Log potwierdza mapowanie bibliotek HIP, HSA i COMGR z core-10.2 oraz HIP EP, ORT i hipBLASLt z hipep-0.5.6 w LAB.

**Pomiary i kontrola.** VRAM przed i po 151138304 B (144,14 MiB). Najwyższy z dwóch odczytów monitora 320,90 MiB. Rzeczywisty szczyt UNKNOWN. Oba odczyty temperatury GPU 33°C. Po teście brak procesu sondy, klientów KFD, nasłuchów produkcji i nowych alarmów filtra jądra. NPU uśpione, tryb LAB, 8/8 usług zatrzymanych, 42/42 sumy zgodne. Prywatne dowody w results/ai-lab-p15-9c246754f5aee77f.service, SHA256 probe.log `364602bfdff5db1985f41dc988ecacd736dbd3585936bd602c7dd79a0f2c9359`, monitor.jsonl `851405521fc4c962e0d2174be4a42e149a46ca6e0d639d7353c6e0b51a0ddbac`.

**Granica wyniku.** Nie wykonano grafu ONNX, mnożenia macierzy ani inferencji Qwen4. Widoczność CPUExecutionProvider nie dowodzi wykonania operacji na CPU. Propozycja przed pobraniem wag to niewielki test obliczeń z kontrolą wyniku i przypisania operatora do GPU. Wymaga decyzji operatora. LAB pozostaje otwarty.

## V1.22 — diagnostyka startu P1.5

O 12:37:17 CET sudo odmówiło uruchomienia systemd-run z powodu wymogu interaktywnego uwierzytelnienia. Brak wpisów jednostki, pusty monitor, brak wysłania sygnału G. Inicjalizacja HIP i HIP EP NOT_RUN. Przed i po zajęte 151138304 B VRAM Radeona, brak nowych alarmów jądra, LAB aktywny.

Wdrożono [fix_p15.py](../../tools/amd-inference-v1/v114/fix_p15.py) w rollback/v114. Najbardziej prawdopodobna przyczyna to utworzenie nowej sesji przy uruchamianiu procesu. Osobna grupa procesów zachowuje sesję terminala. Pozostawiono sudo, izolację i kontrole, usunięto wpisywanie frazy dla P1.5. Tylko jawne wywołanie lab-test-p15 może raz ponowić próbę przy potwierdzonym komunikacie sudo, pustym monitorze i zatrzymanej jednostce. Zachować wcześniejsze wyniki. Bez automatycznego ponowienia.

Testy na kopii 19/19 sondy i 42/42 kontrolera oraz Stage K. Sprawdzono zmianę sesji, warunki ponowienia, odwracalność i zgodność sum. Na hoście zweryfikowano 1732 pliki, kwalifikację zapisu z atrapą wywołania oraz niezmienność pending.json. Rzeczywista poprawność startu wymaga próby lokalnej. Po zamknięciu kampanii, przed ewentualnym wycofaniem V1.18, wykonać fix_p15.py revert w izolowanym interpreterze operatora.

## V1.21 — zakończenie kontroli po restarcie

**PASS.** Po lokalnym lab-review dziennik zapisano o 12:33:56 CET. O 12:34:17 kontroler, znacznik i faza kampanii wskazywały LAB. Nowy identyfikator 8f13ae22… zgodny z bieżącym rozruchem, poprzedni 33b6c7b5… w historii, cold=true. Brak nowego STOP. Wszystkie 8 usług zatrzymanych z zachowanymi ustawieniami autostartu. Zgodne 42/42 sumy oraz reguły. Porty produkcyjne wolne, brak klientów KFD, NPU uśpione. Kontrole UPS, dziennika kernela, procesów i bieżących statusów Stage K bez błędów.

**Dalsze decyzje.** Kampania trwa. Nie uruchomiono P1.5 ani inferencji. Pierwszy monitor Stage K po restarcie planowany około 13:01:50 CET, kopia daily 21.12 o 02:30 CET. Wykonanie kopii offline i powrót do produkcji nadal NOT_RUN. Inicjalizacja Radeona wymaga osobnego zatwierdzenia.

## V1.20 — rzeczywisty restart w LAB

**PASS dla trwałości wyboru.** Operator zatwierdził i wykonał restart bez inferencji. Rozruch 20.12.2026 o 12:31:56 CET, zmiana identyfikatora z 33b6c7b5… na 8f13ae22…. Jedyny znacznik lab. Połączenie z hostem wróciło. Kontroler wykrył LAB_PO_RESTARCIE i zgodnie z projektem zachował poprzedni identyfikator w dzienniku do kontroli operatora.

**Dowody.** W dziennikach obu menedżerów systemd każda z 8 jednostek ma wpis o pominięciu z powodu ConditionPathExists=!/etc/ai-platform/mode/lab. Dla każdej ExecMainStartTimestampMonotonic=0, MainPID=0, NRestarts=0, inactive/dead. Pierwszy odczyt o 12:32:17 trafił na oczekujące zadanie ai-bridge. Po zakończeniu rozruchu kolejka pusta. O 12:32:34 potwierdzono 42/42 sumy, reguły i niezmienione ustawienia autostartu. Porty produkcyjne wolne, KFD bez klientów, NPU suspended, 26,62 GiB dostępnego RAM. UPS, Docker i usługi ochronne aktywne. Brak alarmów filtra jądra. Komunikat TMZ z default ponownie obecny, poprawnie pominięty.

**Granica odbioru.** Pozostaje lokalne lab-review z KONTROLA i sudo w celu sprawdzenia urządzeń oraz zapisania bieżącego rozruchu. Nie ponawiać lab-on. P1.5, wykonanie kopii offline i powrót do produkcji NOT_RUN.

## V1.19 — odbiór wejścia w LAB po korekcie filtra

Operator wykonał lab-review. Dziennik kampanii zapisany o 12:28:38 CET. Kontrola hosta o 12:29:13 CET potwierdziła zgodność fazy LAB, statusu LAB i jedynego znacznika lab. WARM zwolniony. Zatrzymanie potwierdzone dla wszystkich ośmiu usług, bez nasłuchów produkcji, klientów KFD ani aktywnych jednostek ai-lab-*. NPU suspended. Kontrola zasilania, reguł startu, 42 sum konfiguracji, czterech wersji poprawki i dziennika kernela zakończona pomyślnie. Pozostał jeden historyczny STOP z 12:15:18. Brak nowego STOP.

**Zakres PASS.** Wejście w LAB i zamknięcie kontroli w bieżącym rozruchu. Kampania otwarta, produkcja wyłączona. Bez ponawiania lab-on. Próba restartu w LAB, wykonanie kopii offline, powrót do produkcji i inicjalizacja P1.5 pozostają NOT_RUN. Timery Stage K oczekują. Najbliższy monitor przewidziany około 13:00 CET, daily 21.12 o 02:30 CET. Odczyt monitora nie zastępuje testu kopii. Kolejne działania wykonawcze wymagają osobnej decyzji.

## V1.18 — korekta wykrywania błędów AMD

Wdrożono [fix_filter.py](../../tools/amd-inference-v1/v114/fix_filter.py) z rewizji 3ed1b13e4eee5d809d74c776e7c33587ebf7c755 w katalogu rollback/v114. SHA256 skryptu `4e428b68e1e7cc4799c85718753b9332bf09edaf0c6ea6a88ed859cecb6b3fe2`. Filtr wyklucza dopasowanie fault wewnątrz słowa default. Nadal sprawdza cały bieżący rozruch i wykrywa osobny błąd w tej samej linii. Pod blokadą operatora i Stage K zaktualizowano switch.py, p15.py, campaign.py i controller.py. Obie wersje czterech SHA256 znajdują się w PINS poprawki. Dziennik kampanii po aktualizacji identyczny bajtowo. Brak zmian Stage K, systemd i pomocnika root.

**Dowody.** Na kopii 47/47 testów przełącznika i 42/42 kontrolera oraz Stage K. Sprawdzono ponowienie poprawki, wycofanie i cofnięcie po wymuszonej porażce walidacji. Na hoście 20/20 przypadków filtra, w tym 16 alarmów i 4 przypadki bez alarmu. Kontrola rzeczywistego dziennika od startu i od początku kampanii bez trafień. Porównanie pakietu V1.14 z nałożoną poprawką i sześcioma kopiami zgodne. Nadal 8/8 zatrzymanych, brak nasłuchów produkcji, KFD puste i NPU uśpione.

**Wycofanie.** Oryginalny instalator V1.14 pozostaje przypięty do pierwotnych sum. Dopiero po jawnym powrocie do produkcji i zamknięciu dziennika, przed ewentualnym undo V1.14, użyć fix_filter.py revert w izolowanym interpreterze z konta operatora i zweryfikować przywrócenie czterech sum. Nie wykonywać tego w LAB.

**Odbiór.** O 12:20:12 CET stan LAB_KONTROLA. Pozostało lokalne lab-review z potwierdzeniem KONTROLA i sudo do kontroli uchwytów urządzeń, a następnie odczyt stanu LAB. Nie ponawiać lab-on. Brak restartu i obciążenia.

## V1.17 — pierwsze wejście w trwały LAB, STOP w kontroli końcowej

Operator zatwierdził wyłączenie bez restartu i obciążenia. O 12:15:17 CET zapisano próbkę LAB. Potwierdzono wybór lab, zwolnienie WARM i zatrzymanie 8/8 jednostek, w tym przewidziany kod 143 OpenCode zgodny z dowodem zatrzymania. Brak nasłuchów produkcji, klientów KFD i CUDA w próbce, NPU suspended. Dostępny RAM 22,784 → 26,213 GiB, zajęta pamięć Radeon 33,729 → 0,141 GiB, RTX 1150 → 2 MiB. Rozruch i sumy konfiguracji zgodne.

Kontroler pozostał w OPENING, status LAB_KONTROLA. W stop.jsonl zapisano gpu_errors@307, kernel_since=0. Jedyny wpis spełniający wzorzec w bieżącym rozruchu to komunikat TMZ z 19.12 o 18:36:54, gdzie fault jest częścią default. Od początku kampanii brak trafień. Symulacja zmiany wzorca w pamięci dała 0 trafień zamiast 1 i wykryła 14/14 syntetycznych błędów. Bez zmian instalacji lub dziennika. Odbiór LAB wstrzymany. Przygotować zgodną z kontrolą sum korektę i ponowną kontrolę przez lab-review bez powtarzania lab-on, uruchomienia produkcji lub obciążenia. Brak zgody na restart i P1.5.

## V1.16 — odbiór instalacji w PRODUKCJI

Operator zatwierdził i wykonał lokalnie instalację V1.14. Kontrola odczytowa 20.12.2026, 12:07:53–12:08:16 CET. Ustalenia poniżej zastępują stan sprzed instalacji w V1.15.

- **Instalacja PASS.** APPLIED, wyłącznie pusty znacznik production (root 0644 w katalogu root 0755), brak pending.json i aktywnych jednostek LAB. SHA256 pakietu zgodne z V1.15. Sprawdzono 18 plików operatora i 7 administratora, w tym 5 modułów Stage K. Sześć kopii rollbacku zgodnych z pierwotnymi sumami i prawami kopii 0600. Rzeczywiste cofnięcie NOT_RUN.
- **Reguły PASS.** Odczyt Conditions przez D-Bus obu menedżerów systemd potwierdził w każdej z 8 jednostek obowiązkową obecność production oraz obowiązkowy brak lab. NeedDaemonReload=no. Zgodne 34 wcześniejsze sumy konfiguracji oraz 8 nowych reguł. Cztery zmodyfikowane źródła Stage K sprawdzono oddzielnie względem pakietu.
- **Produkcja PASS w zakresie kontroli.** 8/8 running z tymi samymi PID co o 12:04:48 i NRestarts=0. Pięć usług pomocniczych aktywnych. Zgodne porty, gniazdo RADIO, API wersji WebUI 0.13.5, health routerów i Gateway. RM IDLE, brak aktywnych zadań, kolejki i rezerwacji. WARM DIRECT-QWEN4 oraz DIRECT-BGE bez inferencji.
- **Ograniczenia.** Timery Stage K oczekują. Ostatnie PASS daily, weekly i monitor pochodzą sprzed instalacji. Wykonanie nowego kodu w cyklu kopii, próba trwałego LAB, rozruch w LAB, powrót i P1.5 pozostają NOT_RUN. Nie potwierdzono zachowania po restarcie na podstawie samych warunków.
- **Dalej.** Osobna decyzja o pierwszym kontrolowanym wejściu w LAB bez obciążenia i bez restartu. Wymagane wolne okno, ponowna kontrola WARM, Stage K i dostępu do konsoli. Powrót wyłącznie na jawne polecenie operatora.

## V1.15 — pakiet V1.14 i audyt przed instalacją

**Decyzja operatora.** Wyłącznie przygotowanie, symulacje i audyt. Bez wdrożenia, przełączenia, restartu, uruchomienia P1.5 lub modelu. Następna decyzja dotyczy wyłącznie instalacji w trybie PRODUKCJA. Wejście w LAB wymaga osobnego polecenia.

**Artefakt.** Źródła [v114](../../tools/amd-inference-v1/v114) do 8c54a6bbfb38b7e370e278f5e9b3e118bee32f4f. Po prepare.py na rzeczywistych wejściach hosta generator package.py przyjmuje katalog planu i nową nazwę pliku. Odłączony pakiet pozostaje na hoście w /srv/ai-data/lab/amd-inference-v1/rollback/v114/v114.py, 83 459 B, tryb 0400. SHA256 `017969e61a6237780e0defa33cd2385a5efb09bb2490153fb0349e3e73b8975e`. Sprawdzić niezależnie względem tej wartości przed użyciem. Lokalny SHA256SUMS służy wyłącznie do wykrywania błędów. Bez dystrybucji wygenerowanych kopii Stage K. Domyślna operacja check wyłącznie odczytowa. apply i undo wymagają terminala, jawnego potwierdzenia i sudo. Nie wykonywać całego pliku jako root.

**Kontrakt instalacji.** Stan początkowy potwierdza historyczny manifest 34 plików w tym samym rozruchu. Po restarcie wymagana ponowna kwalifikacja podstawy. Katalog operatora blokowany wyłącznie, run.lock współdzielony. Okno poza kopiami i monitorem, UPS, 8 aktywnych jednostek, RM IDLE i potwierdzony WARM. Kontrola przed i po nie gwarantuje wyłączności wobec zewnętrznych klientów. Wymagane uzgodnione okno. Administrator dodaje wyłącznie 7 plików obejmujących znacznik production, pomocnika i 5 reguł. Operator obsługuje 18 ścieżek obejmujących 3 reguły, 5 modułów Stage K, 4 pliki sterowania i 6 poleceń. Dawne lab-p15 zwraca STOP. Planowane dwa daemon-reload, bez restartu usług. Wymagane potwierdzenie skutecznych reguł, 42 sum konfiguracji, stanu usług, PID, liczników restartów i WARM. lab-on wymaga stanu APPLIED.

**Wycofanie instalacji.** Prywatny rollback-114 w katalogu operatora zawiera stan i sześć kopii. Pięć dowiązań przywracanych według znanego celu. Przy obsłużonym błędzie po READY automatyczna próba cofnięcia w odwrotnej kolejności z kontrolą treści i praw. Usunięcie znacznika po wycofaniu reguł. Konflikt, obca zmiana, LAB lub dziennik kampanii blokują wycofanie. Wymagane zachowanie dostępu sudo. Utrata zasilania, SIGKILL lub błąd samego cofania wymagają odczytu stanu i nadzorowanego undo po sprawdzeniu warunków. Nie kasować dziennika. Przy przerwaniu przed READY sprawdzić niepełne kopie. RESTORED zachowuje dowody i blokuje kolejną instalację do przeglądu. Wycofanie pakietu nie zastępuje lab-off. Brak automatycznej zmiany decyzji operatora po restarcie.

**Dowody z 20.12.2026.** Dwa zgodne zbudowania na hoście, SHA256 i check zapisanego pakietu PASS. test_mode.py 42/42, test_transaction.py 39/39, w tym 31 przerwań, pełny cykl, wznowienie niepełnego wycofania i odmowy. System plików testowy, symulowany właściciel administracyjny, atrapy wywołań systemowych i kontroli usług. O 12:04:48 CET produkcja bez zmiany PID, 8/8 aktywnych, brak restartów, 34/34 sum zgodnych, 4 źródła Stage K bez zmian, UPS i statusy Stage K prawidłowe, RM IDLE 0/0/0, WARM Qwen4 i BGE. Brak znacznika, pomocnika i dziennika instalacji. Wdrożenie, realny rollback, nowy rozruch, rzeczywiste kopie offline i P1.5 NOT_RUN. Odbiór po instalacji wymaga kontroli obu menedżerów systemd i ponownej weryfikacji produkcji. Nie restartować w ramach odbioru instalacji.

## V1.14 — trwały tryb i kopie bez usług AI

**Decyzja.** Przygotowanie i symulacje zatwierdzone. Nie zatwierdzono wdrożenia, wyłączania usług ani restartu. Nowsze reguły mają pierwszeństwo przed opisami historycznymi. Wariant nie zawiera timera uruchamiającego backend, nie symuluje odpowiedzi RM i nie wywołuje automatycznego powrotu do produkcji.

**Przygotowanie.** Kod w [v114](../../tools/amd-inference-v1/v114). Generator prepare.py przyjmuje katalog rzeczywistych źródeł deploy/stage-k, katalog narzędzi P0.1/P1.5 z kampanią V1.12 oraz nowy, nieistniejący katalog wyniku. Nie podawać aktywnego katalogu jako wyniku. Wymaga zgodnych SHA256. Dopuszczono dwie sprawdzone wersje k3_openwebui.py, bo host i gałąź różnią się. Generator tworzy 24 pliki i SHA256SUMS. Testy test_mode.py przyjmują katalog wyniku i katalog narzędzi z test_switch.py. Nie zastępować źródeł hosta inną gałęzią. W repozytorium pozostają niewdrożone źródła generatora, kontrolera i symulacji.

**Wybór.** Warunki startu dotyczą pięciu usług systemowych oraz trzech usług operatora. Wymagają obecności /etc/ai-platform/mode/production i braku /etc/ai-platform/mode/lab. Początkowa instalacja wymaga potwierdzenia stanu PRODUKCJA i jawnej inicjalizacji jednego pustego pliku production przez administratora. Katalog root 0755, znacznik root 0644. Pomocnik ai_mode.py uruchamiany przez sudo z zaufanej lokalizacji /usr/local/lib/ai-lab/ potwierdza stary stan i atomowo zmienia nazwę znacznika z synchronizacją katalogu. Brak lub konflikt blokuje przełączenie i rozruch objętych usług. Kontroler wyklucza symlinki, zapis grupowy i nieprawidłowego właściciela. Same warunki systemd sprawdzają obecność ścieżek. Wymagana ochrona katalogu przez root.

**Wejście i powrót.** lab-on sprawdza skuteczne reguły, stan RM, WARM, procesy, kopie i urządzenia. Dziennik i trwały LAB poprzedzają pierwsze wyłączenie. Gateway zwalnia modele zgodnie z mechanizmem WARM. Po błędzie pozostawić zapis i sprawdzić usługi. Bez automatycznego powrotu. lab-status pokazuje stan i liczbę aktywnych jednostek. lab-test-p15 pozostaje osobną decyzją. lab-off przywraca produkcję tylko na jawne polecenie po kontroli bezpieczeństwa. Odpowiednie usługi mogą wystartować dopiero po trwałym wyborze production. Jeżeli po restarcie wybrany jest LAB, zachować pauzę LAB_PO_RESTARCIE do ręcznego lab-review. Kontrola odświeża identyfikator rozruchu po potwierdzeniu bezczynności, zachowuje historię i nie uruchamia modelu. Po restarcie przy wybranej PRODUKCJI i pozostawionym dzienniku lab-review wymaga rzeczywistej gotowości całego stosu. Przy braku dziennika w LAB nie odtwarzać stanu na podstawie domysłów. Zakaz używania dawnych jednorazowych poleceń poza kontrolerem.

**Stage K.** Niezmienione harmonogramy i wspólna blokada run.lock. Kontroler uzyskuje blokadę współdzieloną na czas operacji, K5 wyłączną na cały cykl. Pomiędzy próbami LAB nie trzyma blokady. Budżet P1.5 jest ponownie obliczany przed każdą próbą. Gdy nastąpi kolizja, odmowa z dowodem, bez wymuszania zwalniania blokady. Kolejne obciążenia P2–P8 muszą przed uruchomieniem użyć tej samej koordynacji. Niezależne procesy wymagają odrębnej kontroli. Wyłączenie produkcji oznacza osiem wskazanych usług AI. Nadal potrzebne są magazyny źródłowe, PostgreSQL, dostęp do NAS, Docker, obsługa UPS i istniejące narzędzia kopii.

- W PRODUKCJI zachować rzeczywistą kontrolę Gateway. Błąd HTTP nie przełącza na ścieżkę offline.
- W LAB wymagane są reguły startu, nieaktywne jednostki bez zadań i procesów, brak nasłuchów, aktywnych jednostek testowych, klientów KFD i obliczeń CUDA, uśpione NPU. K3 zachowuje niezależne kontrole UPS i sesji terminali, szyfrowanie i oryginalną procedurę wyciszenia kontenerów.
- K5 daily wykonuje normalną kopię, weryfikację i retencję. K5 weekly zachowuje weryfikację kopii, odtwarzanie PostgreSQL, danych kanonicznych, ERS, domen i adapterów. Dla Knowledge tworzy odrębny dowód OFFLINE_VERIFIED bez znacznika pełnego PASS. Oryginalny test odczytu akceptacji BGE z żywego Gateway, odbudowy indeksu Qdrant oraz RAG wymaga produkcji i pozostaje NOT_RUN. Nie korzystać z atrap w rzeczywistej kopii.
- Wynik weekly i monitora przy udanym wariancie offline to DEFERRED_AI. Nie nadpisywać weekly-restore.json ani nie zerować wieku pełnego testu. Zachować ostrzeżenie o przekroczeniu 8 dni i alarmy NAS. Niezależny błąd ma pierwszeństwo. Tygodniowa retencja odroczona do pełnego odtworzenia, co zwiększa potrzebne miejsce. Po świadomym powrocie do produkcji wymagać pełnego cyklu tygodniowego oraz weryfikacji retencji i daty ostatniego PASS. Nie deklarować pełnego DR przed tym odbiorem.

**Dowody.** Na 20.12 wygenerowano odrębne zestawy ze źródeł gałęzi i hosta. Na obu 42/42 symulacje tego samego zestawu. Na hoście 32/32 oceny systemd-analyze condition dla 8 jednostek i 4 układów znaczników, z użyciem ścieżek tymczasowych. Lokalnie 99/99 wcześniejszych testów regresji na poprzednich modułach. Zweryfikowano manifest, usunięto katalog tymczasowy na hoście. Potwierdzono niezmienione PID ośmiu usług, 0 restartów, 34 skróty i 4 skróty źródeł Stage K, RM IDLE, UPS i dotychczasowe statusy kopii. Nie uruchomiono prawdziwego backupu, retencji, odtwarzania, przełączenia, restartu ani GPU. Zastosowanie warunków w prawdziwych menedżerach systemd, w tym zależności po rozruchu, pozostaje UNKNOWN.

**Przyszłe wdrożenie i rollback wymagają osobnej decyzji.** Zabezpieczyć oryginały, metadane, sumy i dotychczasowe skróty operatora. W bezczynnym oknie i pod blokadą przygotować chroniony znacznik production, pomocnik root, reguły, wariant Stage K i narzędzia operatora. Zweryfikować nową bazę skrótów, uprawnienia, skuteczność obu menedżerów po przeładowaniu, brak restartów i zgodność wersji monitoringu. Najpierw test w PRODUKCJI, następnie autoryzowany LAB bez GPU, próba restartu i odbiór kopii. Wycofywać tylko po jawnym powrocie do produkcji. Przywrócić dokładne wersje Stage K i narzędzi, usunąć tylko własne reguły, potwierdzić autostart, na końcu usunąć pomocnik i znaczniki. Nie usuwać ochrony przy aktywnym LAB.

## V1.13 — trwały wybór operatora (historia)

Tylko jawna decyzja operatora zmienia tryb. Po restarcie i po powrocie zasilania PRODUKCJA pozostaje w PRODUKCJI, LAB pozostaje w LAB. Dla LAB obowiązuje pauza do kontroli urządzeń i ręcznego wznowienia. Nie wznawiać automatycznie obciążenia. Brak lub konflikt znaczników blokuje obie ścieżki do wyjaśnienia. Kontrola po restarcie nie może zamykać kampanii ani przełączać do produkcji.

**Przygotowanie.** Wszystkie osiem jednostek jest enabled, działa też linger użytkownika. Sam pending.json nie chroni startu. Przygotowano [warunki systemd](../../tools/amd-inference-v1/mode-v113/production.conf) dla pięciu jednostek systemowych i trzech użytkownika. [Symulacja](../../tools/amd-inference-v1/mode-v113/test_mode.py) z systemd-analyze condition na plikach tymczasowych potwierdziła 8/8 przypadków. Bez instalacji, restartów, zmian autostartu i timerów. Zabezpieczono wyłącznie skrót lab-on przed uruchomieniem starego wariantu. Nie uruchamiać campaign.py bezpośrednio.

**Do uzgodnienia i wdrożenia.** Wymagana osobna zgoda na dodanie warunków do jednostek produkcyjnych. Przed aktywacją przygotować atomową zmianę znacznika na trwałym systemie plików przez administratora, kontrolę zgodności trybu i dziennika przy każdym uruchomieniu, odtworzenie po przerwanym przejściu, bezpieczną obsługę lab-off oraz nową bazę skrótów. Po instalacji sprawdzić obie warstwy systemd. Wycofanie wyłącznie po świadomym powrocie do produkcji, z kontrolą skutecznej konfiguracji. Nie usunąć blokady w aktywnym LAB.

**Stage K.** Nocny start backendu z V1.12 nie jest dopuszczony w obecnym wariancie. Przy wyłączonym Gateway istniejąca kopia domen wymaga rozwiązania zależności od RM. Bez oddzielnej decyzji nie uruchamiać backendu, nie zmieniać polityki kopii i nie symulować odpowiedzi RM. Przed wielodniowym LAB wymagane uzgodnienie obsługi kopii.

## V1.12 — historia projektu kampanii, zasady rozruchu i timera zastąpione przez V1.13

Decyzja operatora z 20.12.2026 obejmuje wyłącznie przygotowanie, audyt odczytowy i symulacje. Zastępuje plan powrotu do produkcji po każdym teście. Dawne instrukcje trial i jednorazowe lab-p15 pozostają opisem wcześniejszych prób. Podczas kampanii obowiązuje ten rozdział. Bez zmiany autostartu, konfiguracji produkcji, UPS i Stage K. Cała kampania nie ma limitu czasu. Poszczególne próby wymagają nadzoru i muszą zwolnić urządzenia przed kopią.

**Obsługa.** [Sterowanie](../../tools/amd-inference-v1/campaign.py), [skróty](../../tools/amd-inference-v1/lab-command), [symulacje](../../tools/amd-inference-v1/test_campaign.py). Skróty operatora działają z katalogu ai-lab-p01, współdzielą blokadę P0.1 i pending.json. Status jest odczytowy. Pozostałe polecenia wymagają lokalnego potwierdzenia i sudo. Nie uruchamiać ich w ramach przygotowań.

| Polecenie | Znaczenie |
|---|---|
| `~/lab-status` | Odczyt stanu bez rezerwacji i bez gwarancji wyłączności |
| `~/lab-on` | Po zgodzie otworzyć LAB lub wznowić po udanej kopii |
| `~/lab-test-p15` | Osobno zatwierdzona sonda jednorazowa. Po zakończeniu pozostać w LAB |
| `~/lab-off` | Po kontroli zwolnienia zasobów przywrócić produkcję i zapisać receipt |
| `~/lab-review` | Po restarcie sprawdzić nowy start produkcji i zamknąć stary zapis wyłącznie po pełnej weryfikacji |

**WARM.** Warunkiem wejścia jest komplet ośmiu usług, RM IDLE, brak zadań, blokad i rezerwacji. Dopuszczone są wyładowane modele albo potwierdzone bezczynne DIRECT-QWEN4 na Radeonie i DIRECT-BGE na RTX. Sprawdzić dowód wolnego slotu RM, grupy kontrolne, PID, generacje dzieci i urządzenia. Nowa praca lub zmiana rezydentności zatrzymuje przejście. Przy WARM po wyciszeniu klientów kontroler planuje pojedynczy SIGTERM do procesu głównego Gateway przez systemd. Weryfikuje semantykę Restart=on-failure i brak dodatkowych poleceń zatrzymania. Gateway sam zwalnia modele po kolei przy działających routerach. Unikamy 40-sekundowej eskalacji joba stop wobec możliwych dwóch operacji po 30 s. Nie zmieniamy timeoutu produkcji. Przy braku potwierdzenia zamknięcia w dzienniku, restarcie lub pozostałych dzieciach obowiązuje STOP i kontrola ręczna. Bez wymuszania SIGKILL i bez bezpośredniego unload poza RM. Powrót przywraca usługi. Nie wymusza ponownego rozgrzania modeli.

**Kopia.** k3_openwebui.ot_idle_gate sprawdza rzeczywisty Gateway, RM, UPS i bezczynność terminali. Stage K wymaga przerwy w testach. Podczas otwierania LAB planowany jest pojedynczy przejściowy timer systemowy przed najbliższą kopią daily lub weekly. Zapas wynosi większą z wartości 30 min i dwukrotnej sumy czasów startu backendu. Na hoście wypada 02:00 CET przed kopią 02:30 CET. Timer po kontroli zasilania, błędów, zwolnienia urządzeń i braku sondy może uruchomić Gateway z wymaganymi RADIO i oboma routerami. Przez ten czas lokalny Gateway może przyjmować żądania. Open WebUI, Hermes, OpenCode i Bridge pozostają zatrzymane. Jeśli kontrola odmówi startu, kopia może się nie udać. Wymaga to interwencji operatora. Bez symulowania odpowiedzi RM ani przesuwania kopii. Po kopii pozostaje K_PAUSE. Wznowienie przez lab-on wymaga świeżego PASS, wolnego RM i ponownej kontroli. Wyłącza tylko backend i planuje następną pauzę. Gdy nie wznawiamy testów, backend pozostaje dostępny dla następnych kopii. Przed kolejnymi etapami objąć ich procesy kontrolą czasu i wyłączności. Aktualnie podłączono wyłącznie P1.5.

**Nieaktualne założenie V1.12.** Timer i test nie mają autostartu. Po zmianie boot_id oczekiwany jest zwykły autostart produkcji. REBOOT_REVIEW blokuje odtworzenie starego stanu i próby LAB. Operacja review nie startuje usług. Niepełny powrót wymaga kontroli lokalnej. Po błędzie testu zwolnić jego zasoby, zachować logi i pozostać w LAB. Gdy nie ma dowodu zakończenia, nie uruchamiać produkcji. Po błędzie wejścia przed zwolnieniem WARM sprawdzić pending i STOP. Poziomy powrotu obejmują kontrolowany rollback wejścia, jawne lab-off i ręczne odtwarzanie według P0.1 po potwierdzeniu braku sondy i timera. Nie używać zwykłego restore do ominięcia stanu kampanii. Wycofanie zmian LAB po odbiorze wymaga potwierdzenia braku aktywnych jednostek LAB, usunięcia wyłącznie własnych pięciu dowiązań oraz plików campaign.py, test_campaign.py i lab-command. Zachować dowody.

**Dowody i granice.** Na hoście 33/33 testy kampanii, 47/47 P0.1 i 19/19 sterowania P1.5. Odczyt poprawnie rozpoznał oba WARM i procesy potomne. Potwierdzono 34 skróty, niezmienione PID, brak restartów, RM IDLE, UPS i Stage K. Nie uruchamiano timerów LAB, sondy ani przełączenia. Symulacje nie dowodzą rzeczywistej obsługi SIGTERM, działania timerów, wykonania kopii ani autostartu po awarii. Pierwsze otwarcie i pierwsza pauza wymagają nadzoru. Nie zatwierdzono startu kampanii.

## P0 — audyt i izolacja

**Wejście i zakres.** Zgoda wyłącznie na odczyt hosta, metadanych i dokumentację. Bez testów, instalacji, tworzenia LAB na hoście, pobierania wag i rezerwacji RM. Odbiór wymaga zgodności inwentarza, ustalonej bazy kontrolnej i wykazania warunków bezpiecznego wykonania. Niewyjaśniona kolizja blokuje start. Brak dowodu oznacza UNKNOWN. Nie przyznano pełnego PASS.

**Dowody z 19.12.2026.** Odczyty systemowe, PCI, KFD, DRM, accel, NVML, procesy systemd, kontenery, status Gateway, aktywne presety, odpowiedź WebUI i znaczniki Stage K. Szczegóły konfiguracji, skróty produkcyjne i surowe logi pozostają poza publicznym Git.

- Ryzen AI 9 HX 470, 24 wątki, Radeon 890M gfx1150, UMA 96 GiB, system 31 216 MiB, dostępne około 24,2 GiB w próbce. RTX 5060 Ti 16 GB. Dwa NVMe po 4,096 TB, na danych około 3,05 TB wolne. Nie planować z założeniem dysku 1 TB. Odczyt połączenia zewnętrznego wskazuje generację 4, po dwie linie 20 Gb/s w każdym kierunku. Nie zakładamy przepustowości TB5.
- Ubuntu 26.04.1, kernel 7.0.0-48, amdgpu 3.64.0, amdxdna 0.7.0, RyzenAI-npu4 FW 1.1.2.64, dostęp R/W użytkownika render. XRT niewidoczny w dpkg, inferencja NPU NOT_RUN. glibc 2.43, libstdc++ 16, Docker 29.1.3.
- llama.cpp b13171 z TheRock 7.14.1 i osobny wariant CUDA 12.8 według katalogu pakietu. Radeon Q4_K_M 524288, F16/F16, 512/256, 8 checkpointów od kroku 8192, cache prompt, FA auto. RTX UD-IQ2_XS 98304 mimo dawnego sufiksu 32K. Historyczne ograniczenie K/V rows i depthwise conv nie dowodzi wyłączenia całego FA. Historyczne 347 tok/s prefill i 13–16,5 / 83 tok/s decode nie są kontrolą A/B.
- Gateway i Bridge 0.4.0, RM IDLE w próbkach, po jednym miejscu na GPU. RADIO, obserwator Vision i ochrona UPS aktywne. Open WebUI 0.13.5, pakiet V15 z Work Status, subagenci wyłączeni. Profile podstawowe mają grupowy odczyt Warsztatu, kopia OpenCode TEST bez takiego grantu, znacznik V4.1. OpenCode 2.6.3, Open Terminal 0.19.0, Ghidra 12.1.4 i obraz ReVa 7.3.2, QEMU TriCore 10.0.13 w terminalu administratora, GDB 17.1 na hoście. Pary docelowego debuggera i emulatora dla P8 wymagają osobnego dowodu.
- Stage K raportuje PASS dla daily, weekly, weekly-restore i monitor. Sprawdzone źródła kopii domen i adapterów nie wskazują katalogu LAB. Pełna prywatna polityka UNKNOWN. Nie zmieniamy Stage K. Przed pierwszym zapisem potwierdzić zakres aktualnych kopii i brak powiązań przez montowania. Nie nakładać testów na backup, walidację, retencję ani zadania UPS.
- Ograniczenia P0 obejmują brak wykonawczego dowodu wyłączności, szczytów pamięci, testów funkcjonalnych i uprawnień efektywnych kont. Bez zmian do wycofania na hoście. P0 zamykamy po przeglądzie ograniczeń. Zgoda na P1 nie znosi warunków startu GPU.

## Źródła i zgodność

1. [AMD ROCm 10.2.0](https://rocm.docs.amd.com/en/docs-10.2.0/compatibility/compatibility-matrix.html) wymienia rodzinę Ryzen AI 400 i gfx1150. [Instalacja AMD](https://rocm.docs.amd.com/en/docs-10.2.0/install/rocm.html) dla Ryzen korzysta z wbudowanego sterownika. Rozważyć wydzielony userspace. Najpierw porównać wymagane SONAME i wersje symboli z paczką EP. Wykluczyć instalator hosta i biblioteki produkcji.
2. [HIP EP 0.5.6](https://github.com/ROCm/hip-ep/releases/tag/v0.5.6), [Linux](https://github.com/ROCm/hip-ep/blob/v0.5.6/docs/quick_start_linux.md). Instrukcja wymienia gfx1151. Dla gfx1150 zgodność UNKNOWN. ZIP 1 020 572 745 B, SHA256 z API wydania aa9748ad633bfb852b3299bfbeac252b496030fcb3f7c2bbe1b4c3e95d429044. Zawartość i skrót pobranego ZIP potwierdzono w P1.
3. [AMD Qwen4 INT4](https://huggingface.co/amd/Qwen4-35B-A3B-fp16-ve-fp16-int4-rtn-gs32/tree/ddd740721c058a6cb261f39b37251c7f224fc874) — RTN GS32, QMoE, aktywacje i vision FP16, Engram FP8. runtime_compatibility wymaga HIP EP ≥0.5.4. genai_config deklaruje 1 048 576 oraz wyłączenie CPU EP fallback dla czterech sesji. To deklaracje modelu.
4. [FastFlowLM 1.0.16](https://github.com/ROCm/FastFlowLM/releases/tag/v1.0.16), [CMake](https://github.com/ROCm/FastFlowLM/blob/v1.0.16/src/CMakeLists.txt), [instalator Linux](https://github.com/ROCm/FastFlowLM/blob/v1.0.16/src/common/oga/oga_runtime_install_linux.cpp). OGA wymaga XRT, FLM_ENABLE_OGA_HIPEP=ON i FLM_USE_HRX=OFF. W źródle instalatora 0.5.5, możliwe zachowanie wcześniejszej wersji. Nie uznawać numeru dokumentacji za wydanie. [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) b13525 w badanej liście to prerelease. Opcjonalne HIP/Vulkan dopiero przy uzasadnieniu i osobnym przypięciu rewizji.

## Budżet i granice izolacji

Katalog utworzony /srv/ai-data/lab/amd-inference-v1/ z prawami 0700 i umask 077. Podkatalogi models, runtimes, config, benchmarks, logs, results, manifests, rollback. Dokumentacja w Git. Własne HOME, cache, tmp, katalog roboczy i ścieżki ładowania. Żadnych symlinków do produkcji, współdzielonych zapisywalnych cache, kluczy, tokenów ani baz. Manifest zapisuje ścieżki względne, źródła, licencje, rewizje, skróty i właściciela zasobów. Bez autostartu. Procesy testowe w przejściowej grupie systemd użytkownika. Sam osobny katalog nie ogranicza dostępu użytkownika do plików poza nim.

P1 preferuje kontener jednorazowy bez sieci po etapie pobrania, UID użytkownika, bez dodatkowych capabilities, bez privileged, host PID, gniazda Docker i montowań spoza LAB. Tylko kfd i zweryfikowany render Radeona. Dla NPU tylko właściwy accel, dla RTX selektywnie wskazana karta. Przy konflikcie runtime z kontenerem ocenić izolowany proces użytkownika z ograniczeniami systemd i dostępem wyłącznie do wymaganych ścieżek. Wspólne jądro, DDR5, moc, chłodzenie i możliwość resetu pozostają. Bez zmiany UMA, BIOS, sterowników, konfiguracji usług i projektów. Jedyny planowany wyjątek operacyjny to czasowe zatrzymanie uzgodnionych procesów po osobnej zgodzie.

- Repozytorium modelu 42 049 039 155 B, w tym Engram 20 480 524 288 B i tekst 19 632 291 840 B. Razem z ZIP 43 069 611 900 B. Druga pełna kopia modelu podnosi sumę do 85 118 651 055 B. Używać jednej kopii. Doliczyć wypakowanie, obraz, HIP, COMGR, pliki tymczasowe i trace według manifestów przed transferem. Sprawdzić również filesystem Docker. W P5 dodatkowo około 38,4 GB LowMem lub 45 GB standard według wydawcy.
- 39,16 GiB plików nie określa RSS ani VRAM. Pełna kopia w zwykłym RAM przekracza pojemność. Ustalić mapowanie Engram, przypięcia, bufory inicjalizacji, cache, alokacje urządzenia i udział CPU. NPU standard deklaruje 22,2 GB przypięte, LowMem 4 GB oraz ekspertów CPU z cache plikowym. Nie dodawać GTT do UMA jako niezależnej pamięci. Nie ekstrapolować KV na wszystkie 40 warstw modelu hybrydowego. Na każdym kroku porównać szczyty z rzeczywistym zapasem systemu i wymaganiami usług. Gdy nie da się ograniczyć ryzyka OOM, zatrzymać etap przed ładowaniem.

## Wspólny kontrakt wykonania P1–P9

Przed i po każdym etapie porównać SHA256 presetów, rejestru modeli, jednostek i drop-inów, kodu RM, wersji i aktywności usług, restartów, urządzeń, stanu RM, rezydentności oraz Stage K. Nie haszować sekretów. Różnice wyjaśnić przed kontynuacją. Dowody lokalne według etapu i identyfikatora próby zawierają czas, rewizje, parametry, stan przed/po i przyczynę STOP. Publicznie tylko zanonimizowane podsumowanie. Nie publikować logów, firmware, modeli ani danych dostępowych.

## P0.1 — zależności i tryby pracy

**Wynik audytu z 19.12.2026.** Sprawdzono efektywne właściwości systemd systemu i użytkownika, timery, gniazda aktywacji, dostępne wpisy cron, kontenery, kod DIRECT-V2, ochronę zasilania i ścieżkę Stage K. Odczyty Gateway wykazały poprawny stan, brak zadań, kolejki i rezerwacji. Przy RM IDLE serwer Radeona pozostawał klientem KFD. Nie odnotowano procesu obliczeniowego w NVML, a NPU raportowało stan uśpienia. Nie jest to dowód pełnej wyłączności. Pełny spis uchwytów innych użytkowników i działania automatyzacji zewnętrznych pozostaje UNKNOWN. Nie wykonano stop/start.

### Zależności i zakres planowanej przerwy

| Składnik | Ustalenie i decyzja |
|---|---|
| Open WebUI, OpenCode, Hermes | Jednostki użytkownika. W oknie zatrzymać po zakończeniu sesji i zadań automatycznych. Hermes ma Restart=always i KillMode=mixed. Sprawdzić także procesy potomne i zaplanowane zadania po wznowieniu. |
| AI Bridge | Nie ma twardego Requires na Gateway. Obsługuje m.in. kontrolę zakończenia B3. Zachować do zakończenia B3. Proponowana pauza dopiero po potwierdzeniu, że klienci spoza AI dopuszczają przerwę. W przeciwnym razie uzgodnić tryb bez wywołań AI lub odłożyć okno. |
| Gateway z RM | Requires i After dla obu llama.cpp, RADIO i zabezpieczenia eGPU. Wants i After dla koordynatora UPS. Przy zamykaniu zwalnia rezydentne modele przez dostępne routery. TimeoutStopSec wynosi 40 s, kod może czekać do 30 s na każdy zasób kolejno. W pierwszej próbie wymagać obu modeli już zwolnionych. Nie skracać timeoutów ani nie wymuszać ubicia. |
| Oba routery llama.cpp i RADIO | Zatrzymać dopiero po czystym zamknięciu Gateway. Restart=no. Sprawdzić brak dziecka modelu, przejściowego workera Vision i aktywnej sesji RADIO. Nie przerywać cudzych zadań. |
| Obserwator Vision i zabezpieczenie eGPU | RADIO wymaga obserwatora. Obserwator odczytuje klientów, nie obejmuje pełnej kontroli NPU. Zachować oba mechanizmy, bez ponawiania inicjalizacji eGPU. |
| UPS | Obie usługi działają niezależnie od Gateway. Pozostają aktywne. Ochrona hosta zachowuje decyzję o wyłączeniu. Koordynator zgłasza blokadę przy pracy na baterii lub utracie wiarygodnego stanu. |
| Stage K | Timery daily, weekly i monitor pozostają aktywne. Daily i weekly wywołują kopię domen, która dla zainstalowanego WebUI przygotowuje Open Terminal i ReVa. Kontrola ot_idle_gate wymaga wiarygodnego UPS, działającego Gateway, RM IDLE, pustej kolejki i wolnych terminali. Monitor jest odrębnym zadaniem. |
| Magazyn | WebGUI zawiera wywołania AI i utrzymanie dzierżawy RTX. Potwierdzić brak sesji i uzgodnić niedostępność funkcji AI. Pozostawić zwykłą obsługę i Telegram bez zmian. Jeśli nie da się uniknąć wywołań i ponowień, uzgodnić dodatkową przerwę przed testem. |
| InfoTAB, dostęp zdalny, bazy i Docker | Pozostawić. InfoTAB Services API odczytuje statusy. W oknie może prawidłowo pokazać zatrzymane usługi. Pięć sprawdzonych kontenerów nie ma jawnych przydziałów urządzeń GPU ani trybu privileged. Produkcyjne terminale i ReVa pozostawić bez aktywnych sesji badawczych. |

Nie znaleziono aktywacji badanych silników przez odpowiadające im gniazda systemd. Timer analizy Bridge, dawne jednostki Ollama i broker Vision były nieaktywne. Timer postępu P3 jest odrębny. Nie wyłączać go ani monitoringu. Jawne zatrzymanie jednostki przez systemd nie uruchamia samoistnie jej polityki Restart. Osobne żądanie startu, zależność lub restart hosta nadal mogą odtworzyć produkcję. Nie wywoływać disable, mask, isolate, daemon-reload ani zmian plików jednostek. Źródła obejmują [systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html) i [systemd.unit](https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html).

### Warunki i kolejność przyszłego przełączenia

1. **PRODUKCJA.** Po osobnej zgodzie na P1 można pobierać artefakty i wykonywać statyczną kontrolę bez dostępu do akceleratorów przy zachowaniu zapasu zasobów. Bez zmian usług. Planowane próby sprzętowe wyłącznie w trybie LAB.
2. **Okno.** Przed każdą przerwą potwierdzić jej zakres i koniec, dostęp lokalny na wypadek utraty połączenia, kolejne uruchomienia Stage K i możliwe ponowienia. Timery są trwałe. Nie rozpoczynać przy aktywnym backupie, odtwarzaniu lub oczekującym ponowieniu. Zaplanować powrót z zapasem na zwolnienie urządzeń, uruchomienie produkcji i kontrolę przed kopią. Zapas docelowo wyznaczyć z próby bez modelu. Jeśli czasu nie da się zapewnić, odłożyć okno. Nie przesuwać backupu.
3. **Stan początkowy.** Zapisać lokalnie tylko stan i właściwości jawnie wybranych jednostek obu menedżerów, zależności, identyfikatory uruchomień, zdrowie usług i SHA256. Sprawdzić brak prac ręcznych, zadań B3, sesji Open Terminal, Hermes, Magazynu, Vision, wywołań zewnętrznych i zadań systemd. Sprawdzić UPS, RM, rezydentność i stan odzyskiwania osobno dla obu GPU. Nowa praca w trakcie przygotowania oznacza przerwanie przejścia.
4. **Wyciszenie klientów.** W uzgodnionym oknie po naturalnym zakończeniu pracy zatrzymać klientów użytkownika i ewentualnie Bridge w zatwierdzonym zakresie. Potwierdzić ponownie zerową aktywność, kolejkę i dzierżawy. Przed zatrzymaniem Gateway oba routery muszą być dostępne. Zatrzymać Gateway, sprawdzić wynik zamknięcia i brak błędów zwalniania modeli. Następnie zatrzymać oba routery oraz RADIO. Żaden niezależny RM LAB nie działa podczas tej sekwencji.
5. **LAB.** Warunkiem wejścia są nieaktywne wskazane jednostki, brak procesów potomnych, ponownego nasłuchu i nieuzgodnionych właścicieli KFD, DRM, NVIDIA oraz accel. Użyć odpowiednio uprawnionego odczytu właścicieli i porównać stan z bazą. Sama zerowa zajętość lub brak wyniku fuser bez uprawnień nie wystarcza. Nie zatrzymywać usług systemowych sterownika. Nie wysyłać żądań do wyłączonego RM.
6. **Nadzór lokalny.** Po wyłączeniu Gateway jego blokada przyjęć nie zabezpiecza LAB. Wymagać aktualnego ON_LINE, aktywności obu usług UPS i braku znacznika blokady. Utrata wiarygodnego odczytu, powrót produkcyjnej jednostki obliczeniowej, obcy klient urządzenia, koniec okna lub awaria nadzoru kończą własne obciążenie LAB. Przed pierwszym obciążeniem sprawdzić lokalne zatrzymanie również przy utracie połączenia. Bez autostartu i automatycznego wznowienia LAB po awarii.
7. **Powrót.** Zakończyć procesy i kontenery LAB, potwierdzić zwolnienie pamięci, urządzeń i portów. Przy prawidłowym UPS i bez awarii sprzętu przywrócić tylko wcześniej aktywne jednostki zatrzymane przez operatora LAB. Najpierw oba routery i RADIO, następnie Gateway. Sprawdzić health, status, brak blokady i recovery, właściwe modele oraz limity. Dopiero potem przywrócić Bridge i klientów, z WebUI po dostępności jego zależności. Sprawdzić skutki wznowienia Hermes i stan timerów. Nie wymuszać generacji testowej bez zgody.
8. **Pierwsza próba i odbiór.** Osobno zatwierdzona próba PRODUKCJA → LAB → PRODUKCJA bez obciążenia i bez pobierania modeli. Zmierzyć rzeczywisty czas przerwy, stan uchwytów, pamięć, stan usług i logi zamknięcia. PASS wymaga czystego przejścia w obie strony i zgodności z bazą. FAIL przy nieplanowanym starcie, timeoutach, błędzie zwolnienia, zmianie konfiguracji lub utracie dostępności po powrocie. Przy częściowym przejściu odtworzyć bezpieczny stan według zapisanej listy. Gdy stan urządzenia jest niepewny, zachować dowody i nie uruchamiać obciążenia ani resetu. Zero automatycznych prób naprawy. Wynik pierwszego podejścia poniżej.

### V1.8 — próba 3 z 19.12.2026

- PASS w zakresie przełączenia bez obciążenia. Dowody lokalne to receipt-1797718789.json, events.log i dzienniki systemd. W 37 s wykonano pełny cykl. Zatrzymano i uruchomiono ponownie 8/8 usług. Dla OpenCode potwierdzono kod 143 oraz zwolnienie PID, grupy i portu. Automatyczny powrót zakończony bez nowego STOP, bez śladów osobnego restore i bez pending.json.
- Wszystkie 20 próbek zgodne z dziennikiem. MemAvailable przed próbą 24,4998 GiB, w LAB 25,8092 GiB (+1340,83 MiB), po 24,4491 GiB (−51,91 MiB względem początku). Zajętość Radeona 147644 → 147596 → 147644 KiB, RTX 4 → 2 → 4 MiB. KFD 1 → 0 → 1. Pomiary całego hosta bez generacji nie określają dostępnej pamięci przy załadowanym modelu.
- Gotowość RTX po 1,411 s, Radeona wraz z powrotem NPU do uśpienia po 7,131 s, RADIO po 0,168 s. Po 1,316 s od rozpoczęcia kontroli Radeona jedyną przeszkodą było aktywne NPU. Nie testowano inferencji NPU.
- Powtórny odczyt potwierdził 7 nasłuchów, odpowiedzi obu routerów, RADIO, WebUI i RM IDLE bez zadań i rezerwacji. Zgodne 34 skróty, autostart i identyfikator startu systemu. Kontrole Stage K, UPS i błędów GPU bez alarmów. Przywracanie awaryjne nie było potrzebne. Kolejne okno i P1 wymagają decyzji operatora.

### V1.7 — przygotowanie próby 3

Zaktualizowano [narzędzie](../../tools/amd-inference-v1/switch.py) i [testy](../../tools/amd-inference-v1/test_switch.py) w LAB. Kopia poprzedniej wersji jest w archive-v14. Dowody wcześniejszych prób zachowano. Nie zmieniano konfiguracji usług ani sterowników.

- Po starcie każdego routera i RADIO oraz przy wznowieniu ich częściowego powrotu skrypt sprawdza gotowość zgodnie z instrukcją poniżej. Każda pętla kontroluje UPS, nowe błędy sprzętu, PID i identyfikator uruchomienia. Pomiędzy kontrolami oczekuje maksymalnie sekundę. Oczekiwanie obejmuje opóźnienie nasłuchu, ładowanie routera, kolejki znanych routerów KFD oraz przejście NPU do suspended. Właściciele spoza zatwierdzonego zestawu i obciążenie CUDA zatrzymują procedurę. Przed wejściem do LAB obowiązuje dotychczasowa ścisła kontrola.
- Pojedynczy limit gotowości wynika z TimeoutStartUSec danej usługi, obecnie 90 s. Budżet planistyczny wzrósł z 1280 do 1550 s. Razem z zapasem 30 min wymaga to ponad 55 min 50 s do najbliższej kopii przy obecnym zestawie jednostek. Nie jest to prognoza czasu przerwy.
- Wynik 47/47 symulacji w środowisku roboczym i na hoście. Odtworzono opóźnienie routera i przejście NPU, przekroczenie czasu, blokadę UPS, obce urządzenie, zmianę procesu, wznowienie oraz niezależny zapis dwóch błędów. Nadal nie ma dowodu jednoznacznie wskazującego przyczynę STOP w próbie 2.
- Na hoście odczytano odpowiedź ok z obu lokalnych /health i stan nasłuchu RADIO. Kontrola check obejmująca 34 pliki zakończyła się prawidłowo. Pełna sonda właścicieli z sudo i przełączenie V1.7 pozostają NOT_RUN.

**Odbiór próby 3 po osobnej zgodzie.** Jedno przejście bez obciążenia i bez pobierania modeli. Kontrola 20 próbek dla ośmiu aktywnych jednostek, obu przejść, braku dodatkowego wywołania restore i nowego STOP, potwierdzenia produkcji w receipt, braku pending.json, procesów, siedmiu nasłuchów, HTTP, RM, Stage K, UPS, 34 skrótów i błędów kernela. Przy błędzie najpierw ustalić stan usług i odtworzyć produkcję zgodnie z instrukcją. Bez automatycznego powtórzenia.

### V1.6 — weryfikacja przywrócenia po próbie 2

Operator wznowił powrót przez restore. O 23:05:24 rozpoczęto uruchamianie Gateway, następnie Bridge, OpenCode, Hermesa i WebUI. O 23:05:35 skrypt potwierdził przywrócenie. Czas 442 s obejmuje przerwę między uruchomieniami. Oba serwery llama.cpp i RADIO zachowały procesy z pierwszej części powrotu.

Niezależna kontrola o 23:06 CET potwierdziła 8/8 aktywnych jednostek z wynikiem success, 7/7 nasłuchów, zgodność 34/34 skrótów i 20/20 próbek w obu zapisach. Brak pending.json, trwałe potwierdzenie powrotu i kompletności pomiarów. Oba zasoby RM IDLE, brak kolejki, dzierżaw, blokady i potrzeby odzyskiwania. Gateway i llama.cpp raportowały ok. WebUI 0.13.5 odpowiadało i serwowało interfejs V15. Kontrole UPS i Stage K poprawne. Nie wykonywano inferencji ani testu funkcjonalnego klientów. Pełny automatyczny cykl pozostaje niezaliczony. Dokładna przyczyna pierwotnego przerwania nadal UNKNOWN.

### V1.5 — próba 2 z 19.12.2026

**Przejście do LAB potwierdzone. Automatyczny powrót FAIL.** Dziennik operatora, zapis stanu oraz dzienniki systemd obu menedżerów potwierdzają zatrzymanie ośmiu usług, w tym właściwie rozpoznane zakończenie OpenCode kodem 143. Od pierwszej próbki do próbki LAB upłynęło 10,775 s. Nie uruchomiono inferencji. KFD przeszedł z jednego klienta do zera, a NPU było uśpione w LAB.

Dostępny RAM wzrósł z 24,400 do 25,777 GiB (+1 410,41 MiB). Na Radeonie zwolniło się 52 KiB, na RTX 2 MiB. To pomiary całego hosta przy braku rezydentnych modeli. Zmiany między kolejnymi próbkami nie są pomiarem prywatnej pamięci procesu. Przyrost dodatni oznacza wzrost dostępnej pamięci lub spadek zajętości VRAM.

| Krok | Δ RAM MiB | Δ Radeon KiB | Δ RTX MiB |
|---|---:|---:|---:|
| Stop WebUI | +621,67 | 0 | 0 |
| Stop Hermes | +293,17 | 0 | 0 |
| Stop OpenCode | +40,30 | 0 | 0 |
| Stop Bridge | +50,25 | 0 | 0 |
| Stop Gateway | +124,55 | 0 | 0 |
| Stop RADIO | −5,11 | 0 | 0 |
| Stop Radeon | +160,73 | +8 | 0 |
| Stop RTX | +129,21 | +44 | +2 |
| Odczyt LAB | −4,36 | 0 | 0 |
| Start RTX | −40,61 | 0 | 0 |
| Start Radeon | −170,08 | 0 | −2 |
| Start RADIO | −29,34 | −12 | 0 |

Pierwsze 13 próbek było zgodne w obu zapisach. Automatycznie przywrócono 3 z 8 jednostek. Po starcie RADIO odnotowano NPU resuming. Kolejna kontrola urządzeń poprzedzała start Gateway. Skrypt wymaga natychmiastowego suspended. Możliwa kolizja z przejściowym stanem zasilania lub inicjalizacją GPU, dokładna przyczyna UNKNOWN bez ostatniego komunikatu z terminala. Sam stan resuming nie dowodzi obliczeń na NPU. W późniejszym odczycie NPU było uśpione. Kontrole 34 plików, zasilania, Stage K i dziennika błędów sprzętowych nie wykazały odchyleń.

**Weryfikacja powrotu, 23:04 CET.** Systemd oznaczył router Radeona jako uruchomiony o 22:58:30,922. NPU było w trakcie wybudzania o 22:58:31,123. Sesja sondy uprawnionej trwała od 22:58:31,273 do 22:58:31,304. Nasłuch Radeona rozpoczął się o 22:58:31,444. Kontrola wyprzedziła gotowość routera. Nie odnotowano wywołania startu Gateway. Brak zapisu wyniku sondy i komunikatu STOP uniemożliwia przypisanie błędu do jednego warunku. O 23:04 wciąż obecny był pending.json, a aktywne pozostawały dwa routery i RADIO. Brak potwierdzenia ukończenia restore. Kontrole odczytowe przed sondą wymagającą sudo przeszły. Dalszy wynik wznowienia opisano w V1.6.

Przed kolejnym eksperymentem ustalić dokładny powód STOP i zapisywać nazwę oraz wynik niezaliczonej kontroli. Nie pomijać kontroli właścicieli akceleratorów ani nie rozpoczynać kolejnej próby przed odbiorem produkcji.

### V1.4 — przygotowanie drugiej próby

Zaktualizowano [skrypt operatora](../../tools/amd-inference-v1/switch.py), [symulacje](../../tools/amd-inference-v1/test_switch.py) i instrukcję powrotu w prywatnym katalogu operatora. Zachowano poprzednie pliki jako archive-v12/*.bak oraz nienaruszone dowody pierwszej próby. Bez zmian jednostek i konfiguracji produkcyjnej.

1. Obsługa wyłącznie potwierdzonego przypadku exit-code 143 dla OpenCode. Weryfikacja obejmuje instancję, kod i czas zakończenia procesu, brak zmiany licznika restartów oraz potwierdzenie polecenia przez systemd.
2. Przed zatrzymaniem sprawdzany jest właściciel portu i grupa procesu. Po nim muszą zniknąć PID i połączenia, a grupa musi zniknąć lub być pusta.
3. Dodatkowy zapis ack oddziela wykonanie polecenia od weryfikacji. W razie niepewnego zatrzymania OpenCode przy wyciszaniu klientów backend pozostaje czynny. Jeżeli chroniące system warunki pozwalają, następuje powrót pozostałych potwierdzonych klientów. Stan nierozstrzygnięty wymaga ręcznego odbioru.
4. Po każdym poleceniu zapisujemy pomiar z czasem. Osobne próbki obejmują produkcję przed próbą, LAB i stan po powrocie. Wynik przywrócenia oraz kompletność pomiarów oceniamy oddzielnie.
5. Wynik symulacji 31/31 w środowisku roboczym i na hoście. Sprawdzono m.in. kod 143 w stanie failed, inny PID, niezgodną instancję, brak potwierdzenia, niezwolnioną grupę/port, błąd podczas przywracania klienta i utratę próbki. Kontrola odczytowa check przeszła na hoście i objęła 34 pliki. Kontrola wszystkich uchwytów z sudo i rzeczywista próba pozostają NOT_RUN.

**Plan próby drugiej (historia V1.4).** Wykonać pojedynczą próbę bez modeli zgodnie z poniższą instrukcją, z dodatkowym zapasem 30 min przed Stage K. Na koniec zweryfikować 8 jednostek przy aktualnym stanie wyjściowym, 7 nasłuchów, zgodność 34 plików, dziennik zamknięcia, nowe błędy sprzętu, zdrowie obu GPU w RM i działanie WebUI. Przy pełnym przebiegu dla 8 aktywnych jednostek oczekiwanych jest 20 próbek, w tym 16 po poleceniach. Jakikolwiek problem wstrzymuje dalsze próby do przeglądu, bez automatycznych ponowień.

### V1.3 — próba 1 z 19.12.2026 (historia)

**Przejście FAIL. Powrót automatyczny FAIL. Przywrócenie ręczne na poziomie 2 potwierdzone.** Wersja V1.2 została wycofana z prób. Nie uruchomiono silnika LAB ani obciążenia GPU.

- O 22:41:45 CET rozpoczęło się wyłączenie WebUI i Hermesa. O 22:41:48 podczas zleconego zatrzymania OpenCode proces zakończył się kodem wyjścia 143. Systemd zapisał failed/exit-code i PID 0. Poprzedni identyfikator uruchomienia był zgodny, proces i grupa kontrolna zniknęły, port był wolny. Kod 143 jest zgodny z obsługą SIGTERM, sam w sobie nie jest dowodem bezpiecznego zatrzymania.
- Weryfikacja off wymagała inactive/dead/success. Skrypt zapisał zamiar zakończenia trzeciej usługi, ale nie dopisał jej do zatrzymanych. Kontrola niespójnego stanu zatrzymała powrót również dla dwóch wcześniejszych klientów. Gateway, Bridge, RADIO i obie instancje llama.cpp zachowały identyfikatory uruchomień. LAB nie osiągnięto.
- Po kontroli zasilania, RM, urządzeń, sesji, dzienników i skrótów uruchomiono przez systemd użytkownika tylko OpenCode, Hermes i WebUI. O 22:42:33 wszystkie trzy jednostki były aktywne. Około 48 s od pierwszego stop do ponownej aktywacji usług. Dostępność aplikacji HTTP sprawdzono później. Odbiór objął 8/8 jednostek, 7/7 nasłuchów, API WebUI i Gateway, zgodność 34/34 plików, brak błędów jednostek i brak potrzeby recovery RM. Bez restartu hosta. Zapis przerwanej próby zarchiwizowano lokalnie jako ręczne przywrócenie. Nie wykonano testów funkcjonalnych z generacją.
- MemAvailable z sysstat o 22:40:02 wynosiło 25 399 716 KiB. Odczyty po zatrzymaniu trzech klientów przed ich wznowieniem wyniosły 26 648 412 i 26 614 372 KiB. Przyrost około 1,16–1,19 GiB ma charakter orientacyjny. Brak zsynchronizowanej próbki startowej w dzienniku. Radeon 151 191 552 B w odczytach przed, podczas i po przerwie, różnica 0 B. RTX 4 MiB podczas przerwy i po przywróceniu. Pełny odzysk RAM i VRAM w trybie LAB pozostaje UNKNOWN.
- Przed kolejną zgodą należy obsłużyć w narzędziu LAB potwierdzone zamknięcie OpenCode z kodem 143 bez globalnej akceptacji tego kodu, przetestować rzeczywiste przejście failed po stop i zapisywać próbki pamięci z czasem dla każdego kroku. Wymagać braku właściciela i potwierdzenia tożsamości procesu. Nie zmieniać produkcyjnej jednostki. Kolejna próba wymaga osobnego zatwierdzenia.

### Przygotowanie V1.2 (stan historyczny przed próbą)

[Mechanizm przełączenia](../../tools/amd-inference-v1/switch.py) i [testy symulacyjne](../../tools/amd-inference-v1/test_switch.py) pozostają poza produkcją. Testy z atrapami usług na dwóch środowiskach przeszły 14/14, w tym scenariusze awarii zatrzymywania każdej jednostki, przerwanego wznowienia i konfliktu portu. Odczyt check na hoście zakończony pomyślnie, 34 pliki konfiguracji i kodu w zestawie kontrolnym. Odczyt nie obejmuje pełnej kontroli uchwytów jako administrator. Suma timeoutów 1280 s nie jest pomiarem czasu przerwy. Przełączenie i wszystkie rzeczywiste powroty NOT_RUN. Nie potwierdzono gotowości do obciążeń. Przed osobnym oknem należy potwierdzić brak klientów spoza systemd i odpowiedzialność operatora za przerwę. Nie używać trial do uruchamiania benchmarków.

### P0.1 — obsługa lokalna i trzy poziomy przywracania

Wersja V1.7 bez obciążenia. Każda następna przerwa wymaga osobnej zgody. Narzędzie i testy są w katalogu operatora ~/ai-lab-p01/ z prawami 0700. Plik host wiąże kopię z nazwą hosta. Nie uruchamiać całego programu jako root. Nie używać zadań w tle. Dostęp do konsoli fizycznej powinien pozostać możliwy przez cały czas. Narzędzie nie instaluje usług, nie zmienia autostartu i nie uruchamia modeli.

**Teraz dozwolona jest kontrola odczytowa.** Wykonać jako operator z aktywnym menedżerem systemd użytkownika.

```bash
cd "$HOME/ai-lab-p01"
python3 -IB switch.py check
```

**Dopiero po osobnej zgodzie na rzeczywistą przerwę.** W lokalnym terminalu tryb trial wymaga dodatniej liczby minut w parametrze --reserve-min. Ustalić tę wartość przed oknem na podstawie dostępnego czasu na interwencję i kontrolę. Narzędzie dodaje do niej sumę limitów startu i zatrzymania usług. To budżet planistyczny, bez gwarancji czasu powrotu. Dodatkowe potwierdzenie LAB P0.1 i lokalne sudo są wymagane. Operator potwierdza brak prac zewnętrznych, zgodę na przerwę Bridge oraz dostęp do konsoli. Próbę odłożyć przy aktywnej pracy AI, zadaniu Magazynu, Vision, terminali, klientów zewnętrznych, niepewnym stanie UPS lub bliskiej kopii. Nigdy nie zasilać skryptu hasłem z pliku ani z argumentu.

**Kontrola V1.7.** Po uruchomieniu każdego routera skrypt oczekuje odpowiedzi ok z jego lokalnego /health. Dla RADIO potwierdza nasłuch gniazda executor.sock. Przed przejściem dalej sprawdza właścicieli urządzeń, brak pracy CUDA, puste kolejki KFD i stan suspended NPU. W fazie gotowości można poczekać na zakończenie inicjalizacji znanego routera i uśpienie NPU. Obcy właściciel, nieznany stan urządzenia, zmiana procesu, błąd GPU i blokada UPS przerywają przejście. Czas oczekiwania wynika z TimeoutStartUSec jednostki. Skrypt nie powtarza poleceń start. Przed próbą planuje także czas na te kontrole.

**Diagnostyka.** Po STOP w trybie trial lub restore sprawdzić prywatny plik stop.jsonl i ostatnie wpisy events.log. Każdy zapis STOP zawiera czas, etap, jednostkę, kategorię wyjątku, miejsce w kodzie i bezpieczną przyczynę. Zależnie od punktu przerwania zawiera też próbkę stanu urządzeń, wynik sondy HTTP, liczniki RM, stan usługi, UPS lub czas oczekiwania. Pierwotny STOP oraz błąd powrotu są zapisywane osobno. Odczyt check nie tworzy dziennika. Brak pliku po wymuszonym zakończeniu procesu lub błędzie dysku nie jest dowodem sukcesu. Nie publikować surowych dzienników. Przy STOP nie ponawiać trial. Najpierw ustalić stan produkcji i obecność pending.json.

**Kontrola OpenCode.** Dla OpenCode wymagane są właściciel portu 14096 zgodny z PID usługi, właściwa grupa kontrolna i identyfikator uruchomienia. Warunkowa akceptacja kodu 143 dotyczy tylko zleconego przez tę próbę i potwierdzonego polecenia stop. Sprawdzić zapisy pending (zamiary), ack (potwierdzenia polecenia), stopped (zweryfikowane zatrzymania) i oc (tożsamość oraz czas). Skrypt nie zmienia SuccessExitStatus. Przy nieznanym stanie OpenCode podczas wyciszania klientów nie przechodzi do wyłączania backendu. Po sprawdzeniu warunków powrotu próbuje przywrócić niezależnych klientów. Gdy problem pozostaje, zachowuje pending.json do kontroli.

**Dowody.** Pole samples w pliku lokalnym i wpisy Pomiar w events.log obejmują czas, MemAvailable w KiB, zajętą pamięć Radeona w bajtach, RTX w MiB, liczbę klientów KFD i stan zasilania NPU. Porównywać PRODUKCJA/przed z LAB. Dla RAM odjąć stan początkowy od dostępnej pamięci w LAB, dla VRAM stan LAB od zajętości początkowej. Sprawdzić także PRODUKCJA/po. Brak próbki lub pola oznaczone missing oznaczają UNKNOWN. Sam plik receipt potwierdza weryfikację powrotu. Osobno sprawdzić lab_completed, production_verified i telemetry_complete oraz log przerwy. Nie oznaczać całej próby PASS wyłącznie na podstawie powrotu.

**Poziom 1 — powrót w skrypcie.** Po kwalifikacji trial zatrzymuje wybrane jednostki, mierzy stan bez obciążenia i natychmiast wraca do produkcji również po wyjątku, jeśli kontrola bezpieczeństwa pozwala. Nie pozostawia otwartego okna do uruchamiania innych programów. Do pracy z obciążeniem konieczna będzie kolejna kwalifikacja. Zapis pending.json przechowuje stan przed próbą, zamiary (pending), potwierdzone zatrzymania (stopped), identyfikatory i sumy. events.log zawiera tylko zdarzenia przełączenia. Po weryfikacji powstaje receipt-<czas>.json. Przy przerwaniu procesu i pozostawionym pending.json, dopiero po upewnieniu się, że poprzedni proces zakończył pracę, sprzęt jest zdrowy i LAB nie działa, wykonać jako operator:

```bash
cd "$HOME/ai-lab-p01"
python3 -IB switch.py restore
```

Skrypt nie uznaje samego zamiaru stop za dowód. Jeśli zmienił się start hosta, wystąpił błąd zamknięcia, konflikt uchwytów lub zmiana sum, nie wymuszać ponowienia. Zanotować komunikat. Utrata terminala, dostępu sudo, zasilania lub SIGKILL może wymagać powrotu ręcznego. Brak automatycznego restartu hosta i brak usługi nadzorującej.

**Poziom 2 — ręczne przywrócenie przez systemd bez switch.py.** Tylko przy bezpiecznym zasilaniu, braku aktywnego skryptu lub procesów LAB oraz po wyjaśnieniu przyczyny. Nie kasować pending.json. Przejrzeć stan lokalnie, bez publikowania danych. Odczytać before, pending, stopped, porównać boot z bieżącym identyfikatorem i sprawdzić wynik ostatnich operacji w journalctl. Przy niejednoznacznym stop porównać InvocationID i log zakończenia. Nie uruchamiać jednostek nieobecnych w before. Poniższe polecenia są pojedynczymi krokami, nie skryptem do wklejenia w całości.

```bash
cd "$HOME/ai-lab-p01"
cat pending.json
cat /proc/sys/kernel/random/boot_id
systemctl is-active ai-ups-protect ai-ups-rm-coordinator ai-vision-gpu-observer ai-egpu-gen3-ha
test ! -e /run/ai-ups-rm/power_failure && echo "Brak znacznika blokady"
python3 -IB /usr/local/lib/ai-ups-rm/coordinator.py --probe
systemctl --user list-timers 'ai-platform-stage-k-*'
systemctl --user status ai-platform-stage-k-daily ai-platform-stage-k-weekly --no-pager
systemctl show ai-platform-radio ai-llama@radeon ai-llama@rtx ai-gateway ai-bridge -p Id -p ActiveState -p Result -p InvocationID
systemctl --user show ai-opencode hermes-gateway open-webui -p Id -p ActiveState -p Result -p InvocationID
sudo fuser -v /dev/kfd /dev/dri/renderD* /dev/dri/card* /dev/accel/accel* /dev/nvidia0 /dev/nvidiactl /dev/nvidia-uvm
nvidia-smi --query-compute-apps=pid --format=csv
ss -Hltn
```

Wymagane są świeże OL bez OB, LB lub FSD, brak blokady i ustalone pochodzenie wszystkich uchwytów. Brak odpowiedzi sondy nie oznacza poprawnego zasilania. Przejrzeć dziennik kernela od początku próby pod kątem resetów, MES, Xid i OOM oraz dziennik Gateway pod kątem Native shutdown blocked. Gdy stan jest niepewny, zatrzymać procedurę. Nie usuwać blokad ani nie zabijać procesów. W razie zgodności uruchamiać pojedynczo wyłącznie brakujące jednostki aktywne przed próbą i zatrzymane w jej ramach. Po każdym kroku sprawdzić is-active we właściwym menedżerze. Zatrzymać się przy pierwszym błędzie.

```bash
sudo systemctl start ai-llama@rtx.service
sudo systemctl start ai-llama@radeon.service
sudo systemctl start ai-platform-radio.service
```

Po potwierdzeniu wszystkich trzech zależności i ochrony UPS:

```bash
sudo systemctl start ai-gateway.service
curl -qfsS --noproxy '*' --max-time 5 http://127.0.0.1:11435/health | python3 -IB -c 'import json,sys; d=json.load(sys.stdin); print(d["status"],d["llama_cpp"],d["resource_manager"]["state"],d["gpu_residency"]["recovery_required"],d["maintenance"])'
```

Przed wznowieniem klientów wymagane ok ok IDLE False False i oba zasoby zdrowe. Sprawdzić pustą kolejkę, brak dzierżaw, oba właściwe presety i wcześniej aktywne terminale. Następnie dla składników zakwalifikowanych do odtworzenia:

```bash
sudo systemctl start ai-bridge.service
systemctl --user start ai-opencode.service
systemctl --user start hermes-gateway.service
systemctl --user start open-webui.service
curl -qfsS --noproxy '*' --max-time 5 http://127.0.0.1:3000/api/version
```

Powtórzyć odczyty obu menedżerów, nasłuchów, UPS, Stage K i Gateway. Sprawdzić sumy według hashes w pending.json niezależnie od skryptu, lokalnie i bez uprawnień root.

```bash
python3 -IB -c 'import json,hashlib,pathlib; h=json.load(open("pending.json"))["hashes"]; bad=[p for p,v in h.items() if hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()!=v]; print("Pliki",len(h),"różnice",len(bad)); raise SystemExit(bool(bad))'
```

Wymagane zero różnic, zgodność kontekstów 524288 i 98304, brak nieplanowanych restartów i nowych błędów. Po niezależnym odbiorze operator archiwizuje pending.json pod nową nazwą wraz z wynikiem ręcznej kontroli. Nie oznaczać ręcznej interwencji jako udanej próby automatycznej.

**Poziom 3 — kontrolowany restart przez administratora.** Wyłącznie po osobnej zgodzie, gdy powrót na poziomie usług jest niemożliwy, a przyczyna i bezpieczeństwo restartu zostały ustalone. Chronić dowody, potwierdzić dostęp do konsoli, stabilność zasilania, zakończenie zapisów, brak aktywnej kopii, odtwarzania i innych prac użytkowników. Sprawdzić stan enabled, logowanie i uruchamianie usług użytkownika. Sam restart może uruchomić też wcześniej nieaktywne jednostki z autostartem. Użyć standardowej funkcji ponownego uruchomienia Ubuntu z konsoli. Bez wymuszania, resetów GPU, automatycznego restartu lub pętli naprawczych. Po starcie sprawdzić montowanie danych, eGPU, sterowniki, oba menedżery systemd, ochronę UPS, zaległe timery Stage K, Gateway, modele, WebUI i sumy według poziomu 2. Stary zapis służy wyłącznie do porównania. Skrypt odrzuca restore z poprzedniego uruchomienia.

**Usunięcie narzędzia.** Po zamknięciu próby, braku pending.json i odbiorze produkcji można zarchiwizować lokalne dowody i usunąć tylko własny katalog operatora ai-lab-p01 po sprawdzeniu jego zawartości. Nie ma globalnych jednostek ani pakietów do odinstalowania.

**STOP i rollback każdego etapu.** Przed startem sprawdzić pamięć dostępną, PSI, przyrost swap, stan cgroup, VRAM/GTT, aktywne procesy, temperatury, ograniczenia sprzętu, błędy kernela, UPS, wolne miejsce i lokalną ścieżkę zatrzymania. Wyznaczyć zapas z pomiarów produkcji, limitów producenta i obowiązujących zabezpieczeń. Brak podstaw do bezpiecznego limitu blokuje obciążenie. Przy presji, niekontrolowanym swapowaniu, błędach MES/Xid, resecie, przegrzaniu lub kolizji przerwać tylko LAB, zachować dowody i ustalić przyczynę. Bez restartu GPU i usług. Po próbie usunąć własne procesy, mapowania i nasłuchy. Przy pełnym cleanup po decyzji operatora zachować uzgodnione wyniki, zweryfikować realpath i granice montowań, usunąć wyłącznie zasoby z manifestu, w tym własne obrazy i wolumeny. Bez globalnego prune. Sprawdzić miejsce, stan produkcji i brak pozostałości. Przy odchyleniu nie przywracać automatycznie cudzych plików.

## Etapy wykonawcze

Dla wszystkich poniższych etapów wynik początkowy to **NOT_RUN**. Każdy wymaga wspólnego kontraktu, wcześniejszych wyników potrzebnych do danej próby i zgody na zakres. PASS wymaga dowodów oraz kontroli produkcji po zakończeniu. FAIL oznacza potwierdzony błąd lub naruszenie kryterium. UNKNOWN obejmuje niewystarczający dowód. Opcje niedostępne opisujemy osobno. Niepowodzenie ścieżki GPU nie przekreśla niezależnego P5.

### P1 — HIP EP i Qwen4

**V1.11 — P1.5.** Zatwierdzono przygotowanie sondy i symulacje. Nie zatwierdzono rzeczywistej przerwy, uruchomienia GPU ani pobrania modelu.

- [Sterowanie](../../tools/amd-inference-v1/p15.py) współdzieli katalog operatora, blokadę, pending.json i mechanizm przywracania P0.1. Plik switch.py bez zmian. [Sondę](../../tools/amd-inference-v1/p15.c) skompilowano systemowym cc z nagłówkami [ORT 1.31.0](https://github.com/microsoft/onnxruntime/tree/v1.31.0/include/onnxruntime/core/session) i opcjami -O2 -Wall -Wextra -Werror -ldl. Plik benchmarks/p15/probe ma tryb 0600. Sprawdzono skróty 1732 plików i cele dowiązań oraz mapowanie topologii KFD na DRM dla gfx1150. Odtworzenie binarium wymaga ponownego porównania skrótu z wartością w skrypcie.
- Warunki rzeczywistej próby obejmują nową zgodę, kontrolę czasu do Stage K, dostęp lokalny, zniesienie blokady wykonania tylko sondy po kontroli integralności, bramki P0.1 i potwierdzony stop 8 usług. Planowana jednostka przejściowa systemd działa jako operator bez sieci z ograniczeniem urządzeń do KFD i węzła render Radeona. Czas nadzoru oparto na TimeoutStartUSec routera. Proces czeka na sygnał po kontroli tożsamości i wyłączności. Monitor rejestruje RAM, PSI, VRAM, temperatury ACPI i GPU. Próg krytyczny ACPI dotyczy strefy systemowej. Czujnik edge nie udostępnia własnego progu krytycznego. Brak sprzętowej izolacji i gwarancji wykrycia obciążenia między pomiarami.
- Wymagane potwierdzenia to jeden GPU HIP zgodny z PCI, pamięć HIP, utworzenie i zwolnienie uchwytu hipBLASLt, rejestracja i wyrejestrowanie EP przez ORT, przyrost liczby urządzeń GPU AMD o jedno, kontrola ścieżek bibliotek i poprawne wyjście. Brak mnożenia macierzy, modelu, sesji inferencji i walidacji wydajności Tensile. Integracja rzeczywistego systemd, HIP i ORT pozostaje NOT_RUN.
- [Testy P1.5](../../tools/amd-inference-v1/test_p15.py) 19/19, P0.1 47/47 oraz [atrapy C](../../tools/amd-inference-v1/mock_p15.c) 11/11 na hoście. Potwierdzono 34 skróty produkcji, niezmienione PID 8 usług, brak restartów i pending.json, RM IDLE, Stage K i UPS bez alarmów.
- Przed powrotem sprawdzić zakończenie jednostki, zwolnienie urządzeń i błędy kernela. Przy błędzie zachować prywatne results/<jednostka>/probe.log i monitor.jsonl oraz diagnostykę P0.1. Brak potwierdzenia bezpieczeństwa wstrzymuje automatyczny powrót. Przed ręcznym restore wymagane potwierdzenie zakończenia sondy, wolnych urządzeń i zdrowia hosta. Bez ponawiania próby. Usunięcie P1.5 po odbiorze obejmuje jej dwa pliki Python w katalogu operatora, benchmarks/p15, manifests/p15 i własne wyniki po zabezpieczeniu dowodów. Zachować bazę P0.1.

**V1.10 — P1.4.** Operator zatwierdził porównanie i przygotowanie prywatnego zestawu bibliotek. Wybrano ROCm 10.2.0. Pobranie modelu, uruchomienie GPU i przerwa w produkcji pozostają poza zgodą.

- Podpisy InRelease AMD i Ubuntu oraz skróty indeksów i 6 pakietów zweryfikowane. Pakiety DEB wyłącznie rozpakowano, bez instalowania i skryptów instalacyjnych. [Repozytorium AMD dla Ubuntu 26.04](https://stable.repo.amd.com/rocm/core/packages/ubuntu2604/). HIP EP wymaga 51 wersjonowanych symboli HIP i 23 COMGR, dostępnych zarówno w 10.1.0-3 (HIP 7.16), jak i 10.2.0-2 (HIP 7.17). Obie wersje mają COMGR 3.5.0. Tylko pierwsza wymaga bezpośrednio libLLVM i libclang-cpp 24.0git. Dla 10.1 sprawdzano interfejs HIP i COMGR, bez przygotowania pełnego środowiska tej wersji.
- Z runtime, base i sysdeps 10.2 wyodrębniono 15 bibliotek (187 593 536 B). Oddzielnie dla ld.lld i lld przygotowano libxml2.so.2 oraz ICU 74 z podpisanego indeksu Ubuntu noble-updates. Razem 18 plików bibliotek, 222 496 688 B. Dowiązania wyłącznie z pakietów, cele wewnątrz LAB. Nie zmieniano SONAME. Pliki 10.1 usunięto z katalogu wykonawczego. Pakiety źródłowe zachowano w LAB.
- Sprawdzono rekurencyjnie 36 plików ELF HIP EP oraz HIPRTC i builtins, łącznie 66 różnych plików w 38 analizach. W założonych ścieżkach brak nierozwiązanych DT_NEEDED i silnych importów dynamicznych. Statyczny wynik nie potwierdza dlopen, JIT, działania urządzeń ani inferencji. Pliki HIP EP nadal bez bitów wykonywania. Sprawdzić w osobnym oknie przed pobraniem modelu.
- Dowody w manifests/rocm, results/rocm-static.json i config/rocm-10.2.json. Wycofanie przez usunięcie tylko własnego zestawu core-10.2, xml-tools i jego dokumentacji lokalnej po weryfikacji manifestów. Bez zmian produkcji. Potwierdzono ponownie 1714 plików HIP EP, 18 bibliotek, 34 skróty produkcji, niezmienione PID ośmiu usług, 0 restartów, RM IDLE, Stage K i UPS bez alarmów.

**V1.9 — przygotowanie statyczne 19.12.2026.** Integralność PASS. Kompletność runtime FAIL. Uruchomienie na gfx1150 UNKNOWN, inferencja NOT_RUN.

- Przed zapisem potwierdzono dostępne źródła Stage K, brak aktywnej kopii i brak montowań obejmujących LAB w sprawdzonych kontenerach. Katalog 0700. W LAB utworzono tylko runtimes, manifests i results. Przywracanie przez usunięcie własnych artefaktów po kontroli manifestu. Brak zmian globalnych.
- HIP EP v0.5.6, commit 4d5f67a94c25bdf010c3ca789a07e6917de41140. ZIP zgodny z SHA256 wydania. Sprawdzono nazwy, typy i prawa. Rozpakowano bez bitów wykonywania 1714 plików o łącznym rozmiarze 2 260 243 441 B. Ponowny odczyt zgodny z manifestem. Dowody lokalne w manifests/hip-ep.json, manifests/SHA256SUMS, manifests/files.sha256 i results/elf.json.
- KFD 110500. Potwierdzono 50 obiektów AMDGPU o identyfikatorze 0x43 (gfx1150) i rozpakowanie 50 plików metadanych hipBLASLt. Biblioteka własnych jąder gfx11 zawiera 92 obiekty gfx11-generic oraz 2 gfx1151 z symbolami Winograd. Nie zakładać dostępu do optymalizacji gfx1151. Instrukcja Linux wymienia gfx1151.
- Analiza 36 plików ELF obejmuje model_benchmark, ORT 1.31.0, OGA, HIP EP i hipBLASLt. W paczce i standardowych bibliotekach systemu brakuje libamdhip64.so.7, libamd_comgr.so.3 oraz libxml2.so.2 dla lld i ld.lld. Sprawdzone wymagania wersji znalezionych bibliotek spełnione. Potrzebna glibc 2.43. Przy dalszych pracach izolować ścieżki producenta i pusty element ścieżki OGA. Bez zmian SONAME i bibliotek produkcji.
- [Konfiguracja wydania](https://github.com/ROCm/hip-ep/blob/v0.5.6/cmake/deps.txt) wskazuje TheRock 10.1.0 dla Linuksa (HIP 7.16). Przed uruchomieniem porównać minimalny zestaw z ROCm 10.2.0 dla gfx1150, sprawdzić pełny łańcuch zależności oraz potrzebę użycia lld. Dodatkowych pakietów nie pobierano.
- Kontrola po analizie potwierdziła te same PID ośmiu usług, 0 restartów, 34 zgodne skróty, RM IDLE, Stage K i UPS bez alarmów. Bez zmian usług, modelu i testów GPU. Dalszy zakres wymaga zgody.

**Plan P1**

1. Po zgodzie na P1 przygotować manifest, sprawdzić prywatność katalogu, Stage K, dostępne miejsce i lokalne zatrzymanie bez GPU. Pobrać tylko oficjalne, zaakceptowane artefakty do LAB. Sprawdzić SHA256 ZIP oraz strukturę, prawa i ścieżki archiwum przed rozpakowaniem.
2. Przed wagami sprawdzić obecność model_benchmark, ORT, OGA, hipBLASLt, danych Tensile gfx1150, obiektów GPU, HIP i COMGR. Odczytać ELF, zależności i symbole. Ustalić zgodny runtime. Zakaz wymuszania innego celu GFX, podmiany SONAME i ładowania z produkcji. Brak zgodności kończy próbę z diagnostyką.
3. Po udanej próbie P0.1 w kolejnym zatwierdzonym oknie LAB zweryfikować widoczność tylko Radeona, urządzenie gfx1150 i inicjalizację EP. Zwolnić zasoby sondy i pozostać w kampanii. Przed transferem uzyskać zgodę na model. Pobrać przypiętą rewizję AMD, zweryfikować SHA256 LFS i identyfikatory Git pozostałych plików, zapisać lokalne SHA256. Sprawdzić pliki zewnętrzne ONNX i plan alokacji przed inicjalizacją modelu.
4. W ramach kampanii po zatwierdzeniu próby i ponownej kontroli wyłączności wykonać krótki deterministyczny test tekstowy z jawnym małym limitem kontekstu i pojedynczą sekwencją. Zachować ścieżki i skróty załadowanych bibliotek, profil przydziału węzłów ORT, aktywność kerneli HIP związaną z PID, pamięć i wynik. Oddzielić tokenizację i sterowanie CPU od zastępowania operatorów GPU. Sam wzrost zajętości nie jest dowodem.
5. PASS po poprawnej odpowiedzi, powtórzeniu po zwolnieniu, potwierdzonych obliczeniach na 890M, braku niezamierzonego fallbacku i czystym zakończeniu. FAIL przy niezgodnym ABI, błędzie operatora, błędnej odpowiedzi kontrolnej lub naruszeniu izolacji. Wycofać środowisko P1 według manifestu. Bez integracji.

### P2 — jedno okno 512K

Warunki wejścia i wycofanie według V1.44. PASS po sprawdzeniu pełnej długości, nienaruszonego wejścia, wymaganych bibliotek, telemetrii, zwolnienia zasobów i LAB. Oddzielny PASS odtworzenia wymaga wszystkich trzech kodów w kolejności. Błędne kody oznaczają FAIL odtworzenia. Niepełna generacja lub przerwanie wymaga oceny, bez automatycznego ponowienia. Pojedynczy pomiar nie rozstrzyga stabilności ani wyniku ECM4.

### P3 — FastFlowLM i interfejs

Po P1 i ustaleniu bezpiecznego zakresu P2 skompilować wydanie Linux XRT z OGA. Sprawdzić qwen4-oga-hipep:35b-a3b, źródło modelu i faktycznie załadowany EP. Nie zezwalać na ciche pobranie innego runtime. WebUI LAB z własną bazą, nowym administratorem, wyłączoną rejestracją po inicjalizacji i bez dostępu Warsztatu. Porty i izolacja według V1.46. Bez zewnętrznej ekspozycji i importu produkcji.

Testy OpenAI API obejmują SSE, thinking, obraz, ID i argumenty narzędzi, wieloetapowość, korektę błędu, przerwanie, usage, prefix cache, V15 i Work Status. Porównać ostatnie wywołanie z licznikiem silnika. PASS osobno dla funkcji po zgodności z zapisem żądań syntetycznych. FAIL przy utracie ID, błędnym usage lub dalszej pracy po anulowaniu. Usunąć instancję i prywatne wolumeny LAB.

### P4 — dekodowanie spekulacyjne (odłożone)

Po stabilnej kontroli P3 sprawdzić oddzielnie MTP i DFlash2 dla konkretnego modelu, Linux i gfx1150. Dostępność NPU lub innego modelu nie kwalifikuje GPU. Porównać bazę i aktywne warianty na tym samym materiale. Rejestrować liczbę proponowanych i przyjętych tokenów, przejścia do zwykłego decode, szybkość, pamięć, jakość, reasoning i narzędzia. PASS wymaga śladu aktywności i poprawnego wyniku. Nieaktywna ścieżka pozostaje NOT_RUN, błędna weryfikacja FAIL. Wyłączyć wariant i usunąć jego procesy.

### P5 — niezależne NPU (odłożone)

Po potwierdzeniu izolacji i pamięci ocenić HRX bez globalnego XRT oraz izolowany XRT z odpowiednią wersją amdxdna. Najpierw zatwierdzony mały model, ślad zadań NPU i CPU, następnie warianty według zapasu pamięci. Preferowana kolejność qwen4-lowmem:35b-a3b, qwen4:35b-a3b, qwen4-dflash2:35b-a3b. Zmierzyć rzeczywistą pamięć przypiętą, cache dysku, przepustowość, kontekst, energię i udział CPU. PASS dla wariantu z dowodem pracy NPU i bez degradacji systemu. FAIL przy błędach lub presji. Sprawdzić zwolnienie buforów i zamknięcie accel. Bez zmian BIOS i UMA.

### P6 — współbieżność (odłożone)

Wejście po stabilnych testach pojedynczych zasobów. Siedem układów obejmuje trzy pojedyncze, trzy pary i komplet. Utrzymać stały zestaw pracy. Radeon prowadzi analizę, RTX programuje, NPU niezależnie weryfikuje. Dowody to wspólna oś czasu z aktywnością urządzeń, czas zadania, poprawne zadania na godzinę, DDR5, moc, temperatury, degradacja każdej roli i jakość. PASS współbieżności wymaga nakładania obliczeń. Brak zysku oznacza rezygnację z trzeciej roli, błędy wykonania FAIL. Podział jednego modelu tylko przy udokumentowanym backendzie natywnym. Wycofać wszystkie grupy testowe.

### P7 — integracja

Po wyborze silników przygotować wyłącznie kod Gateway i RM z czystej rewizji, odtworzyć konfigurację syntetycznie. Zacząć z atrapami bez urządzeń. RM LAB nie konkuruje z produkcją. Testy sprzętowe wyłącznie po zatrzymaniu produkcyjnego Gateway i potwierdzeniu wyłączności w LAB. Przed powrotem do PRODUKCJI zakończyć laboratoryjny RM. Sprawdzić /models, /slots, /models/load, /models/unload i ich rzeczywiste odpowiedniki, rezydentność, rezerwacje, NPU, awarię klienta, anulowanie, autoryzację i zwolnienie pamięci. PASS po testach kontraktowych i negatywnych. FAIL za fałszywy stan, kolizję lub wyciek dostępu. Wycofać kopie i lokalne porty.

### P8 — B3 COOP V4.1

Po P3 i wymaganym minimum P7 potwierdzić SHA256 dokładnego promptu V4.1, kryteriów i kopii wejść Volvo ECM4. Brak zgodnego wzorca blokuje porównanie. Odseparować wyniki, stare rozmowy, pamięć agentów i odpowiedzi referencyjne. Jednorazowe projekty Ghidra/ReVa, zgodny QEMU i GDB, Open Terminal, OpenCode oraz WebUI LAB. Bez połączeń z usługami produkcji. Powtórzyć kontrolę llama.cpp w LAB. Oceniać osobno poprawność techniczną oraz samodzielność, użycie narzędzi, kod, błędy, korekty, delegowanie, nadzór, wykorzystanie rezultatów i równoległość. Zachować czas całości i koszt kontekstu. PASS porównania wymaga identycznych kryteriów i śladów wykonania. Skażenie prób oznacza FAIL. Usunąć kopie robocze, porównać skróty oryginałów.

### P9 — decyzja

Po rozliczeniu wszystkich wariantów ze statusami zestawić wydajność, jakość, energię, stabilność, maksymalny potwierdzony kontekst i zgodność. Oddzielić brak pomiaru od słabego wyniku. Przedstawić role, koszty, ryzyko, plan powrotu do b13171 oraz wariant NO_CHANGE. PASS raportu wymaga odtwarzalnych dowodów, jawnych luk i końcowej kontroli produkcji. Niewyjaśnione rozbieżności oznaczają FAIL odbioru. Zamknięcie przez kontrolowany cleanup lub zachowanie wskazanych artefaktów LAB. Każda migracja wymaga oddzielnego projektu i zgody.
