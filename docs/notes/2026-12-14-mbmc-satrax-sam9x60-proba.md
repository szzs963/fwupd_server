# mbmc frissítése a Satrax-brókeren, a SAM9X60 közvetítésével (2026-12-14)

**Cél:** kipróbálni a D-013 szerinti SyncDAQ-példányt: az S70 (mbmc) MQTT-s frissítését a
Satrax-brókeren át, ahol a SAM9X60 a fwupd közvetítője, és a J9-en éri el az S70-et.

**Összeállítás:**
- Szerver: fw_server 0.1.1-dev (develop, `1f5ded4`), R1, a kötetről. Adatgyökér:
  `/media/wrkvol/Projects/satrax/SyncDAQforPowerGridProject/fw_data/satrax`. A Satrax-bróker
  a közös belépéssel, MQTT-kliens `fw_server_sdaq_r1`, `sdaq/fw`, `[type.mbmc]` MQTT-n,
  `chunk = 512`.
- Közvetítő: a SAM9X60-on az `sdaqd` (fwupd v0.7.0 relay, kliens `sam-mbmc-0001`); a J9-en
  a 0x85/0x13 FWU-keretek.
- Eszköz: S70, `szzs_sw_mbmc` (fwupd 0.8.0), `id=mbmc-0001`,
  `hw=SDAQ-ADE4UzlUMzUxNDAyNTAwNQ`. Rajta előtte `0.0.1-dev+fwu1` futott.
- Kép: `0.0.1-dev+fwu3` (az mbmc készítette, a pad-tárból bájtra azonosan másolva; a bin
  md5-je 5be21a32…4412, 207320 B; a táblázat md5-je 8f3e5ed691e0c073769af87c701ec43c).
- A szervert a sam9x60 munkamenet indította és állította le, a felhasználó engedélyével.
  Részletek a túloldalról: `sam9x60/sw_sam9x60_app/docs/notes/2026-12-14-fwu-proba.md`
  (commit e8422d7).

**Menet és megfigyelések** (a szerver naplója, `log/fw_server.log`):

| Idő | Esemény |
|---|---|
| 17:27:40 | indul, a `current` `+fwu2`; kapcsolódik, 12 topic-feliratkozás |
| — | a fwu2 bitre azonos volt a futó fwu1-gyel (md5 c98549e3…), az eszköz nem kért |
| 17:31:41 | képváltás `+fwu2` → `+fwu3` újraindítás nélkül (a `current` átírása után, a következő bejelentéskor) |
| 17:31:49 | `req`, letöltés: 405 darab, 512 B-onként |
| 17:32:58 | újraindul az új képpel; **`FRISSITVE ? -> 8f3e5ed6…` (v=0.0.1-dev.fwu3)** |
| 17:33:09 | leállítva |

- A letöltés 69 s (kb. 3 kB/s, a 0,15 s-os `chunk_interval`-lal). Ismétlés nem kellett, a
  közvetítő nem dobott darabot (datadrop 0, lost 0; a sam9x60 jegyzete).
- A törlés alatt a mérés leállt (EVENT 8), és az S70 31-szer `busy`-t válaszolt.
- `FRISSITVE ?`: a régi md5 ismeretlen, mert a szerver indulása óta nem jött tőle
  `st=run`. Nem hiba.
- A szerver az indításkor a beépített MasterGood-típusokra is feliratkozott a `sdaq/fw` alatt
  (rtumio stb., `current` nélkül). Ártalmatlan, de felesleges: a próba után a config.toml-ba
  `device_types = ["mbmc"]` került.
- **Verzióeltérés:** a kísérőfájlban `0.0.1-dev+fwu3` áll, a képbe fordított (és az eszköz
  által jelentett) verzió `0.0.1-dev.fwu3` (`strings` a binen). A fw_pack ezt nem tudja
  ellenőrizni (a kép formátumában nincs verzió); jeleztem az mbmc-nek.

**Eredmény:** a SyncDAQ Satrax-példánya és a SAM-os közvetítés működik: az mbmc MQTT-n, a
közvetítőn és a J9-en át `FRISSITVE`-ig frissült, a szerver kódjának változtatása nélkül, 512 B-os
darabokkal, a `current` futás közbeni váltásával.

**Következmény:** a fwu2 törölve a Satrax-tárból, a `current` fwu3 marad (az fut a kártyán).
CHANGELOG `Verification`. A darabméret (512) és az ütem így megfelel; a `chunk_interval`
gyorsítása (a J9 kb. 50 kB/s-ot bírna) a felhasználó igénye szerint később.
