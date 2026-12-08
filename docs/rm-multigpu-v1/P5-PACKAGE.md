# P5 — kontrolowane wdrożenie i odbiór produkcyjny

2026-12-08. Operator zatwierdził P5 po odbiorze P4. Bez ponownej implementacji RM.
Baza kodu: fd12aded698921b92d4870e7bffe1cb64dd7219d; main potwierdzony na GitHub.
Kandydat: 09ff38da8e3d72021432bdf97845ab20f987fa5dad34691d6a3970f21a8de5ce.
Raport P4: 3991e0782c2ad87837aa94414c1e5d3e850030cc2f00ef0e45978b2e9e91afd0.
Odczytowy audyt lokalny: tar/worktree 27/27, oba hashe PASS; P4 PASS,
produkcja PAUSED, obie karty idle, UPS guardian/coordinator aktywne.
P5.1 pakiet preflight przygotowany, kontrola składni i archiwum PASS;
wykonanie root preflight i odbiór manifestu nadal NOT RUN.
Nie uruchamiać produkcji bez tego odbioru.

## Bramki
1. P5.1 — ponowny root-only preflight: porównanie snapshotu DIRECT-V2,
   155 źródeł i plików krytycznych, runtime tree i b12974, PCI/ROCm0/CUDA0,
   rzeczywiste GPU ownership, UPS OL/margines, markery, porty, stan usług.
   Przygotować w prywatnym katalogu root payload i manifest starych/nowych
   hashy oraz metadanych. Bez zmian plików produkcji.
2. P5.2 — niezależnie odebrać manifest. Trwale wdrożyć zatwierdzone 15 plików
   rdzenia/RADIO, 3 integracje klientów, 2 pliki Gateway i 7 nowych plików
   instancji/profili. Zachować konfigurację modeli oraz istniejące uprawnienia.
   Użyć zatwierdzonych presetów bez testowego log-verbosity. Wdrożyć unity
   w /etc/systemd/system, nie /run; wyłączyć historyczny autostart
   ollama-rtx-lateboot, zachować wyłączony stary router. Zweryfikować
   zależności, systemd-analyze, enablement i plan rollback przed startem.
3. P5.3 — najpierw oba routery, RADIO, Gateway w maintenance; potwierdzić
   inventory, global scope, capacity=2, per_gpu=1 i odmowę przyjęć.
   Następnie otworzyć Gateway, sprawdzić health i uruchomić istniejących
   klientów/bridge/timer zgodnie z kontraktem. W razie błędu zatrzymać
   dopływ pracy; potwierdzić GPU ownership przed rollback.
4. P5.4 — odbiór produkcyjny klientów, statusów, autostartu i monitoringu.
   InfoTAB API działa, ale historyczne klucze Ollama/ComfyUI wymagają
   minimalnej korekty zgodnej z firmware; nie mapować fałszywie stanów.
   Vision/RADIO zachowuje globalną wyłączność; zdalny fizyczny E2E tylko
   przy dostępnym stanowisku, bez ruchu robota.
5. P5.5 — sprawdzić i uzupełnić Stage K: dotychczasowe statusy 4/4 PASS
   nie są backupem po wdrożeniu. Aktywny K3 ma historyczną listę konfiguracji
   Ollama i nie zawiera nowych unitów/profili. Rozszerzyć istniejący mechanizm
   bez nowego systemu backupowego, zachować oddzielenie sekretów
   (direct-v2.env i native-api-key mają mode 0600, nie dodawać do jawnego
   config.tar.gz). Aktywny checkout Stage K jest starszy i ma lokalne zmiany;
   nie resetować go ani zastępować całego drzewa. Nowy daily, weekly i restore
   validation oraz weryfikacja rzeczywistego zakresu nowego backupu.
6. P5.6 — manifest i raport końcowy, CI, PR do main. Merge wyłącznie po
   rzeczywistym odbiorze i oddzielnej zgodzie operatora.

Nie powtarzać benchmarków P3/P4; krótkie produkcyjne próby klientów
służą weryfikacji instalacji. Fizyczny zanik zasilania, wypięcie eGPU,
crash GPU i trzecia karta nie były sprawdzane fizycznie w P4.

## P5.1 — odbiór PASS / P5.2 READY

Root preflight i niezależna weryfikacja manifestu PASS: 155 źródeł, 14 krytycznych plików, oba runtime b12974, GPU ownership CLEAR, UPS OL 100%. Pakiet P5.2 obejmuje wyłącznie zaakceptowane 20 zastąpień i 7 nowych plików, trwałe unity systemd oraz wyłączenie historycznego autostartu Ollamy. Zachowuje maintenance, uprawnienia, snapshot, sprawdzenie hashy i rollback przy potwierdzonym ownership. Test zapisu atomowego replace/create/collision PASS. Nie uruchamia produkcji. P5.2 instalacja NOT RUN.

## P5.2 PASS / P5.3 READY

Instalacja 27/27 PASS, autostart obu instancji aktywny, stary router i historyczny autostart Ollamy wyłączone. Niezależnie potwierdzono sumy 24 dostępnych plików oraz zależności usług; trzy pliki zweryfikowane przez pakiet root zostaną ponownie sprawdzone przed startem. Dwa katalogi drop-in mają 0700 w wyniku umask; P5.3 przywraca przewidziane 0755 dla niesekretnej konfiguracji. P5.3: oba routery, RADIO, Gateway maintenance i weryfikacja odmowy admission, następnie Gateway open i dotychczasowe usługi. Bez nowych mechanizmów wykonawczych. Kontrola składni i odwołań do istniejących helperów PASS, wykonanie NOT RUN.

## P5.3 PASS / P5.4 IN PROGRESS

Trwała produkcja RUNNING po poprawnym preflight, maintenance 503, scope RADIO multi-global, inventory 4+3 i otwarciu Gateway. Obie instancje oraz dotychczasowe usługi, UPS i autostart aktywne. Niezależny health/status PASS. Smoke produkcyjny (bez benchmarku): Qwen4 Radeon i RTX, BGE 1024, właściwy binding i warm BGE PASS; finalnie IDLE bez lease/recovery. Telegram middleware na faktycznie zainstalowanym Hermes PASS, bez transportu zewnętrznego. Pierwszy test OCR zatrzymał się przed inferencją z powodu błędu nazwy fixture w skrypcie; zachowano FAIL, poprawiono tylko nazwę i wznowiono od OCR. Nie modyfikowano kodu RM.

InfoTAB: API dodaje prawdziwe klucze llama_radeon, llama_rtx, open_webui; test kontraktu i odczyt na żywo PASS. Zachowano trzy historyczne klucze dla dotychczas wgranego firmware. Lokalna gałąź InfoTAB fix/native-runtimes-status-20261208: zmiana listy 13 pozycji, build/OTA/merge NOT RUN.

P5.5: aktywny Stage K K3 nie obejmuje nowych plików profili/unitów, a oddzielny szyfrowany backup nie zawiera direct-v2.env i native-api-key. Potrzebne minimalne rozszerzenie dotychczasowych allowlist i testów; nie kopiować sekretów do nieszyfrowanego backupu. Nowy daily/weekly/restore NOT RUN.

## P5.5 — Stage K, aktualizacja wdrożona

Lokalne próby P5.4 7/7 PASS; wcześniejszy błąd nazwy fixture zachowany, poprawiony test PASS. Bez zewnętrznego transportu. K3 config: 12 wymaganych nowych niesekretnych plików, razem 26 obecnie dostępnych. K3 secrets: direct-v2.env i native-api-key (root:root 0600) tylko w szyfrowanym age bundle schema 3; manifest generowany z tej samej listy co tar. Weryfikacja historycznych schema 1/2 zachowana. Skrypt manualny akceptuje rzeczywisty autofs + CIFS po walidacji markera; recipient policy bez zmian. Regresje 7/7 PASS i historyczny rzeczywisty bundle schema 2 offline PASS. Kod aktywnego Stage K i gałęzi P5 zgodny. Daily/weekly i restore uruchomione przez istniejące unity, wynik OPEN. Pakiet manualnego szyfrowanego backupu przygotowany i zweryfikowany; wykonanie operatora root NOT RUN. Automatyzacja sekretów pozostaje DEFERRED jak wcześniej; fizyczny decrypt YubiKey NOT RUN.

### P5.5 — dowody i korekta recovery

Daily 20261208T161800Z: PASS, 26 plików, 12/12 nowych native config, SHA-256 zgodne z produkcją, bez plaintext sekretów. Weekly pierwszy backup i native config 12/12 PASS. Restore_knowledge FAIL (evidence 20261208T161848Z-20261208T162000Z-1547379): odczyt READ ONLY odtworzonego DB potwierdził 1 failed / 128 pending, HTTP 400 unsupported model or request controls. Izolowany PostgreSQL zatrzymany po odczycie. Przyczyna: stary restore_validate używał historycznego klienta /api/embed z keep_alive i domyślnego modelu sprzed DIRECT-V2. Minimalna korekta w aktywnym checkout i gałęzi P5: restore_runtime wybiera zainstalowany kod DIRECT-V2 i zatwierdzony Qwen4 Radeon, sprawdza model registry, zachowuje izolowane endpointy DB/Qdrant i legacy fallback tylko bez instalacji native. Nie zmieniano RM ani modeli. Regresje 10/10 PASS. SHA-256 skorygowanego restore_validate.py 430a913d1361b493f953422229b4eece13e36b6549ef81d6b54780de1587dfd3. Istniejący retry weekly, NRestarts=1, rozpoczęty 17:25:51 CET, backup ponownie PASS; pełny restore wymaga odbioru.

Szyfrowany manualny zestaw GlobalNAS 20261208T162015Z: 8 źródeł, native sekrety 2/2, schema 3, age + istniejący recipient YubiKey, hash oraz niezależny offline verifier PASS. Bez plaintext archive; physical decrypt NOT RUN; automatyzacja sekretów pozostaje DEFERRED.

### P5.5 — druga korekta, BGE acceptance

Próby restore 20261208T162551Z oraz 20261208T163614Z FAIL po reindeksacji, na istniejącej bramce akceptacji BGE; backup weekly PASS, monitor FAIL. Produkcyjny Gateway i Bridge mają efektywną flagę true. Korekta wyłącznie Stage K: jawna propagacja jednej niesekretnej flagi z aktywnego Gateway, walidacja PID/monotonicznego czasu startu/UID, brak automatycznego true i brak odczytu root-only pliku przez skrypt. Missing/false/duplicate/restart FAIL. SHA-256 restore_validate.py fac61e87156e1fbecc17252ce9a91a812b54dd77d3d65fac49ef4d63fc2bf6b5. Testy 15/15 PASS w obu checkoutach; live propagation PASS. Obecny proces Gateway działa jako ten sam UID; jeżeli dostęp do /proc środowiska będzie niedostępny, restore pozostanie fail-closed. Bez zmian systemd, harmonogramu, Gateway i RM. Reset wyczerpanego failed state weekly i ponowne uruchomienie istniejącej usługi 18:39 CET. Pełny wynik recovery i monitor po korekcie jeszcze OPEN.

### P5.5 PASS — końcowy odbiór Stage K

Weekly 20261208T173913Z, config 20261208T173932Z, zakończony 18:45:52 CET (399.593 s). Knowledge/ERS restore PASS: 12283 punkty, odtworzony indeks, produkcyjny Qdrant bez zmian, RAG Qwen4 Radeon, jedna próba, claim/citation 1/1. Domain restore PASS: ERS 114 plików, Hermes 394, SQLite 5/5, PlatformConfig 26. Adapter restore 2/2 PASS. Niezależnie zweryfikowano manifest, archiwum i SHA-256 12/12 native configs, brak sekretów plaintext. Szyfrowany manualny backup 20261208T162015Z PASS (schema 3, 8 źródeł, 2/2 native secrets). Monitor PASS bez issues po odświeżeniu; cleanup historycznej kwarantanny nadal DEFERRED, fizyczny decrypt NOT RUN. Produkcja RUNNING, Gateway OK, bez recovery. Raport P5.5-FINAL-ACCEPTANCE.json SHA-256 fc26846440c49791490a6af3b66419d7062c2bb360fd69df5c9e0c4e41eae982. Pierwotne FAIL zachowane. P5.6 OPEN; nie wykonano merge.
