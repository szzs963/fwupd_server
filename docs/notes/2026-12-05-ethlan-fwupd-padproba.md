# Az ethlan padpróbája a fwupd develop-pillanatképével: D→E→F (2026-12-05)

**Cél:** a sw_lan-ba bemásolt fwupd develop (`c6444f5`) két javításának próbája a LAN-kártyán,
UDP-n: a mag az indulás utáni első saját info-ra `st=run`-t küld (fwupd `0c12f68`), és a
mysc-port szektoronként töröl (fwupd `381d48c`). A szerver oldaláról: a státuszok
időbélyege, és a siker (`st=run` az új MD5-tel) a naplóban.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a `b2c4676`-tal azonos kód), `--data data/pad
  --debug`. UDP: `10.20.1.250:47100`, `allow = 10.20.1.0/24`; `[type.ethlan]` chunk 1024,
  `chunk_interval` 40 ms. Csak az ethlan volt kijelölve; az ethwan, az rtucsl és a rtumio
  `current.off` (az ethwan B-ről most került `.off`-ra, a testlab kérésére).
- Kártya: 00-3, `ethlan/10.20.1.11`, `hw=MG-LgBGABZQRzFTMjQg`; kiinduló kép a D
  (`1.7.1-dev.16+gd574b9b`, lásd *2026-12-05-ethlan-padproba.md*).
- Képek (sw_lan, csak app, 167588 B, `--no-tag-check`, a MasterGood kulccsal aláírva; a
  kérés: `../szzs_sw_eth_ksz8863_lan/temp/padkep-2026-12-05c/keres-testlab.md`):

| | verzió | commit | bin MD5 | own= |
|---|---|---|---|---|
| E | 1.7.1-dev.20+g7c03fb4 | 7c03fb4 | `53bffe22…` | `22edc6c4a51a56309c979a085e215218` |
| F | 1.7.1-dev.21+g638048e | 638048e | `ee3d4078…` | `cecf6d44cc774d68b47dcada11f59008` |

- A kártya és a GOOSE oldaláról (a két `erase`/`done` pár, a GOOSE-csend): testlab.

**Menet és megfigyelések** (a szerver naplója, R9 `~/fwserver-2026-12-05e.out`, az R9 órája):

1. **D → E** (a testlab „mehet”-jére; a szerver 16:49:21-kor indult, current = E):
   poll 16:49:24,897; `erase` 16:49:24,900; `dl` és küldés 16:49:27,435 (164 darab);
   `verify` 16:49:33,974 (**a letöltés 6,5 s, újrakérés nélkül**); `reboot` 16:49:34,510;
   **16:50:01,187 `st=run v=1.7.1-dev.20+g7c03fb4 md5=22edc6c4…`**, `FRISSITVE ? ->
   22edc6c4…` (26,7 s-mal a reboot után, a poll előtt). 16:50:01,188 poll, 16:50:01,189
   info, 16:50:01,190 egy második `st=run`: az új mag az első saját info-ra is küld.
   Az erase–dl köz (a D egy lépésben töröl) 2,53 s.
2. **E → F** (a testlab újabb „mehet”-jére): current = F 16:50:35; a szerver 16:51:21,051-kor
   vette át (képváltás); a 16:51:01-es info még az E-t vitte. Poll és info (F)
   16:52:01,182; `erase` 16:52:01,185; `dl got=0 miss=164` és küldés 16:52:08,370;
   `dl got=128000 miss=39` 16:52:13,370; `verify` 16:52:14,910 (6,5 s, újrakérés nélkül);
   `reboot` 16:52:15,446; **16:52:42,153 `st=run v=1.7.1-dev.21+g638048e md5=cecf6d44…`**,
   `FRISSITVE 22edc6c4… -> cecf6d44…` (26,7 s-mal a reboot után); 16:52:42,156 a második
   `st=run` az info után. A két szektor között a kártya nem küldött külön státuszt; az
   erase–dl köz 7,19 s.
3. A szerver 16:54:25,051-kor leállt (a testlab szavára). Hiba, figyelmeztetés nem volt.

**Eredmény:** mindkét kör sikeres, a siker `st=run`-nal megerősítve; a letöltés 40 ms-os
ütemmel mindkétszer 6,5 s, újrakérés nélkül. Az E-től a mag az első info után is `run`-t
küld. A szektoronkénti törlés a szerver felé csak a hosszabb erase–dl közben látszik
(7,19 s az egylépéses 2,53 s helyett), külön státusz nincs.

**Következmény:** nincs kódváltozás (a szerver a többszörös `run`-t és a hosszabb törlést is
kezeli). A tár (itt és az R9-en): ethlan = F; ethwan, rtucsl, rtumio `current.off`.
