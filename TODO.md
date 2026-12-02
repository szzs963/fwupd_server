# TODO

Szabályok: `/media/wrkvol/Projects/claude/common/feljegyzesek.md`.

## Hibák

## Tervezett

- A protokoll terve: `../szzs_sw_rtum_io/docs/fw_mqtt.md` (rtum_io ef291dd; a
  topicnevek munkacímek). A szerver oldaláról küldött észrevételek bekerültek. (2026-12-02)
  - A tábla-MD5 szabályát a 2026-12-02-i `rtum_io_app.bin`-en (76440 B, a fájl `md5sum`-ja
    `d6012656…57ee`) ellenőriztem: a számolt azonosító `818e50eb…d0b0` egyezik a tábla
    fordítottjával.
  - Az RTUC_MASTER szabályai (azonosító, `len`-határ, chunk) még nincsenek meg; a szerver
    típusonként kapja a szabályokat.
- Az első programkód: bejelentés, darabolt küldés, kérések fogadása; az adatgyökér
  (`--data`, `config.toml`) a D-003 szerint. (2026-12-02)
- Ed25519-aláírás a firmware-képen; a titkos kulcs csak a kiadó gépen. (2026-12-02)
  - az eszközoldali ellenőrzés a mysc-ben kész (a kiadás várhatóan a mysc 1.22.0); az
    aláírás formátuma (128 hexa, a teljes képre, RFC 8032 pure) a 2. fázisban rögzül.

## Ötletek, eldöntendő

- A verziószám forrása és kezelése Python-projektben (`claude/sw/verzio_sw.md`). (2026-12-02)
