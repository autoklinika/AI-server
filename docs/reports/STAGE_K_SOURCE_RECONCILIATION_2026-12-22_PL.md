# Stage K — kwalifikacja różnic po testach grudniowych

22.12.2026 · stan odczytowy · baza main 80725773

## Wynik

Porównanie Git blob: 14 z 20 zmienionych lokalnie plików jest już identycznych z main. Pozostałe 6 porównano z bieżącą bazą oraz historycznymi kopiami. Pięć plików Python przeszło statyczne parsowanie AST; nie wykonywano ich kodu. Nie jest to dowód poprawnego backupu lub odtworzenia.

| Plik | Różnica względem main | Decyzja |
|---|---:|---|
| README.md | +3 / -155 | HOLD — starsza dokumentacja, nie zastępować aktualnej |
| k5_monitor.py | +10 / -2 | HOLD — rozdzielić zmiany trybu testowego od produkcyjnego |
| k5_run.py | +25 / -4 | HOLD — rozdzielić zmiany trybu testowego od produkcyjnego |
| restore_validate.py | +17 / -1 | HOLD — wymaga kwalifikacji regresji odtworzenia |
| ai_mode.py | +91 / -0 | ARCHIVE/HOLD — zgodny bajtowo z zachowaną biblioteką LAB; nie promować automatycznie |
| k3_openwebui.py | +40 / -10 | HOLD — zmiany integracji WebUI wymagają odrębnego odbioru |

Odczyt metadanych usług wykazał, że lokalne źródła są wykorzystywane przez istniejący mechanizm Stage K. Z tego względu nawet zmiana gałęzi roboczej mogłaby zmienić runtime; pozostawiono bieżący checkout bez zmian. Metadane timerów potwierdzają ich obecność, nie pomiar ukończenia backupów.

## Decyzja

Nie synchronizować całego drzewa ani nie przywracać plików przez checkout, clean lub reset. Przechować istniejące różnice lokalnie; źródła wymagają osobnego przeglądu w odizolowanej kopii oraz syntetycznych testów regresji. Przypisać każdą zmianę do faktycznie odebranego zachowania, zanim pojawi się PR kodowy. Nie publikować konfiguracji prywatnej, danych backupu ani skryptów aktywujących tryb LAB. Dokumentacyjny PR nie zmienia działania Stage K i nie stanowi akceptacji wariantu LAB.
