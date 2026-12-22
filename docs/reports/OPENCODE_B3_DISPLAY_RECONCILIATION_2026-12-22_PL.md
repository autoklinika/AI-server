# Open WebUI / OpenCode — rozliczenie części interfejsowej

22.12.2026 · kandydat do przeglądu, nie deployment

## Dowody odczytowe

- W repozytorium main znajdują się wcześniejsze komponenty Context Gauge i Work Status V10. W zachowanych materiałach hosta istnieją kolejne wersje interfejsu i integracji, w tym V4.2 B3.
- Usługa OpenCode w chwili odczytu była active/running. Nie jest to dowód poprawnego wykonania zlecenia ani dostępności narzędzi w danym profilu.
- Zweryfikowano limity modeli 98 304 i 524 288 tokenów w rejestrze runtime oraz zgodność przypiętego oryginalnego chunka WebUI. Zidentyfikowano zachowany kod V15 dla głównego licznika kontekstu. Work Status różnił się jedynie końcową pustą linią, więc nie zmieniono jego implementacji.
- Zachowane materiały B3 zawierają różne generacje kodu, w tym skrypty aktywacji i warianty Bridge. Nie dowodzą, który wariant backendu jest aktualnie zatwierdzonym wdrożeniem.

## Synchronizacja w tym PR

Główny licznik: RTX 96K, Radeon 512K; dodatkowy istniejący profil testowy; odróżnienie poprawnego ostatniego pomiaru od szacunku. Zaktualizowano testy i przygotowano spójnego kandydata generatora interfejsu, który zachowuje kontrolę przypiętego źródła i używa wersjonowanego pliku JS. Nie dodano usługi, backendu ani instrukcji aktywacji. Uzupełnienie: drugi pasek RTX jest teraz osobnym wersjonowanym komponentem display-only; generator kandydata obejmuje oba liczniki. Nie wykonano generatora na hoście.

## Weryfikacja

Na tymczasowej kopii statycznych komponentów: NODE syntax PASS, pierwotna kontrola Context Gauge PASS, 18/18 Work Status PASS i 10/10 historycznych kontroli pomiaru PASS. Następnie dokładny kandydat PR: AST generatora PASS, składnia JS PASS, testy licznika i pomiaru PASS, Work Status 18/18 PASS. Katalog tymczasowy został usunięty. Nie testowano zbudowanego overlay ani czynnego WebUI.

## Pozostałe źródła

Kod backendu integracji OpenCode/B3, prywatne ustawienia profili, dane zadań, autostop i narzędzia wykonawcze pozostają HOLD do rozdzielenia zatwierdzonych i eksperymentalnych wersji. Nie przeniesiono surowych danych z hosta. PR obejmuje wyłącznie display-only; nie jest synchronizacją całego backendu.

## Uzupełnienie — drugi pasek RTX

Źródło archiwalnego komponentu display-only jest identyczne bajtowo z kodem osadzonym w zachowanym pakiecie V15. Dodano ten komponent wraz z jego syntetycznym testem i włączono test w istniejącym CI. Na dokładnym kandydacie: AST generatora PASS, składnia JS PASS, test głównego licznika i pomiarów PASS, Work Status 18/18 PASS, test stanu, tokenów i cleanup drugiego paska PASS (komunikacja zastąpiona atrapą; bez połączenia z backendem). Nie wykonywano generatora ani instalacji. Zainstalowany moduł B3 ma poprawną składnię, ale nie jest identyczny z zachowaną wersją V2. Sam brak zgodności SHA nie potwierdza prawidłowej wersji wykonawczej. Bez publikowania mechanizmów wykonania, danych zadań ani prywatnych konfiguracji.

## Uzupełnienie kwalifikacji modułu B3 — 22.12.2026

Odczyt statyczny: zainstalowana kopia modułu B3 ma 7297 B, archiwalna kopia V2 — 6719 B. Obie parsują się poprawnie. Porównanie AST bez atrybutów położenia: **9 z 10 definicji identycznych**, jedna różni się w generowaniu ograniczonego wyjścia; pozafunkcyjne AST identyczne. Funkcja telemetrii RTX identyczna. Osiem zachowanych osobnych wariantów Bridge nie są tym samym modułem i nie należy traktować ich haszy jako dowodu wersji wykonawczej. Każdy zachowany plik źródłowy przechodzi parsowanie AST.

Test syntetyczny wyłącznie funkcji ograniczania rozmiaru tekstu (bez importu modułu wykonawczego): puste, krótkie ASCII i Unicode, długie pojedyncze i wielowierszowe wejście, długi Unicode, ogólny JSON oraz niepoprawny JSON. Operacje plikowe zastąpiono atrapami, zero rzeczywistych zapisów. Wynik archiwalny 8/8 PASS, zainstalowany 8/8 PASS; zgodne rezultaty dla tych fixtures. Test nie obejmuje specyficznych przypadków danych zadań, uprawnień, przesyłania artefaktów, uruchamiania/anulowania wykonawcy ani aktywnego profilu WebUI.

**Odbiór:** komponent drugiego paska i jego regresja w PR są zakwalifikowane jako display-only. Zainstalowany moduł ma potwierdzoną zgodność 9/10 definicji i przechodzi podstawowy test zmienionego pomocnika. Backend wykonawczy pozostaje HOLD do jednoznacznego zatwierdzenia pochodzenia i niezależnej kwalifikacji całości; nie publikowano prywatnych konfiguracji ani implementacji wykonania. Nie uruchomiono agentów, narzędzi wykonawczych, zadań ani rzeczywistej analizy firmware. Stan usługi po odczycie active, bez restartu.
