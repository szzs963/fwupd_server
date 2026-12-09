# TODO

Szabályok: `/media/wrkvol/Projects/claude/common/feljegyzesek.md`.

## Hibák

## Tervezett

- A soros szállítás padpróbája a SAMS70-es `szzs_sw_mbmc`-vel (UART0, konzolos port, 256 B-os
  chunk); utána a gazda idői véglegesek (D-012). (2026-12-09)
  - típus `mbmc`, eszközazonosító `mbmc-0001` (a felhasználó, 2026-12-09); `hw=`:
    `SDAQ-<a SAMS70 UID-ja b64url>`, addig `SDAQ4PG-MBMC` (szzs_sw_mbmc, posta -9eb4)

- A szerver saját belépése a Satrax-brókeren; ma a közös (gyenge) belépéssel kapcsolódik
  (*/media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/satrax/config.toml*, DECISIONS.md D-010). (2026-12-06)
- A protokoll: `/media/wrkvol/Projects/fwupd/docs/protokoll.md` (2. változat, fwupd D-010). A szerver
  oldaláról küldött észrevételek bekerültek. (2026-12-03)
  - A tábla-MD5 szabályát a 2026-12-02-i `rtum_io_app.bin`-en (76440 B, a fájl `md5sum`-ja
    `d6012656…57ee`) ellenőriztem: a számolt azonosító `818e50eb…d0b0` egyezik a tábla
    fordítottjával.
  - Az RTUC_MASTER szabályai (azonosító, `len`-határ, chunk) még nincsenek meg; a szerver
    típusonként kapja a szabályokat.
- A p=2 padpróbája a rtum_io-val (e128a97): egy menet 1024-es chunkkal, megszakítás és
  folytatás 32-es chunkkal (sok ablak), idegen kulcs (`why=sig`). (2026-12-03)
  - a pad helyi brókeren fut (R9, a felhasználó döntése a testlab szerint): külön
    adatgyökér, `--data .../fw_data/pad` (D-011); a `fw_e2e` rajta
    sikeres (2026-12-02).
- Ed25519-aláírás a firmware-képen; a titkos kulcs csak a kiadó gépen. (2026-12-02)
  - az eszközoldali ellenőrzés a mysc-ben kész (a kiadás várhatóan a mysc 1.22.0); az
    aláírás formátuma (128 hexa, a teljes képre, RFC 8032 pure) a 2. fázisban rögzül.

## Ötletek, eldöntendő

- A `fw_pack` a verziót a képből olvassa, ne kézzel kapja (most eltérhet a futó
  verziótól, D-007); előbb tisztázni, hogy a programinformációs tábla tartalmazza-e. (2026-12-04)
