# P4 — odbiór stabilności i recovery

2026-12-08. **PASS w uzgodnionym zakresie prób.**
Kandydat bez zmiany kodu wykonawczego po P3.4:
09ff38da8e3d72021432bdf97845ab20f987fa5dad34691d6a3970f21a8de5ce.
Produkcja PAUSED, bez commita/push/merge i bez P5.

## Dowody

- P4.1: 382/382 CPU/mock PASS (w tym dwie próby rzeczywistego kodu
  koordynatora i RM przy symulowanym I/O i tymczasowym markerze).
  Selftest koordynatora UPS 5/5 PASS.
- Dwie niezależne ukończone rundy stabilności: 6/6 par równoległych.
  Mediany Radeon/RTX 18,91/87,19 tok/s względem P3.4 18,88/87,12.
  Warm RTX, przełączanie Qwen4/BGE, powtórzenie embeddingów i SSE cancel PASS.
- Hermes/Telegram middleware + SDK oraz zainstalowana ASGI aplikacja
  Open WebUI: po 512 tokenów, 5,988 s nakładania zapytań,
  20 pomiarów fizycznej pracy obu GPU i 7 pomiarów obu aktywnych zadań RM.
  Bez zewnętrznego transportu, dane WebUI jednorazowe.
- Kontrolowany restart Gateway, RADIO i obu routerów: warm shutdown
  2,462 s, puste cgroups, potwierdzona własność, nowe PID wszystkich
  czterech usług. Po restarcie zimna para: load overlap 5,864 s,
  6 próbek RM, generacja 18,84/81,36 tok/s.
- 27 czystych wyjść dzieci odnotowanych w przypiętych raportach P4,
  dodatkowe końcowe wyjście RTX w journalu również z kodem 0.
  Zero nowych wpisów awarii GPU/kernel w sprawdzonym oknie końcowym.
- Końcowa próba: min. dostępne RAM 23,821 GiB, swap delta 0 MiB,
  PSI full avg10 0,18%, OOM=0, błędy telemetryczne 0.
- Cleanup PASS, baza 155/155, kandydat 27/27, obie karty idle,
  tymczasowe unity usunięte, brak aktywnych blokad GPU recovery.
  UPS aktywny; zapisane statusy Stage K 4/4 PASS (nie nowy backup).

## Historia i granice odbioru

Dwie próby przerwane przez operatora/utratę sesji SSH miały cleanup PASS;
każda zawierała jedną ukończoną rundę. Zachowano oryginalne raporty.
Trzecia próba nie potwierdziła fizycznej równoległości klientów, ponieważ
RTX rozpoczął generację podczas ładowania Radeona. Oba zapytania HTTP 200.
Poprawiono wyłącznie warunek synchronizacji jednorazowego testu: czekać
na stan aktywny i załadowany model. Oryginalne FAIL zachowano, bez
obniżania kryteriów nakładania GPU. Czwarta próba PASS.
Odbiór P4 jest kumulatywny, nie pojedynczą nieprzerwaną kampanią.
Fizyczne wypięcie eGPU, zanik zasilania, wymuszony crash GPU i trzecia
karta NOT RUN; związane kontrakty sprawdzano CPU/mock. Nie oznaczać ich
jako fizyczny PASS. Nie testowano zewnętrznych klientów po trwałym
włączeniu produkcji. P5: kontrolowane wdrożenie, uruchomienie usług,
odbiór statusu, rzeczywistych klientów i nowy backup Stage K po decyzji
operatora. Bez automatycznego wznowienia.
