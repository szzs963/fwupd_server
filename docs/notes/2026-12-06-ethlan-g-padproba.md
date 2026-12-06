# Az ethlan G-kép padpróbája: frissítés és SWD-reset utáni st=run (2026-12-06)

**Cél:** a sw_lan G képének (`1.7.1-dev.27+gdfcea38`) bejelentése a padon, a testlab
újraindulás-méréséhez: a szerver oldaláról a státuszok időbélyege ms-pontossággal, főleg a
reboot és a `st=run`, a frissítés után és egy SWD-reset után.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a `4415b2b`-vel azonos kód, ma rsync-kel
  felmásolva, `data/` nélkül), `--data data/pad --debug`, napló `~/fwserver-2026-12-06.out`.
  UDP `10.20.1.250:47100`; `[type.ethlan]` chunk 1024, `chunk_interval` 40 ms. Csak az ethlan
  volt kijelölve; az ethwan (eddig F), az rtucsl és a rtumio `current.off`, a testlab kérésére.
- Kártya: 00-3, `ethlan/10.20.1.11`, `hw=MG-LgBGABZQRzFTMjQg`; kiinduló kép az F.
- Kép (sw_lan, csak app, 168660 B, bin MD5 `ecca70ab3b3952cd186920f245923eec`, commit
  `dfcea38`, `--no-tag-check`, aláírva): `own=6d3cb79480822e742802ad76ca963834`. A kérés:
  posta `20261206-120332-a590`; forrás
  `../szzs_sw_eth_ksz8863_lan/temp/padkep-2026-12-06/G/sw_lan_app.bin`.

**Menet és megfigyelések** (a szerver naplója, az R9 órája):

| Esemény | Időpont |
|---|---|
| szerver indul (testlab „mehet”, 12:06) | 12:06:31,270 |
| első poll + info (G) | 12:06:49,814 |
| erase | 12:06:49,817 |
| dl got=0 miss=165, küldés indul (165 darab) | 12:06:51,984 |
| dl got=128000 miss=40 | 12:06:56,983 |
| verify (újrakérés nélkül) | 12:06:58,565 |
| reboot | 12:06:59,106 |
| **st=run, FRISSITVE ? -> 6d3cb794…** (a poll előtt) | 12:07:25,873 |
| poll + info, majd még egy st=run | 12:07:25,873–874 |
| SWD-reset (testlab, `probe-rs reset`) | 12:12:18,850–20,030 |
| **st=run** (a poll előtt; FRISSITVE nincs, az MD5 nem változott) | 12:12:21,949 |
| poll + info, majd még egy st=run | 12:12:21,950–953 |
| szerver leáll (a testlab szavára) | 12:13:41,311 |

- Az erase–dl köz 2,17 s; a letöltés 6,6 s (40 ms/darab); reboot → st=run 26,77 s.
- Az SWD-reset vége → st=run kb. 1,9 s.
- Mindkét indulás után ugyanaz a minta, mint az E/F-nél: st=run, poll, info, még egy st=run.

**Eredmény:** a G frissítés sikeres. A st=run a frissítés után 26,77 s-mal a reboot után, az
SWD-reset után kb. 1,9 s-mal jött. Az idők különbségének elemzése (bootloader, watchdog):
testlab `docs/notes/2026-12-06-lan-g-boott.md`, a sw_lan dolga.

**Következmény:** szerveroldali változás nem kell. A tár (itt és az R9-en): ethlan current = G,
a többi `current.off`.
