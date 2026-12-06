# Második szerverpéldány a Satrax-brókeren: a pad RTUM_IO-ja oda és vissza (2026-12-06)

**Cél:** kipróbálni a felhasználó tervét: az R9-es szerver (pad-bróker) a gazdát egy
Satrax-brókeres képre frissíti, utána egy második szerverpéldány az R1-en, a Satrax-brókeren
át frissíti a gazdát és a WAN-kártyáját; végül a gazda visszakerül a padra.

**Összeállítás:**

- R9-es példány: `~/szzs_sw_fw_server` (`a598d46`), `--data data/pad --prefix mg/fw --debug`,
  pad-bróker 192.168.48.20.
- R1-es példány: a kötetről, `--data data/satrax --client-id fw_server_r1 --debug`; a
  `data/satrax/config.toml`-ban `[server] topic_prefix = "mg/fw"` (ma beírva), a bróker a
  közös (gyenge) belépéssel (a felhasználó: később saját lesz; ACL nem lesz). A két példány
  nem futott egyszerre.
- A Satrax-brókeres lépéseket a felhasználó kifejezetten jóváhagyta (2., 2b., 3. lépés).
- Eszköz: a pad RTUM_IO-ja, `rtumio/192.168.48.71`, `hw=MG-UgA4ABdRNTQ3NjQ0`; kiinduló kép a
  mgB (`docs/notes/2026-12-06-mgfw-padproba.md`). A WAN-kártyája: `ethwan/192.168.48.71`,
  `hw=MG-WQA0AAlQR0JSNTcg`, sw_wan 1.4.0.
- Képek (rtum_io commit `87e8755`, fwupd `4b3a770`, `mg/fw`, csak app, `--no-tag-check`,
  aláírva; kérés: posta `20261206-160653-0164`, válasz `-160748-b46c`):

| | verzió | bróker a képben | bin MD5 | own= | tár |
|---|---|---|---|---|---|
| C | 0.0.3-dev+unknown.sxC | Satrax | `d09cbe14…` | `6982eec872a2d4384a08ee4547a0a219` | pad |
| D | 0.0.3-dev+unknown.sxD | Satrax | `e59b832d…` | `8d7e7532a2eb7f3d1b7a88ed09560567` | satrax |
| E | 0.0.3-dev+unknown.mgE | pad | `29f737e8…` | `b63091e1a0eaf440f87c095efe3c2cf2` | satrax |
| ethwan | 1.4.0 | — | `1433b842…` | `41f437ba956d6e1c0e23d137e3d1aaa1` | satrax (a pad-tárból másolva) |

**Menet és megfigyelések** (a szervernaplók; az R1 és az R9 órája a testlab mérése szerint
1 ms-on belül egyezik; a st=run-okat, amelyeket a küldő szerver nem lát, a testlab
mosquitto_sub-ja adja):

| Lépés | szerver, napló | erase | verify | reboot | st=run |
|---|---|---|---|---|---|
| 1. mgB → C | R9, `~/fwserver-2026-12-06e.out` | 16:14:51,693 | 16:15:23,670 | 16:15:23,976 | 16:15:49,002 (Satrax-bróker, testlab) |
| 2. C → D | R1, `~/fwserver-sx-2026-12-06.out` | 16:18:39,326 | 16:19:11,418 | 16:19:11,684 | **16:19:36,687, FRISSITVE** |
| 3. D → E | R1, `~/fwserver-sx-2026-12-06c.out` | 16:24:37,382 | 16:25:09,471 | 16:25:09,737 | 16:25:34,699 (pad-bróker, testlab) |

- Mindhárom letöltés ~30 s (200 × 512 B, 150 ms), újrakérés nélkül; reboot → st=run 25,0 s.
- 2b (a felhasználó kérése, a rtum_io javaslatára): R1, ethwan = 1.4.0 (a kártyán futó kép);
  16:22:36,238 `mg/fw/ethwan/192.168.48.71/status` st=run v=1.4.0 a közvetítőn át, letöltés
  nem indult; leállítva 16:23:59 (`~/fwserver-sx-2026-12-06b.out`).
- Brókerváltás után az eszköz a régi brókeren nem jelentkezett; `fw/` alatt semmi nem jött.
- A testlab összegzése: `szzs_sys_testlab/docs/notes/2026-12-06-rtumio-satrax.md`.

**Eredmény:** a terv működik: a gazda képével a bróker váltható, a Satrax-brókeren futó
második példány (az R1-en, `mg/fw`, saját kliensazonosítóval) frissíti a gazdát, és a
közvetítőn át a WAN-kártyát is eléri; a visszaút egy pad-brókeres képpel megy.

**Következmény:**

- Szerveroldali kódváltozás nem kellett. A `data/satrax` adatgyökér használható.
- A tárakban (itt és az R9-en) minden típus `current.off`. A pad-tár rtumio-ja a C-re
  mutatott: egy pad-szerver indítása a kártyát visszaküldte volna a Satrax-brókerre — ilyen
  (brókerváltó) képet a próba után nem szabad kijelölve hagyni.
- A C, D, E a bróker jelszavát hordozza (a C/D a Satrax-ét): a tárból eltávolítandó, a
  felhasználó döntése szerint.
- A szerver saját belépése a Satrax-brókeren: tervezett (a felhasználó).
