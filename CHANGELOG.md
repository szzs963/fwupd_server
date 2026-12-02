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

### Changed

### Deprecated

### Removed

### Fixed

### Security

### Dependencies

### Verification

- Szerver: egységtesztek (`tests/test_server.py`), köztük egy teljes letöltés szimulált
  eszközzel (CRC- és MD5-ellenőrzés, a kép összerakása); elérhetetlen brókerrel az
  indulás, az újrapróbálás és a leállás. Valódi brókeren és eszközön még nem.
- `fw_pack`: egységtesztek (`tests/`); a 2026-12-02 17:08-as `rtum_io_app.bin`-en
  (76448 B) próbacsomagolás `--no-tag-check`-kel, az MD5 (`afd07acf…0a45`) egyezik a
  független számítással és a táblabelivel.
