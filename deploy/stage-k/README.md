# Stage K — Backup / Disaster Recovery / Recovery Validation

Stage K ma zapewnić odtworzenie danych produkcyjnych AI Platform po utracie AI Servera.
Priorytetem jest Knowledge Service, ale backup PostgreSQL obejmuje całą bazę `ai_bridge`,
w tym trwałą historię WVC.

## Niezmienny kontrakt

Źródło prawdy Knowledge Service to:
`PostgreSQL + canonical immutable object store`.

Qdrant pozostaje wyłącznie odbudowywalną projekcją. Snapshot Qdrant może kiedyś
przyspieszać recovery, ale nie może być wymagany do DR.

Aktywny runtime Stage J pozostaje nietknięty:
`/opt/ai-platform/releases/stage-j-3b456a56343a`.

## Gate'y

- K0 — inventory/recovery baseline i klasyfikacja danych.
- K1 — fail-closed transport na dedykowany udział NAS.
- K2 — spójny backup PostgreSQL + canonical objects + manifest + integrity.
- K3 — recovery config oraz szyfrowany bundle sekretów.
- K4 — izolowany realny restore, reindex od zera i Search/RAG/source opening.
- K5 — scheduling, retencja, monitoring, production acceptance i runbook.

## K2 — recovery set

`backup.py` tworzy spójny backup o wspólnym `backup_id`. Dla produkcyjnego targetu
wymaga network filesystem oraz markera `.ai-platform-backup-target.json`. Lokalny
target jest dozwolony tylko z `--allow-local` i nigdy nie jest dowodem DR.

Jedna fizyczna kopia PostgreSQL trafia do `_Shared/PostgreSQL/ai_bridge/`. Knowledge
i WVC publikują osobne manifesty wskazujące ten sam snapshot DB. Canonical objects
trafiają do przyrostowego, content-addressed poolu `Knowledge/canonical-objects/`;
już istniejące obiekty są weryfikowane i używane ponownie zamiast ponownego kopiowania.
Manifest, jego checksum i marker `COMPLETE` są publikowane dopiero po weryfikacji.
Backup używa eksportowanego snapshotu `REPEATABLE READ READ ONLY`.

## Verification

`verify_backup.py` fail-closed sprawdza `COMPLETE`, checksum manifestu, integralność
dumpu przez `pg_restore -l`, rozmiar i SHA-256 każdego canonical object oraz
zgodność liczby i sumy bajtów obiektów.

## K4 — restore validation

`restore_validate.py` nie modyfikuje produkcji. Tworzy pusty izolowany PostgreSQL,
odtwarza canonical object store, uruchamia świeży pusty Qdrant, wykonuje pełny
reindex, Knowledge Search, RAG z claim-level citations i source opening z kontrolą SHA-256.
Production Qdrant jest obserwowany przed/po teście i nie może ulec zmianie.

## K1 — aktualny blocker

Docelowy NAS to `GlobalNAS` / `globalnas.local` (`192.168.1.79`).
SMB 445/139 odpowiada. Na AI Serverze nie ma jeszcze mountu NAS ani `cifs-utils`.
Anonimowa sesja SMB jest możliwa, ale enumeracja udziałów jest zabroniona przez NAS,
dlatego nazwa udziału i credentials muszą pochodzić z rzeczywistej konfiguracji.

Na wybranym udziale powstaje root `AI_Platform/`, a backupy są rozdzielane według
źródeł: `Knowledge/`, `WVC/`, `ERS/`, `Hermes/`, `Platform/`, `CRT/`.
Wspólna baza `ai_bridge` jest przechowywana tylko raz w
`AI_Platform/_Shared/PostgreSQL/ai_bridge/`; manifesty domen wskazują właściwy
snapshot DB.

System backupu Stage K nie używa GitHub jako elementu DR.
Lokalne recovery sety w `/srv/ai-data/backups/stage-k` są wyłącznie walidacją.

## Secrets

Zwykły recovery set ma `secrets_included=false`. Sekrety nie mogą trafiać do
manifestu, logów ani repo. K3 użyje osobnego zaszyfrowanego recovery bundle;
klucz deszyfrujący musi być przechowywany poza AI Serverem i poza NAS.

## K1/K2/K4 — NAS acceptance

2026-09-24 pierwszy rzeczywisty recovery set na `//globalnas.local/AI_Platform` przeszedł offline verification i pełny izolowany restore Knowledge. Backup `20260924T152707Z` odbudował pusty PostgreSQL i pusty Qdrant do 566 punktów oraz przeszedł Search/RAG/citations/source opening bez snapshotu produkcyjnego Qdranta.

Evidence: `docs/reports/AI_PLATFORM_STAGE_K_NAS_RECOVERY_ACCEPTANCE_2026-09-24_PL.md`.

K1 = PASS, K2 Knowledge/WVC = PASS, K4 Knowledge = PASS. Stage K pozostaje otwarty dla K3 i K5.

## K3 — ERS / Hermes / Platform config / secrets

`k3_domains.py` tworzy osobne backupy domenowe pod `AI_Platform/ERS/`, `AI_Platform/Hermes/` i `AI_Platform/Platform/config/`. ERS jest snapshotem lokalnych danych bez `.git`; GitHub nie jest elementem backupu. Hermes SQLite jest kopiowany przez SQLite Backup API do lokalnego frozen DB, weryfikowany `quick_check`/SHA-256 i dopiero wtedy publikowany na GlobalNAS.

`k3_secrets_backup.sh` tworzy osobny encrypted bundle `age` pod `AI_Platform/Platform/secrets/`. Plaintext nie jest zapisywany na NAS ani do pliku tymczasowego. Nowe bundle są szyfrowane do zaakceptowanych recipientów `age-plugin-yubikey`; prywatny klucz PIV pozostaje sprzętowo w YubiKey, a do automatycznego szyfrowania potrzebny jest wyłącznie publiczny recipient. Polityka recipientów jest fail-closed i obsługuje wiele YubiKeyów.

`k3_secrets_verify.py` weryfikuje manifest, SHA-256, nagłówek `age`, listę źródeł i recipientów oraz brak nieoczekiwanych plików w secrets set. Zachowana jest kompatybilność weryfikacji z historycznymi bundle `ssh-ed25519`. Prywatny materiał recovery nie jest zapisywany na AI Serverze ani GlobalNAS.

Runbook: `docs/runbooks/AI_PLATFORM_STAGE_K_SECRETS_RECOVERY_PL.md`.

## K3 acceptance

Finalny K3 recovery set `20260924T165315Z` na GlobalNAS przeszedł weryfikację ERS/Hermes/Platform config oraz izolowany restore. ERS: 65 plików; Hermes: 367 plików + 5 spójnych SQLite; Platform config: 16 plików.

Encrypted secrets bundle `20260924T164644Z` przeszedł offline verification. Nie zawiera plaintext secrets, a private recovery key nie znajduje się na AI Serverze ani GlobalNAS.

K3 data/config = PASS. K3 encrypted secrets backup = PASS. Rzeczywisty external-key decrypt drill pozostaje elementem K5.

## K5 — scheduling / retention / monitoring

Stage K uruchamia jeden planowy cykl o **01:30 UTC** każdego dnia.
W Polsce jest to 02:30 zimą i 03:30 latem.

- Od poniedziałku do soboty `daily` tworzy kopię i weryfikuje jej integralność.
- W niedzielę `weekly` dodatkowo sprawdza odtworzenie Knowledge, ERS, Hermes,
  jawnej konfiguracji platformy i aktywnych adapterów LLM w izolacji.
  Dla zaszyfrowanego pakietu WebUI sprawdza integralność szyfrogramu.
  Odtworzenie z kluczem zewnętrznym wymaga osobnej próby.

Oba timery definiują godzinę w UTC. Przy migracji sprawdź, czy lokalne
nadpisanie `dst-safe-hour.conf` nie zmienia niedzielnego terminu.
[Procedura kontroli harmonogramu i RPO](../../docs/runbooks/AI_PLATFORM_STAGE_K_DR_RUNBOOK_PL.md#3-automatyczny-harmonogram).

### Backup aktywnych adapterów LLM

`k4_adapters.py` zabezpiecza wyłącznie adaptery faktycznie dopuszczone do runtime.
Markerem wdrożenia jest `runtime-adapters/<name>/current.gguf`; taki adapter musi mieć
sparowany `adapters/<name>/current`. Brak pary kończy backup fail-closed. Dzięki temu
checkpointy treningowe, odrzucone eksperymenty i adaptery bez aktywnego runtime nie
trafiają automatycznie do DR.

Dla każdego aktywnego adaptera backup obejmuje:
- finalny source LoRA (`adapter_model.safetensors`, config i pliki metadanych z finalnego katalogu);
- dokładnie GGUF wskazywany przez `current.gguf`;
- metadata runtime/Modelfile;
- SHA-256, rozmiary, manifest plików oraz wskazanie wybranego immutable source/runtime.

Katalogi `checkpoint-*` nie są kopiowane. Snapshoty trafiają do
`AI_Platform/Adapters/snapshots/<tier>/<backup_id>/`, a manifesty do
`AI_Platform/Adapters/manifests/<tier>/<backup_id>/`. Daily wykonuje backup + verify;
weekly dodatkowo odtwarza source LoRA i GGUF do izolowanego evidence directory bez
modyfikowania produkcji.

Retencja: 30 daily + 12 weekly również dla adapterów. Zestawy `manual` i encrypted secrets nie są usuwane automatycznie. Canonical object pool pozostaje append-only; automatyczny GC jest celowo wyłączony, żeby retencja nie mogła usunąć obiektu potrzebnego do recovery.

`k5_run.py` zapisuje stan do `/srv/ai-data/platform/backup-status/stage-k/{daily,weekly}.json`. `k5_monitor.py` działa co godzinę, kontroluje mount/marker GlobalNAS, świeżość backupu, świeżość weekly restore i wolne miejsce. Telegram alarm jest wysyłany tylko przy zmianie stanu na FAIL oraz jednokrotnie po recovery.

Checkpointy `{daily,weekly}-backup.json` zapisują PASS dopiero po weryfikacji wszystkich domen, a `weekly-restore.json` po wszystkich izolowanych testach odtworzenia. `{daily,weekly}-retention.json` rejestrują wynik retencji. Awaria późniejszej fazy nie kasuje prawdziwego dowodu wcześniejszego PASS; monitor pokazuje oddzielne fazy i błąd ostatniego cyklu.

Qdrant odtworzeniowy działa z UID/GID użytkownika uruchamiającego walidację, z katalogiem snapshotów wewnątrz odizolowanego storage. Retencja sprawdza uprawnienia przed usunięciem evidence. Tylko przeterminowane, kompletne evidence z rozpoznanym starym Qdrant storage należącym do root może zostać atomowo przeniesione do `/srv/ai-data/backups/stage-k/retention-quarantine`; żadna jego zawartość nie jest kasowana. Pole `physical_cleanup=DEFERRED` i monitor `retention=DEFERRED_CLEANUP` dokumentują potrzebę sprzątania administracyjnego. Inne nieoczekiwane błędy uprawnień pozostają fail-closed. Zasady retencji NAS (30 daily, 12 weekly, manual/secrets bez zmian) pozostają bez zmian.

Backup stanu WVC CM5 (lokalny skrypt `~/.local/share/wvc-cm5-stagek/backup_cm5.py`) jest niezależny od cyklu Stage K: daily pon.–sob. 12:00 w godzinach działania CM5, weekly niedziela 04:30 z ostatniego zweryfikowanego daily; weryfikacja świeżości uwzględnia niedziele i polskie święta ustawowe. Pierwsze uruchomienie wymaga potwierdzenia po powrocie CM5 online. Monitor pozostaje godzinowy. Kopie konfiguracji sprzed naprawy 2026-11-29 znajdują się w `/srv/ai-data/staging/stage-k-repair-20261129`.


Timery są user-systemd użytkownika `harrypotter`; host ma `Linger=yes`, więc nie wymagają otwartego terminala ani aktywnej sesji. Instalacja: `install_k5_user_services.sh`; rollback scheduler/monitoringu: `uninstall_k5_user_services.sh` — bez usuwania backupów, evidence i statusów.

Automatyzacja secrets pozostaje `DEFERRED` do decyzji o docelowym recovery key i nie blokuje backupów danych K5.

## Stage K production completion

2026-09-24 Stage K przeszedł finalny production gate. Daily i weekly user-systemd services uruchomione z `main` zakończyły się `Result=success`; weekly wykonał pełny Knowledge restore i K3 domain restore. Hourly monitor jest aktywny, wszystkie trzy timery są enabled, a monitor raportuje `status=PASS`.

Raport: `docs/reports/AI_PLATFORM_STAGE_K_PRODUCTION_ACCEPTANCE_2026-09-24_PL.md`.

**Stage K = PRODUCTION COMPLETE dla backup/DR data plane.** Docelowy recovery-key lifecycle pozostaje świadomie odroczonym hardeningiem.


## L1.5 — ERS Case Store DR extension

Stage K obsługuje aktywny ERS Case Store bez tworzenia drugiego dumpu PostgreSQL.
Gdy schema produkcyjna zawiera `ers_cases`, `backup.py` automatycznie dodaje:

- pełne row counts wszystkich tabel `ers_*` do wspólnego snapshotu PostgreSQL;
- manifest `ERSCaseStore` pod
  `AI_Platform/ERS/case-store/manifests/<tier>/<backup_id>/`;
- dokładny object-set wszystkich `ers_artifact_versions` o
  `availability=available`;
- case boundaries: UUID, `row_version`, liczba eventów oraz min/max `event_seq`;
- availability counts dla artifact versions.

Obiekty ERS są kopiowane do append-only DR poolu:
`AI_Platform/ERS/object-store/sha256/<2>/<sha256>`.
Jest to projekcja DR wspólnego lokalnego ObjectStore; PostgreSQL + lokalny shared
ObjectStore pozostają źródłem prawdy.

Przed migracją produkcji do schema `0004` mechanizm jest kompatybilny wstecz:
`ers_set=null`, a dotychczasowy Knowledge/WVC backup działa bez zmian.

`verify_backup.py` dla `ERSCaseStore` sprawdza wspólny dump PostgreSQL,
domain table counts, manifest object-set, byte size, SHA-256, liczbę referencji
oraz case event boundaries.

`restore_validate.py --ers <manifest-set>` odtwarza ten sam wspólny dump do
izolowanego PostgreSQL, odtwarza ERS object-set do izolowanego katalogu i sprawdza:
table counts, case boundaries, availability counts, DB->object references oraz
SHA-256/size każdego obiektu. Następnie ten sam restore kontynuuje normalny
Knowledge reindex/Search/RAG/source-opening gate.

Jeżeli dump Knowledge zawiera jakiekolwiek `ers_*`, pełny restore bez odpowiadającego
manifestu `ERSCaseStore` kończy się fail-closed.

K5:
- daily: backup + offline verify ERS, jeżeli ERS jest aktywny;
- weekly: dodatkowo pełny isolated Knowledge + ERS restore;
- retention usuwa sparowany manifest ERS razem z K2 setem, ale object pool pozostaje
  append-only i nie ma automatycznego GC.

### RM Multi-GPU V1 — P5.5 (2026-12-08)

K3 config obejmuje dodatkowo 12 wymaganych niesekretnych plików: profile i porty obu routerów, rejestr modeli, template/drop-iny systemd i RADIO. Nie archiwizować plaintext direct-v2.env ani native-api-key. Oba pliki root:root 0600 są wymagane w szyfrowanym age bundle schema 3; manifest powstaje z tej samej listy co tar. Historyczne schema 1/2 pozostają weryfikowalne. Manualny backup sekretów do obecnego zaakceptowanego publicznego recipienta YubiKey; automatyzacja sekretów pozostaje DEFERRED. Odszyfrowanie wymaga fizycznego klucza. Odtworzenie pełnego hosta nadal wymaga zatwierdzonego release kodu i runtime b12974 oraz modeli, niezależnie od K3 config.

## K3 — Open WebUI (Native V1)

Dla zainstalowanego Open WebUI istniejący backup K3 (daily, weekly, manual)
tworzy w tym samym Platform/config/snapshots/<tier>/<backup_id> dodatkowy
open-webui.tar.gz.age i publiczny open-webui-recipients.txt. PlatformConfig
manifest schema 2 opisuje i weryfikuje ten zestaw. Historyczne schema 1 pozostają
weryfikowalne. Retencja K5 usuwa cały dotychczasowy snapshot razem z pakietem
WebUI, więc dziedziczy 30 daily / 12 weekly i zachowanie manual. Nie dodano
timera, usługi ani schedulera. Lokalny tryb fixture --allow-local celowo nie
kopiuje produkcyjnych danych WebUI.

Zakres: spójne kopie online SQLite webui.db i Chroma chroma.sqlite3 (bez
WAL/SHM jako osobnych artefaktów), trwałe pliki data/uploads i data/vector_db,
audit.log z rotacjami ZIP, service.env, runtime/.webui_secret_key, aktywny
frontend context-gauge-v2 z jego źródłami, bieżąca jednostka user-systemd z
drop-inami oraz wykaz wersji zainstalowanych pakietów. Cache, venv i stare
frontendy nie są archiwizowane; runtime należy odtworzyć z zapisanych wersji.
Snapshot jest spójny tylko wtedy, gdy zestaw plików, ich fingerprint i wersje
danych obu SQLite nie zmieniły się podczas odczytu. W przeciwnym razie próba
jest ponawiana, a po trzech zmianach backup kończy się błędem. Żaden restart
Open WebUI nie jest potrzebny. Jeśli zmieni się backend/storage lub pojawi
się nieklasyfikowany trwały element, nie pomijamy go po cichu.

Prywatny staging jest tymczasowym katalogiem 0700 w /dev/shm; nie powstaje
jawny tar i nie zapisujemy prywatnych danych WebUI na NAS bez szyfrowania.
Tmpfs może korzystać ze swap hosta; nie stanowi gwarancji przeciwko
administratorowi systemu lub fizycznemu dostępowi do hosta. Cały tar jest
strumieniowany do istniejącego age i aktywnej polityki publicznych recipientów
YubiKey. Klucz prywatny pozostaje w sprzęcie. Przed szyfrowaniem: SHA-256
każdego pliku w wewnętrznym manifeście, SQLite integrity_check, zależności
załączników i kolekcji oraz natywny Chroma query z istniejącymi wektorami
na prywatnej kopii; bez wysyłania treści i bez wywołań modelu. Po publikacji:
weryfikacja szyfrogramu, publicznego recipienta, kompletności i sum kontrolnych.
Weryfikacja automatyczna NIE jest próbą odszyfrowania. Nadal obowiązuje zewnętrzny
klucz, a automatyczny legacy secrets bundle pozostaje DEFERRED.

### Zakres integracji Magazyn V1

Jeżeli istnieje integracja magazyn-read-pilot, ten sam szyfrowany pakiet
obejmuje plik weryfikatora openwebui-read.env, jednostkę magazyn-webgui.service,
jej drop-iny oraz komplet aktualnego wydania kodu wskazanego przez
zz-openwebui-read.conf. Nie powiela bazy magazynowej; istniejący szyfrowany
Magazyn Stage K bridge pozostaje odpowiedzialny za jej backup.
Częściowa konfiguracja, brak plików wydania, niebezpieczne ścieżki lub tryb
weryfikatora inny niż 0600 zatrzymują tworzenie nowej kopii. W prywatnym
snapshot/restore sprawdzana jest zgodność credentialu w bazie WebUI z
weryfikatorem Magazynu. Raport zawiera wynik logiczny, liczby plików i digest
konfiguracji konektorów z pominięciem pola key Magazynu, nigdy wartość
credentialu ani weryfikatora. Historyczne zaszyfrowane pakiety zachowują
dotychczasową walidację, ale nie są dowodem odzyskania tej integracji.
W przypadku rzeczywistej awarii odtworzyć pliki wydania i konfiguracji z
rootfs oraz tryby z wewnętrznego recovery.json, zachować właściwego
użytkownika usługi i katalogi wydania tylko do odczytu. Runtime, baza
magazynowa i pozostałe wcześniej wymagane zasoby odzyskiwać według ich
dotychczasowych procedur. Po odtworzeniu obu usług sprawdzić health,
autoryzację trzech GET i ACL grupy; nie generować nowego credentialu tylko
z powodu restore. Walidacja z YubiKey nie uruchamia odtworzonych usług.

### Rzeczywisty decrypt / restore validation Open WebUI

Na recovery host z zainstalowanymi zapisanymi wersjami Open WebUI/Chroma
(lub na obecnym hoście bez modyfikacji produkcji) podłączyć dotychczasowy
zaakceptowany YubiKey. Użyć istniejącego slotu 1, nie generować nowego klucza:

    python3 deploy/stage-k/k3_openwebui.py /mnt/AI_Platform/Platform/manifests/<tier>/<backup_id> --yubikey

Alternatywnie --identity <istniejący identity stub>. Program weryfikuje
manifest i szyfrogram, czyta istniejącą identity stub w prywatnym tmpfs,
wykonuje streaming decrypt do tymczasowego katalogu, odtwarza tylko regularne
bezpieczne ścieżki, sprawdza uwierzytelnienie szyfrogramu, pełny spis/hash
plików, SQLite, ACL/liczniki, załączniki oraz natywne zapytania Chroma.
Wynik porównywany jest z walidacją przed szyfrowaniem. Wszystkie odtworzone
prywatne dane i tymczasowa identity stub są usuwane po próbie. Pozostaje tylko
raport i marker PASS w istniejącym k3-restore-validation (bez treści danych).
PIN należy wpisać lokalnie do pluginu. Nie kopiować go do logu/rozmowy.
Produkcja nie jest uruchamiana z testowej kopii ani nadpisywana.

Przy realnej awarii: po zaakceptowaniu odszyfrowanego zestawu odtworzyć
zawarte ścieżki rootfs na replacement host z właściwym UID/GID i trybami z
wewnętrznego recovery.json; zainstalować zgodne wersje Python/Open WebUI/Chroma
z packages.json, odtworzyć aktywną jednostkę i frontend, zachować klucz sesji
oraz service.env jako prywatne. Nie przywracać WAL/SHM sprzed snapshotu. Przed
podmianą istniejącej bazy zatrzymać Open WebUI i wykonać osobny rollback backup.
Dopiero po tym uruchomić usługę i wykonać health, login obu ról, odczyt własnej
rozmowy, RAG i test ACL. Odtworzenie całego hosta nadal wymaga istniejącego
systemu Stage K, runtime AI Platform, modeli i zgodnej infrastruktury.

### Degoog (P4.1)

Existing daily/weekly/manual K3 encrypted Open WebUI payload also includes
`/srv/ai-data/degoog/degoog.env` (0600) and all durable regular files under
`/srv/ai-data/degoog/data`. The transient `data/bus` directory is excluded.
No second backup service, timer, recipient set or plaintext archive is used.
The encrypted recovery manifest records the pinned Docker image and accepted
loopback-only docker run arguments; source capture verifies the live recipe,
and offline recovery verifies the file hashes, private env mode, native
SearXNG compatibility and WebUI configuration, without publishing secrets.
Legacy snapshots remain verifiable but do not cover Degoog.

Use the existing `k3_openwebui.py <platform_manifest> --yubikey` recovery drill.
For an actual disaster recovery (not performed by the drill), restore the
verified files with the recorded owner/modes; Degoog root and data directory
must be 0700, env 0600. Recreate empty data/bus and data/themes directories as
needed and apply the recorded docker run recipe only on the recovery target.
The offline drill does not start a second Degoog instance or prove live
upstream availability. Re-audit this scope after any Degoog runtime/engine
configuration change.

### Open Terminal (P5.OT.3)

The existing encrypted K3 Open WebUI payload covers both independent Docker
workspaces under `/srv/ai-data/open-terminal/{admin,workshop}/workspace`,
both private `terminal.env` files (0600), and native Machines configuration
already in the consistent WebUI SQLite copy. The encrypted recovery manifest
records the pinned official image digest, separate native Docker bridge/run
recipes, and directory paths/modes (including empty directories). Recovery
validates both key pairs locally without publishing values or their hashes,
the exact administrator-only and Warsztat read ACLs, distinct keys, and
all archived file digests. Old snapshots still validate their original scope.

Before capture the existing K3 flow requires healthy utility power, idle RM,
no active native shell/subprocess in either OT container, bounded ordinary
workspace files, and the accepted Docker configuration. It briefly stops
only the previously running OT containers, takes the consistent private
copy, and restores exactly those previously running instances in a finally
block with a health check, before validation and encryption. Other production
services are not stopped. The idle check is a guard, not an atomic admission
lock: avoid opening terminals/starting work while Stage K captures them.
A busy or unsupported source fails the backup; never silently omit files.
A hard kill/host failure during capture can leave an OT container stopped;
check its state and manually start only the expected service if appropriate.
No new services, timers, storage backend, or credential store.

Backup admission cap: 1 GiB of logical regular-file bytes and 20,000
files+directories per role. This is **not a live disk quota**. No live
workspace file is automatically deleted; operators manage their own files.
Symlinks, hardlinks, unreadable/special files, foreign ownership and
unexpected scope are refused rather than silently skipped. Existing K5
retention is inherited (30 daily, 12 weekly; manual copies managed separately).
A cap/busy failure is reported by the existing K5 failure workflow.
The intended recovery policy is native Docker `unless-stopped` (the pilot
source may still have `no` before production durability acceptance).

Use the existing hardware recovery drill:

    python3 deploy/stage-k/k3_openwebui.py /mnt/AI_Platform/Platform/manifests/<tier>/<backup_id> --yubikey

For real disaster recovery, restore each role only to its own recorded
directory, owner corresponding to container UID/GID 1000, directory modes
from the encrypted manifest and file modes from its file records.
Recreate the distinct bridges and containers with the pinned recipe and
private env files; never publish key values. Perform offline drill first;
check health, native deny-all egress and role access before exposing either
machine to users. The drill validates files/SQLite/Chroma/recipes and
credential consistency; it does not boot a duplicate production instance.

### Open Terminal Administrator with QEMU TriCore (P7.QEMU)

Only the administrator's image is extended; the existing workshop image,
native Machines, keys, bridges, resource limits and workspaces stay unchanged.
The accepted administrator image ID is
`sha256:55b637880454a01096c4d3917a4f91918bb50152f29f7e0c626d3b58cabd1965`.
It extends the previously pinned Open Terminal 0.19.0 image with the four
verified QEMU 10.0.13 TriCore executables and their required existing libraries.
No additional service or MCP endpoint is introduced.

The encrypted K3 payload includes this custom admin image as
`rootfs/srv/ai-data/platform/recovery/stage-k/open-terminal-admin-qemu.tar`
inside the private recovery tree. The recipe records the exact administrator
image ID and archive path while retaining the original workshop recipe.
The native OCI archive verifier checks the image manifest, config and every
layer against the expected digest. The archive is generated only for the
accepted extended admin image; the original two-official-image recipe and
legacy validation results remain unchanged. No persistent plaintext image
archive is created by the backup job.

In an actual disaster recovery, use Docker image load on the validated
administrator archive before recreating the recorded admin container.
The offline hardware drill validates the archive but does not load it or boot
a second production instance. Each new backup carries this image as well as
the ReVa image, increasing RAM staging, encryption time and NAS consumption.
Existing UPS/RM idle gates, workspace admission bounds and retention apply.
Do not start terminal or MCP work while Stage K captures the services.

The QEMU acceptance is limited to the four exact headless TriCore variants
and synthetic execution. It does not certify real ECU firmware, peripheral
or NVM behavior, or the analytical accuracy of a model using these tools.

### ReVa / Ghidra (P7.GHIDRA.4.3)

The existing encrypted K3 Open WebUI payload includes the private, synthetic
ReVa workspace and runtime, the server input paired with the native MCP
connector, and the exact Docker 29 OCI image export. No new timer or backup
service. The image is exported into the existing private RAM staging tree
using native Docker save; the OCI manifest, config and every referenced layer
are verified against their digests. The saved Docker image is not rebuilt
from a mutable upstream package repository. Image material is included in each
retained snapshot (extra storage and backup time); the existing RAM admission
and retention rules apply.

The image/recipe and the six-tool private connector are checked offline.
The credential pair is checked only in the private recovery tree; reports
contain no credential value or digest of the ReVa header. The legacy Magazyn
safe configuration digest field additionally omits ReVa headers in new
captures; old bundles retain their original semantics. Logs, evidence and
Ghidra's regenerable home/cache are excluded; recreate an empty private state
directory on disaster recovery. Preserve the recorded directory modes and
ownership, including empty project directories. ReVa's private input is only
in the encrypted WebUI payload.

The existing UPS/RM idle gate and native Docker stop/start provide a clean
project snapshot. No MCP work may be started during capture; the idle check
is not an atomic admission lock and does not prove that independent direct
MCP clients are idle. ReVa is restarted only if it was previously running,
and readiness is checked without sending credentials. A hard kill or host
failure during capture may require manually starting previously running
containers. An already stopped instance is preserved as stopped. The 1 GiB
and 20,000-entry workspace/runtime bounds are backup admission limits, not
disk quotas. Scope is the accepted synthetic project, not original ECU
projects.

For disaster recovery, use the existing hardware restore validation and
recorded recovery.json recipe. The saved image can be loaded by compatible
Docker with native image load; recreate the dedicated internal IPv4 bridge
and container from the recorded recipe only after verifying the private
recovered files, ownership and modes. No image loading, service startup or
production replacement is performed during the offline hardware validation.
The actual cold boot/rebuild of a separate host and strict server-side
read-only ReVa capability remain outside the scope of this validation.
