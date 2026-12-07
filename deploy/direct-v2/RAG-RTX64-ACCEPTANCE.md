# DIRECT-V2 — odbiór RAG / RTX 64k
Data: 2026-12-07. Aktualizacja snapshotu po wdrożeniu i potwierdzonym teście operatora.

## Zakres zmian wdrożonych przed synchronizacją
- Qwen4 IQ2_XS na RTX: 65 536 tokenów; 42/42 warstwy na GPU, około 13 456 MiB VRAM zajęte i 2 486 MiB wolne w krótkim teście. Context Shift wyłączony, wagi i kwantyzacja bez zmian. Zachowane dotychczasowe ID publiczne i natywne z historyczną końcówką 32k.
- Open WebUI: trwała konfiguracja paczek embeddingów 8 i maksymalnie jednego równoległego żądania. Pozostałe wybrane ustawienia w `integrations/open-webui/rag-config.example.json`. To referencja niesekretnych kluczy, nie plik do bezpośredniego importu do bazy. Ustawienia należy zastosować w istniejącym kliencie zgodnie z jego wersją i zweryfikować jako efektywne.
- Nakładka wskaźnika kontekstu v2: 64k dla RTX i Radeona, nadal wyłącznie warstwa prezentacji. Weryfikacja przypiętego buildu oraz test logiki.
- Warm Residency: istniejący RM zachowuje jeden rezydentny model z listy DIRECT-QWEN4-RTX-32K, DIRECT-BGE. Embeddingi zachowują model tylko po poprawnej terminalnej odpowiedzi i potwierdzeniu native slot idle oraz tożsamości procesu. Zmiana modelu nadal wymaga potwierdzonego unload poprzednika. Niepewność, awaria, UPS i przekazanie Vision pozostają pod istniejącą kontrolą RM. Nie ma nowego właściciela GPU ani dodatkowego schedulera.
- Kolejka RM 128, globalnie jeden slot, router `--models-max 1`. Multi-GPU V1 nie jest jeszcze wdrożone.

## Pomiary fizyczne wykonane przed synchronizacją
| Test | Wynik |
|---|---|
| Qwen4 RTX 64k, krótka odpowiedź | 47,8 tokenów/s w tym przebiegu |
| BGE, 8 fragmentów kontrolnych, cold | 1,131 s |
| BGE, 4 kolejne paczki kontrolne, mediana warm | 0,113 s; około 71 embeddingów/s |
| BGE, wcześniejszy porównywalny pomiar bez warm | 1,9 s/paczka |
| Pięć kolejnych paczek | Jedno ładowanie; poprawne wektory 1024 wymiarów, zgodność w tolerancji 1e-4 |
| Przełączenie BGE → Qwen4 RTX → BGE | HTTP 200, potwierdzona kolejność load/unload |
| Kontrolowane zatrzymanie Gateway z warm BGE | Zwolnienie zasobu, restart bez recovery |
| PDF, 35 MB, 768 fragmentów | 96/96 odpowiedzi HTTP 200, 768/768 wektorów zapisanych, 0 nowych load BGE (model był już rezydentny) |
| PDF, ekstrakcja / embeddingi / całość | Około 72 s / 17,6 s / 90 s |
| Wcześniejszy pełny przebieg tego samego PDF | Około 348 s; nowy przebieg krótszy o około 74% |
| Odpowiedź na dokument | Operator potwierdził prawidłowe działanie |

Wyniki odnoszą się do konkretnego przebiegu; nie są gwarancją wydajności dla innych dokumentów. Nie publikujemy dokumentu, jego tekstu, promptów, wektorów, identyfikatorów plików ani surowych logów.

## Testy źródłowe i granice odbioru
- 23/23 testów Warm Residency (6 nowych przypadków BGE), w tym mocki awarii HTTP, niepoprawnego wyniku, braku dowodu slot idle, UPS i przekazania Vision.
- Cała aktywna kolekcja: 1101 passed, 9 skipped, 27 subtests passed; 11 ostrzeżeń deprecacji. Pominięcia opcjonalnego loadera torch/safetensors bez zmian.
- Weryfikator snapshotu: 216 plików, 155 aktywnych źródeł i 7 profili. Porównanie całego aktywnego drzewa źródeł z produkcją nie wykazało różnic.
- Test logiki JavaScript wskaźnika kontekstu: PASS.
- Synchronizacja repo nie restartuje usług. Nie jest nowym odbiorem fizycznego UPS ani Vision, testem instalacji od zera lub zakończeniem P0 Multi-GPU. Dotychczasowy snapshot z PR #203 pozostaje w historii Git.

## Odtworzenie
Używać aktualnego rejestru, presetów i szablonów wdrożenia po lokalnym sprawdzeniu ścieżek, uprawnień, przypisania urządzeń, credential, warunków bezpiecznego zatrzymania i rollback. Nie kopiować prywatnej bazy Open WebUI. Nakładkę v2 zbudować z przypiętego upstream i wdrożyć wyłącznie po weryfikacji. Nie zmieniać publicznych ID modeli tylko ze względu na historyczną nazwę.
