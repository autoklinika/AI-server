# Context Gauge / Work Status V1 (WebUI Only), V10
Źródła i testy odpowiadają produkcji odebranej 15.12.2026. Pełny [odbiór, ograniczenia i rollback](../../../docs/open-webui-native-v1/WORK-STATUS-V1.md).

`prepare.py` odtwarza wersjonowaną nakładkę ze stock Open WebUI 0.13.5 i istniejącego rejestru modeli. Przed uruchomieniem porównaj SHA stock z protokołem odbioru. Buduj w nowym katalogu, w którym nie istnieje jeszcze `frontend`, wyłącznie po potwierdzeniu RM IDLE; nie nadpisuj aktywnego frontendu. `gauge.js` i `gauge.html` są zapisanymi wynikami generatora V10 (takimi jak V9); `work-status.js` jest źródłem faz. Testy nie wymagają GPU ani stock frontendu:

    node --check gauge.js
    node --check work-status.js
    node test-gauge.cjs
    node test-work-status.cjs

Po przebudowie sprawdź także syntax i SHA pełnego wynikowego chunk/index według protokołu. Nie uruchamiaj automatycznie instalacji z repo. Aktualny aktywny katalog staging V10 nie jest objęty dotychczasowym zakresem Stage K (WS.BACKUP OPEN).
