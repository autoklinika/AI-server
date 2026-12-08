# P4 — stabilność i recovery

2026-12-08. Operator zatwierdził P4 po funkcjonalnym odbiorze P3.4.
Bez zmian kodu wykonawczego: kandydat 27/27 zgodny z P3.4,
SHA-256 09ff38da8e3d72021432bdf97845ab20f987fa5dad34691d6a3970f21a8de5ce.
Produkcja PAUSED, rzeczywiste UPS i obserwator GPU bez zmian.

## P4.1 — CPU/mock PASS

382/382 istniejących i dwóch uzupełniających testów (0 skipped, exit 0).
Istniejące próby timeout, cancel, trwałość fence po restarcie, błędny
binding, trzeci zasób i recovery zostały powtórzone bez zmian RM.
Instalowany koordynator UPS zgodny AST z szablonem poza lokalną konfiguracją.
Selftest koordynatora 5/5 PASS; dodatkowe dwa testy z jego rzeczywistym
classify/set_gate i faktycznym kodem RM, symulowanym natywnym I/O oraz
znacznikiem wyłącznie w katalogu pytest: dwa zadania aktywne, brak nowych
przydziałów obu GPU, poprawne zakończenie i powrót po OL. Nie dotykano
produkcyjnego znacznika zasilania ani mechanizmu poweroff.

## P4.2 — sprzętowy odbiór READY / NOT RUN

Dwie rundy wcześniej odebranego testu inferencji, łącznie sześć par
równoległych generacji, przejścia Qwen4/BGE, warm residency i SSE cancel.
Uzupełniająca próba faktycznych klientów Hermes/Telegram i Open WebUI
jednocześnie (syntetyczne prompty, zainstalowana ASGI aplikacja i jednorazowe
dane, bez zewnętrznego transportu). Dowód rzeczywistego nakładania GPU
i przypisania aktywnych zadań RM. Kontrolowane zatrzymanie Gateway z warm RTX,
puste cgroups, brak właścicieli GPU, nowa generacja obu routerów, Gateway
i RADIO, health/IDLE i ponowna równoczesna zimna inferencja.

Zachowujemy wcześniejsze progi, ochronę pamięci, UPS, snapshot/rollback,
oryginalne profile i native executable. Próg przeglądu stabilności:
mediana sześciu par co najmniej 80% median P3.4 (18,88/87,12 tok/s).
To kryterium testu, nie ograniczenie runtime. Żadnego automatycznego
wznowienia produkcji. Nie wymuszać fizycznego wypięcia eGPU, zaniku
zasilania, crash sterownika ani resetu GPU. Trzecia karta fizycznie
niedostępna; testy awarii są CPU/mock, nie testem sprzętowego poweroff.
P5 i trwałe wdrożenie wymagają osobnej decyzji.

## Końcowy wynik

[P4-ACCEPTANCE.md](P4-ACCEPTANCE.md) — PASS, wszystkie uzgodnione
próby P4 ukończone. Historyczne READY/NOT RUN powyżej nie jest stanem
bieżącym. P5 wymaga osobnego zatwierdzenia.
