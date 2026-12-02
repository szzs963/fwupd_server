# CLAUDE.md

@/media/wrkvol/Projects/claude/sw/sw.md

@/media/wrkvol/Projects/claude/sw/my_python_style.md

@README.md

## A projekt sajátosságai

- **A szerver és az eszközei közös kódja az `fwserver/` csomag** (a kép ellenőrzése,
  a kísérőfájl): a `tools/` szkriptjei is ezt használják, másolat nem készül.
- **A protokoll gazdája az eszközoldal** (`../szzs_sw_rtum_io/docs/`): a topicokat,
  az üzenetformátumot ott tervezik a felhasználóval; itt csak átvesszük, nem
  találjuk ki külön.
- **Titok soha nem kerül gitbe:** a bróker belépési adatai, a jelszavak, az
  Ed25519 titkos kulcs (az csak a kiadó gépen él). A tartalmukat ne írd ki
  (konzolra, jegyzetbe, üzenetbe). Firmware-bináris sem kerül gitbe.
- **A szerver több gépen fog futni:** gépfüggő útvonal, beállítás nem kerülhet a
  kódba vagy a gitbe (a megoldás még nyitott, `TODO.md`).
- A kötet noexec: szkriptek `python3 -B` formában futnak.
