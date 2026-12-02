# CLAUDE.md

@/media/wrkvol/Projects/claude/sw/sw.md

@README.md

## A projekt sajátosságai

- **Python-projekt, közös Python-stílusleírás még nincs** (`claude/sw/` alatt csak
  C és Rust van); amíg nincs, a PEP 8 az irány, és a stílusleírás megírása a
  felhasználóval egyeztetendő (`TODO.md`).
- **A protokoll gazdája az eszközoldal** (`../szzs_sw_rtum_io/docs/`): a topicokat,
  az üzenetformátumot ott tervezik a felhasználóval; itt csak átvesszük, nem
  találjuk ki külön.
- **Titok soha nem kerül gitbe:** a bróker belépési adatai, a jelszavak, az
  Ed25519 titkos kulcs (az csak a kiadó gépen él). A tartalmukat ne írd ki
  (konzolra, jegyzetbe, üzenetbe). Firmware-bináris sem kerül gitbe.
- **A szerver több gépen fog futni:** gépfüggő útvonal, beállítás nem kerülhet a
  kódba vagy a gitbe (a megoldás még nyitott, `TODO.md`).
- A kötet noexec: szkriptek `python3 -B` formában futnak.
