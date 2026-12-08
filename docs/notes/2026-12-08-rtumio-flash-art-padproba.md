# rtum_io flash-ART padpróba: art2 oda, noart2 vissza (2026-12-08)

**Cél:** a mysc flash ART-próbájához (rtum_io, posta -c828) a pad-szerver az RTUM_IO-t egy
ART-os appra (art2), majd ~10 perc futás és egy AppStore-olvasás után vissza az ART nélküli
appra (noart2) frissíti-e. A testlab mehet-jei: -c0dd (art2), -dfd0 (noart2).

**Összeállítás:**

- Szerver: R9, `~/fwupd_server` (v0.1.0), adat `data/pad`, előtag `mg/fw`, `--debug`; napló
  `~/fwserver-2026-12-08b.out`. Csak a `rtumio` bejelentve (chunk 512), a többi `.off`.
- Képek: `szzs_sw_rtum_io/temp/2026-12-08-flash-art/v2/`, a rtum_io commitolatlan
  munkafájlaiból (HEAD 03945f8; a kísérőfájlban ez áll), `fw_pack --no-tag-check`, aláírva,
  a pad-bróker a képben:
  - art2 `0.0.1-dev+unknown.art2`: fájl-MD5 e0d45678…, 109352 B, own 4fc452c7…;
  - noart2 `0.0.1-dev+unknown.noart2`: fájl-MD5 5abaa787…, 109304 B, own e49b1871….
- Eszköz: 192.168.48.71 (RTUM_IO, hw=MG-UgA4ABdRNTQ3NjQ0), előtte noart2 (SWD, 09:35).

**Menet és megfigyelések:**

| | art2 (oda) | noart2 (vissza) |
|---|---|---|
| a szerver bejelenti | 09:38:38,81 (indulás) | 09:53:38,82 (képváltás; current 09:53:15) |
| erase | 09:38:38,855 | 09:53:38,864 |
| dl, got=0 miss=214 | 09:38:40,806 | 09:53:40,681 |
| req | 1: 09:38:40,871, from=0, 214 darab | 1: 09:53:40,745, from=0, 214 darab |
| verify | 09:39:12,966 | 09:54:12,757 |
| reboot | 09:39:13,307 | 09:54:12,950 |
| st=run, FRISSITVE | 09:39:38,505 | 09:54:38,082 |

- Újrakérés egyiknél sem; letöltés ~32 s, reboot → st=run ~25 s. A második st=run ~0,4–0,8 s
  múlva jött (mindkét körben).
- Az ART-os app alól (FlashAcr 0x705, a testlab szerint) a frissítés ugyanúgy lement.
- A szerver 09:54:45-kor leállt (a testlab szavára). Hiba/warn a naplóban nincs.

**Eredmény:** sikeres mindkét irányban; az ART bekapcsolása a fwupd letöltését és írását a
szerver felől nézve nem változtatta meg.

**Következmény:** nincs kódváltozás. A tárban (itt és az R9-en) `rtumio/current` = noart2, a
többi típus `.off` (az ethwan v1.4.1-e a tárban).
