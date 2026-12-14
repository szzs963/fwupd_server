# Changelog

A projekt minden említésre érdemes változása ebben a fájlban szerepel.
Formátuma a [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), verziószámozása a
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) ajánlásán alapul; a részletes
szabályokat a `/media/wrkvol/Projects/claude/common/changelog.md` írja le.

A 0.1.0 előtti fejlesztés (2026-12-01–06; 2026-12-06-ig `szzs_sw_fw_server` néven, a
MasterGoodProject alatt, DECISIONS.md D-011) története a git logban van.

## [Unreleased]

### Added

- Soros szállítás: a `transport = "serial"` típust a szerver soros vonalon frissíti
  (`FWU`-sorok, fwupd `protokoll_serial.md`), a gazda szerepében; portonként egy eszköz
  (`[serial.<név>]`; *fwserver/serial.py*, *docs/server.md* „Soros vonal”).
  - a konzollal (CLI) közös porton is: a prompt, a visszhang és a többi kiírás kiszűrve
  - az idők a protokoll alapértékei, portonként állíthatók
  - csak Linuxon (`termios`); új függőség nincs
  - Részletek: DECISIONS.md D-012

### Changed

- A `[broker]` elhagyható, ha a szerver csak UDP-s és soros típust szolgál ki; ilyenkor
  nincs MQTT-kapcsolat (és nincs percenkénti kapcsolódási figyelmeztetés). Brókerrel a
  viselkedés változatlan.

### Deprecated

### Removed

### Fixed

- A `fw_pack` elfogadja a `+`-t a kép fájlnevében (pl. `B_0.0.1-dev+proba1_app.bin`); eddig
  „ervenytelen fajlnev vagy MD5” üzenettel megtagadta, és üres típuskönyvtárat hagyott a
  tárban (*fwserver/sidecar.py*, *tools/fw_pack.py*; 0.1.0 óta).
  - rossz fájlnévnél a hiba most a nevet nevezi meg, és a tárban semmi nem jön létre
  - a ponttal kezdődő fájlnév ezentúl nem megengedett (a `fw_pack` és a szerver sem fogadja el)

### Security

### Dependencies

### Verification

- Soros szállítás: egységtesztek (eszközszimulátorral: teljes frissítés, visszhang,
  elveszett válasz, néma eszköz) és a teljes szerver pty-n, bróker nélkül, `FRISSITVE`-ig.
  Valódi eszközön: a SyncDAQforPowerGrid `szzs_sw_mbmc`-je (SAMS70, v311, konzolos port,
  115200, 256 B), R1, bróker nélkül, aláírt képpel, `FRISSITVE`-ig, ismétlés nélkül, az
  alapértelmezett gazdaidőkkel (*docs/notes/2026-12-09-mbmc-soros-padproba.md*).
- MQTT-n közvetítővel: a SyncDAQ `mbmc`-je a Satrax-brókeren, a SAM9X60 közvetítésével (fwupd
  0.7.0 relay, J9) `FRISSITVE`-ig, 512 B-os darabokkal, ismétlés nélkül; a `current` futás
  közben váltva (*docs/notes/2026-12-14-mbmc-satrax-sam9x60-proba.md*, DECISIONS.md D-013).

## [0.1.0] - 2026-12-06 17:45

### Added

- A szerver (`python -m fwserver`): a firmware-tárban kijelölt képeket a fwupd protokoll 2.
  változata szerint juttatja ki (*/media/wrkvol/Projects/fwupd/docs/protokoll.md*, fwupd
  D-010; DECISIONS.md D-006; *docs/server.md*).
  - MQTT: időnkénti bejelentés (`info`), ablakos kérés (`req`), szöveges, darabonként
    CRC-zett `data`, az eszközök állapota (`status`, a `hw=` hardverazonosítóval)
  - UDP a közvetlen UDP-s eszközöknek (`[udp]`, `[type.<típus>] transport = "udp"`, D-009)
  - a siker a `reboot` utáni, új MD5-ös `st=run`; a WAN-kártyánál `reboot` nélkül is
  - a verzió: `--version`, és az induló naplósor
- Beállítás az adatgyökérben: `<adatgyökér>/config.toml` (minta: *config.example.toml*;
  D-003); brókerenként egy szerverpéldány, külön adatgyökérrel (D-010).
  - típusonként `chunk` (32–1024), `chunk_interval`, `transport`, `max_size`
  - a topic-előtag több szintű is lehet (`[server] topic_prefix`, pl. `mg/fw`, a MasterGood
    gyökere; az alapérték `fw`)
  - más projekt saját típusai: `[server] device_types`, `[type.<típus>] max_size`
    (*docs/server.md* „Más projekt eszköztípusai”)
- Beépített MasterGood-típusok: `rtumio`, `rtumsw`, `rtucsl`, `ethwan` (a WAN-kártya, a
  gazdáján át), `ethlan` (a LAN-kártya, UDP-n) (*fwserver/sidecar.py*); az RTUC_MASTER még
  nincs benne.
- Ed25519-aláírás (D-005): ha az adatgyökérben van `keys/fw_ed25519_public.hex`, a szerver
  aláíratlan vagy rossz aláírású képet nem jelent be; az aláírás az `info` `sig=` mezőjében
  megy.
- `tools/fw_pack.py`: kiadott kép a firmware-tárba, `.toml` kísérőfájllal és aláírással
  (*docs/firmware_tar.md*, D-002).
  - a képet a mysc bootloaderével azonos módon ellenőrzi (programinformációs tábla, MD5)
  - csak a `vX.Y.Z` tag tiszta checkoutjából csomagol; fejlesztői verzió (pl.
    `0.0.2-dev+unknown`) csak `--no-tag-check`-kel (D-007); a verzió legfeljebb 47
    karakter (D-008)
- `tools/fw_e2e.py`: a szerver próbája eszköz nélkül, a valódi brókeren vagy UDP-n
  (`--udp`), mesterséges, eldobható kulccsal aláírt képpel.
- Próbakapcsolók: `--store`, `--prefix`, `--client-id`, és `--flip-byte OFFSET` (az eszköz
  MD5-ellenőrzésének próbája; alapértéke ki, éles szerveren nem használható).

### Dependencies

- Python 3.11 vagy újabb; paho-mqtt 2.x (2.2.0-val kipróbálva); cryptography (pyca) >= 41
  (41.0.7-tel és 51.0.0-val kipróbálva) (*requirements.txt*, D-004, D-005).

### Verification

- Egységtesztek: 81 teszt, 1 kihagyva (`python3 -B -m unittest discover -s tests`), köztük
  teljes letöltés szimulált eszközzel MQTT-n és UDP-n.
- `tools/fw_e2e.py` a pad-brókeren (2026-12-02, 2026-12-03) sikeres.
- A padon (R9, pad-bróker), 2026-12-03–06, mind sikeres:
  - RTUM_IO: chunk 1024 és 32, WAN-megszakítás és folytatás, idegen kulcs (`why=sig`)
    (*docs/notes/2026-12-03-p2-padproba.md*, *2026-12-04-padproba-hw.md*);
  - RTUC_SLAVE MQTT-n, és WAN-kártyák a gazdájukon át (`ethwan`, 512-es chunk)
    (*docs/notes/2026-12-04-ethwan-padproba.md*, *2026-12-05-rtucsl-padproba.md*,
    *2026-12-05-ethwan-relay-padproba.md*, *2026-12-05-fwupd04-padproba.md*);
  - LAN-kártya UDP-n, 40 ms-os ütemmel (*docs/notes/2026-12-05-ethlan-padproba.md*,
    *2026-12-05-ethlan-fwupd-padproba.md*, *2026-12-06-ethlan-g-padproba.md*);
  - átállás a `mg/fw` gyökérre (RTUM_IO, RTUC_SLAVE és WAN-kártyája)
    (*docs/notes/2026-12-06-mgfw-padproba.md*, *2026-12-06-rtucsl-mgfw-padproba.md*).
- Satrax-bróker (R1), 2026-12-06: RTUM_IO frissítése és visszaút a padra
  (*docs/notes/2026-12-06-satrax-broker-proba.md*); a szerver a közös eszközbelépéssel
  kapcsolódott (saját belépés: TODO.md).
- Nem kipróbált: `rtumsw` valódi eszközön; a kiadott 0.1.0 kódja a padon (a
  próbák a kiadás előtti commitokkal futottak; a 0.1.0 csak a verzió kiírásával tér el a
  8cfbd18-tól).
