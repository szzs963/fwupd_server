# Changelog

A projekt minden említésre érdemes változása ebben a fájlban szerepel.
Formátuma a [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), verziószámozása a
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) ajánlásán alapul; a részletes
szabályokat a `/media/wrkvol/Projects/claude/common/changelog.md` írja le.

## [Unreleased]

### Added

- `tools/fw_pack.py`: kiadott firmware-kép elhelyezése a firmware-tárban, a `.toml`
  kísérőfájllal (*docs/firmware_tar.md*, DECISIONS.md D-002).
  - a képet a mysc bootloaderével azonos módon ellenőrzi (programinformációs tábla,
    MD5), és csak a `vX.Y.Z` tag tiszta checkoutjából csomagol
  - a kép ellenőrzése és a kísérőfájl beolvasása a szerverrel közös kód (*fwserver/*)
- A szerver (`python -m fwserver`), a protokoll 1. fázisa (../szzs_sw_rtum_io/docs/fw_mqtt.md):
  bejelentés, darabolt küldés a kérések szerint, állapotnapló (*docs/server.md*).
  - a `data` fejléce 26 B, darabonkénti CRC-32/MPEG-2-vel; aláírás még nincs
  - beállítás: `<adatgyökér>/config.toml` (minta: *config.example.toml*, D-003)
  - függőség: paho-mqtt 2.x (*requirements.txt*, D-004)
- Más projekt eszköztípusai a `config.toml`-ban: `[type.<típus>] max_size` (a legnagyobb
  kép), `[server] device_types` (a kiszolgált típusok); a `fw_pack` új `--max-size`
  kapcsolója (*fwserver/config.py*, *fwserver/sidecar.py*, *tools/fw_pack.py*,
  *docs/server.md* „Más projekt eszköztípusai”).
  - alapérték a beépített MasterGood-tábla: aki nem állítja, annál a működés változatlan
  - a típusnév `[a-z0-9]`, 1–16 karakter; nem beépített típushoz a `max_size` kötelező
- A topic-előtag (`[server] topic_prefix`, `--prefix`) több szintű is lehet, pl. `mg/fw`, a
  MasterGood gyökere (szzs_sys_mqtt_protocol D-006; az eszközoldal: fwupd `fwupdTOPIC_ROOT`,
  develop `4b3a770`) (*fwserver/config.py*, *fwserver/core.py*, *docs/server.md*).
  - az alapérték marad `fw`: aki nem állítja, annál a működés változatlan
  - a szerver és az eszközök előtagjának egyeznie kell; a régi gyökéren futó eszközt csak a
    régi előtagú szerver éri el
- `tools/fw_e2e.py`: a szerver próbája a valódi brókeren, eszköz nélkül (külön
  topic-előtaggal, mesterséges képpel); ehhez a szerver `--store`, `--prefix`,
  `--client-id` kapcsolót kapott (*docs/server.md*).
- `fwserver`: `--flip-byte OFFSET` próbakapcsoló: a küldött kép egy bájtját átbillenti, a
  bejelentett MD5 marad, így az eszköz MD5-ellenőrzése kipróbálható (*docs/server.md*).
  - alapértéke ki; nélküle a működés változatlan
- Ed25519-aláírás (2. fázis, DECISIONS.md D-005; az eszközoldal: rtum_io D-009).
  - `tools/fw_pack.py --key <titkos.pem>`: aláírja a képet, a kísérőfájl új `[signature]`
    táblájába írja (*docs/firmware_tar.md*); nélküle aláíratlan kép készül, mint eddig
  - a szerver, ha az adatgyökérben van `keys/fw_ed25519_public.hex`, aláíratlan vagy rossz
    aláírású képet nem jelent be; az `info` új `sig=` mezőt kap (*docs/server.md*)
  - kulcsfájl nélkül a szerver működése változatlan
- A szerver naplózza a `status` `hw=` mezőjét (hardverazonosító, fwupd D-003), és
  figyelmeztet, ha egy eszközazonosítón új `hw=` jelenik meg (*docs/server.md*).
- A `fw_pack` és a szerver a fejlesztői verziót is elfogadja (SemVer, pl.
  `0.0.2-dev+unknown`), így a tár és az `info` `v=` mezője azonos lehet az eszközön futóéval
  (*docs/firmware_tar.md*, DECISIONS.md D-007).
  - fejlesztői verzió csak `--no-tag-check`-kel csomagolható; a kiadás továbbra is `X.Y.Z`
  - a verzió legfeljebb 47 karakter, az eszköz `v=` korlátja (fwupd `04587cd`; a 0.2.0-ig
    23); a hosszabbat a `fw_pack` elutasítja, a szerver nem jelenti be (DECISIONS.md D-008)
- `ethwan` eszköztípus: a WAN-kártya (STM32F407VE) firmware-e, a gazdáján át közvetítve
  (szzs_sys_mqtt_protocol D-005); legfeljebb 0x3c000 bájtos kép (*fwserver/sidecar.py*).
  - a kártya legfeljebb 512 bájtos darabot fogad: ha a `[server]` `chunk` nagyobb, a
    `config.toml`-ba `[type.ethwan] chunk = 512` kell (*config.example.toml*)
  - a sikeres frissítést `reboot` status nélkül is felismeri: a `dl` utáni `run` az új
    MD5-tel (*docs/server.md*)
- UDP-bemenet a protokoll UDP-keretezésével (fwupd D-008), és az `ethlan` eszköztípus (a
  LAN-kártya, legfeljebb 0x3c000 bájtos kép) (*docs/server.md* „UDP”, DECISIONS.md D-009).
  - új beállítás: `[udp] bind`, `allow`, `require_src_port`, és `[type.<típus>]
    transport = "udp"`; `[udp]` nélkül nincs UDP, a működés változatlan
  - az UDP-s típust MQTT-n nem jelenti be; az eszköz `poll`-jára és kérésére a feladó
    címére válaszol, eszközönként külön küldendő halmazzal és ütemmel
  - `tools/fw_e2e.py --udp`: próba UDP-n, a helyi gépen, bróker nélkül

### Changed

- **[TÖRÉS]** A projekt neve és helye: `fwupd_server`, `/media/wrkvol/Projects/fwupd_server`
  (eddig `szzs_sw_fw_server` a MasterGoodProject alatt); a repó `szzs963/fwupd_server`
  (DECISIONS.md D-011).
  - a venv: `~/.venvs/fwupd_server` (gépenként újra kell létrehozni, *README.md*)
  - a MasterGood adatgyökerei: `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/`
    `{pad,satrax}`, indítás `--data`-val; az R9-en `~/fwupd_server`
  - a python-csomag (`fwserver`), a parancsok és a `config.toml` változatlan
- UDP-n a `reboot` utáni `poll` életjel: `reboot_timeout` után a szerver nem „nem
  jelentkezett” hibát ír, hanem figyelmeztet, hogy az új kép nincs megerősítve; a siker
  továbbra is csak az új MD5-ös `run` (*docs/server.md* „UDP”).
  - `--debug`-gal a beérkező datagram hexában, a `poll` és az `info` is naplózódik
  - az ethlan padpróbáján (2026-12-05) a kártya újraindult és pollolt, de `run` nem jött:
    a napló tévesen „SWD-vel javítható” hibát írt
- Az `ethlan` mintaüteme (*config.example.toml*) 40 ms: a kártya egy 1024 B-os darabot kb.
  30 ms alatt dolgoz fel; 10 ms-mal a darabok kb. kétharmada elveszett (padpróba, 2026-12-05).
- `--debug`-gal MQTT-n minden beérkező `status` nyersen naplózódik, a megismételt is (a
  fwupd 0.4 induláskor két `st=run`-t küld; eddig csak az állapotváltás látszott)
  (*docs/server.md* „Napló”).
- A megismételt `reboot` státuszt a szerver egyszer naplózza, és nem indítja újra az
  újraindulásra várás idejét (*fwserver/core.py*).

- **[TÖRÉS]** A szerver a protokoll 2. változatát beszéli
  (*/media/wrkvol/Projects/fwupd/docs/protokoll.md*, fwupd D-010; DECISIONS.md D-006):
  minden üzenet `p=2`-vel kezdődik, a `data` szöveges (`img= i= crc= d=<Base64>`), a
  `req` ablakos (`from= miss=`, legfeljebb 64 B), a `chunk` 32–1024.
  - az 1. változatú firmware-t futtató eszközt ez a szerver nem frissíti
  - új: `[type.<típus>] chunk`, `chunk_interval` a `config.toml`-ban; nélküle a
    `[server]` értéke érvényes (*docs/server.md*)
  - `tools/fw_e2e.py`: a p=2 szerint játszik, ideiglenes adatgyökérrel és eldobható
    kulccsal aláírt képpel (a valódi kulcsos adatgyökérrel is fut)

### Deprecated

### Removed

### Fixed

- `fwserver`: képváltáskor (a `current` átírása után) a napló WARNING szintű „a bejelentes
  leall” sort írt, pedig a szerver csak az új képre váltott; most INFO szintű
  „kepvaltas: <régi> -> <új>” sor jelzi.
- `fwserver`: nagy ablaknál (pl. 512 darab 32-es chunkkal) a napló „kuldes vege” sort írt,
  amint az ablak utolsó darabja kiment, majd rögtön „kuldes indul”-t; az `idle_timeout` most
  az utolsó kiküldött darabtól is számol.

### Security

### Dependencies

- cryptography (pyca) >= 41: új függőség, a `fw_pack`-nek és a szervernek is.

### Verification

- Szerver: egységtesztek (`tests/test_server.py`), köztük egy teljes letöltés szimulált
  eszközzel (CRC- és MD5-ellenőrzés, a kép összerakása); elérhetetlen brókerrel az
  indulás, az újrapróbálás és a leállás.
- Szerver a valódi brókeren (2026-12-02): `tools/fw_e2e.py` sikeres, 20000 B-os
  mesterséges kép, 8 szándékosan eldobott darab újrakérve
  (*docs/notes/2026-12-02-e2e-proba.md*). Valódi eszközön még nem.
- p=2 (2026-12-03): `tools/fw_e2e.py` a pad-brókeren sikeres (20000 B, 512-es chunk, 8
  eldobott darab újrakérve, 13,6 s).
- p=2 a padon a rtum_io-val (d11905a, fwupd 839ca47), 2026-12-03: chunk 1024, chunk 32
  WAN-megszakítással és folytatással, idegen kulcs (`why=sig`) — mind sikeres
  (*docs/notes/2026-12-03-p2-padproba.md*).
- `fw_pack`: egységtesztek (`tests/`); a 2026-12-02 17:08-as `rtum_io_app.bin`-en
  (76448 B) próbacsomagolás `--no-tag-check`-kel, az MD5 (`afd07acf…0a45`) egyezik a
  független számítással és a táblabelivel.
