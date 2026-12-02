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
- Egy eszköztípus-ágra egyszerre csak egy szerverpéldány küldhet; ha a szerver több
  gépen fut, ezt ki kell zárni (pl. zár, vagy kijelölt gép). (2026-12-02)
- Az első programkód: bejelentés, darabolt küldés, kérések fogadása. (2026-12-02)
- Ed25519-aláírás a firmware-képen; a titkos kulcs csak a kiadó gépen. (2026-12-02)
  - az eszközoldali ellenőrzés a mysc-ben kész (a kiadás várhatóan a mysc 1.22.0); az
    aláírás formátuma (128 hexa, a teljes képre, RFC 8032 pure) a 2. fázisban rögzül.

## Ötletek, eldöntendő

- **A firmware-tár részletei** (az elv: DECISIONS.md D-001): (2026-12-02)
  - a tár pontos helye a NAS-on, és hogyan éri el az egyes gépeken futó szerver;
  - a kísérőfájl (`.toml`) pontos mezői, és ki készíti a kiadáskor (a firmware-projektek
    kiadási szkriptje?);
    - az `md5` mező az eszközoldali azonosító (a táblabeli MD5 szabványos alakja,
      fw_mqtt.md), nem a fájl `md5sum`-ja; a szerver betöltéskor újraszámolja és összeveti;
  - melyik verzió a „legújabb”, amit bejelent (a legnagyobb verziószám, kézi kijelölés…).
- **Hol tartja a bróker adatait és a kulcsokat**, úgy, hogy gitbe ne kerüljenek, és
  gépenként beállíthatók legyenek (helyi konfigurációs fájl a repón kívül, környezeti
  változó, …). (2026-12-02)
- Python-stílusleírás a közös szabályok közé (`claude/sw/`), a C és Rust mintájára;
  a felhasználóval egyeztetendő. (2026-12-02)
- A verziószám forrása és kezelése Python-projektben (`claude/sw/verzio_sw.md`). (2026-12-02)
