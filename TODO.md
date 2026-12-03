# TODO

Szabályok: `/media/wrkvol/Projects/claude/common/feljegyzesek.md`.

## Hibák

- Képváltáskor (`current` átírása) a szerver „a bejelentes leall” figyelmeztetést
  ír, pedig csak átvált az új képre (*fwserver/core.py* `refresh()` → `_drop_image()`).
  (2026-12-02)

## Tervezett

- A protokoll terve: `../szzs_sw_rtum_io/docs/fw_mqtt.md` (rtum_io ef291dd; a
  topicnevek munkacímek). A szerver oldaláról küldött észrevételek bekerültek. (2026-12-02)
  - A tábla-MD5 szabályát a 2026-12-02-i `rtum_io_app.bin`-en (76440 B, a fájl `md5sum`-ja
    `d6012656…57ee`) ellenőriztem: a számolt azonosító `818e50eb…d0b0` egyezik a tábla
    fordítottjával.
  - Az RTUC_MASTER szabályai (azonosító, `len`-határ, chunk) még nincsenek meg; a szerver
    típusonként kapja a szabályokat.
- A szerver kipróbálása a valódi brókeren, majd a padon a rtum_io-val (fw_mqtt.md
  „Fázisok” 1.: frissítés, megszakítás és folytatás, két eszköz, rossz kép). (2026-12-02)
  - a padpróbát az eszközoldallal közösen szervezzük, ha az eszközoldali kód is kész.
  - a pad helyi brókeren fut (R9, a felhasználó döntése a testlab szerint): külön
    adatgyökér, `--data data/pad` (git-ignorált `config.toml`); a `fw_e2e` rajta
    sikeres (2026-12-02).
- Ed25519-aláírás a firmware-képen; a titkos kulcs csak a kiadó gépen. (2026-12-02)
  - az eszközoldali ellenőrzés a mysc-ben kész (a kiadás várhatóan a mysc 1.22.0); az
    aláírás formátuma (128 hexa, a teljes képre, RFC 8032 pure) a 2. fázisban rögzül.

## Ötletek, eldöntendő

- A verziószám forrása és kezelése Python-projektben (`claude/sw/verzio_sw.md`). (2026-12-02)
