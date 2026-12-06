# CLAUDE.md

@/media/wrkvol/Projects/claude/sw/sw.md

@/media/wrkvol/Projects/claude/sw/my_python_style.md

@README.md

A MasterGood-példányok (pad, Satrax-bróker) üzemeltetésére a MasterGoodProject közös
szabályai érvényesek (a tesztkörnyezet csak a testlabon át, éles bróker csak kifejezett
kérésre); a projekt már nem a MasterGoodProject alatt van, ezért itt húzzuk be:

@/media/wrkvol/Projects/satrax/MasterGoodProject/CLAUDE.md

## A projekt sajátosságai

- **A szerver és az eszközei közös kódja az `fwserver/` csomag** (a kép ellenőrzése,
  a kísérőfájl): a `tools/` szkriptjei is ezt használják, másolat nem készül.
- **A protokoll gazdája az eszközoldal** (`/media/wrkvol/Projects/fwupd/docs/protokoll.md`): a topicokat,
  az üzenetformátumot ott tervezik a felhasználóval; itt csak átvesszük, nem
  találjuk ki külön.
- **Titok soha nem kerül gitbe:** a bróker belépési adatai, a jelszavak, az
  Ed25519 titkos kulcs (a köteten, projektenként; a MasterGoodé a `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_keys/`
  alatt, D-005). A tartalmukat ne írd ki
  (konzolra, jegyzetbe, üzenetbe). Firmware-bináris sem kerül gitbe.
- **Minden gépfüggő adat az adatgyökérben** (`data/` vagy `--data`, D-003): útvonal,
  bróker-adat, jelszó nem kerülhet a kódba vagy a gitbe. Az adatgyökér tartalmát
  (`config.toml`, képek) ne írd ki. A MasterGood adatgyökerei a projekten kívül, a
  `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/` alatt vannak (D-011).
- **Közös program:** más projekt is használhatja (saját adatgyökér, típusok, előtag,
  kulcs; *docs/server.md* „Más projekt eszköztípusai”); projektfüggő adat nem kerül a kódba.
- A kötet noexec: szkriptek `python3 -B` formában futnak.
