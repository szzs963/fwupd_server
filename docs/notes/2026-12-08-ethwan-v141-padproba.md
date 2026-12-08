# sw_wan v1.4.1 (kiadott) padpróbája mindkét WAN-kártyán (2026-12-08)

**Cél:** a sw_wan első fwupd-s kiadását (v1.4.1) a pad-szerver mindkét WAN-kártyára
eljuttatja-e, G-ről (`1.4.1-dev.16+gbeae508`). A sw_wan kérése (posta -c69e), a testlab
mehet-je (-63f2).

**Összeállítás:**

- Szerver: R9, `~/fwupd_server` (v0.1.0), adat `data/pad`, előtag `mg/fw`, `--debug`;
  napló `~/fwserver-2026-12-08.out`. Csak az `ethwan` bejelentve (chunk 512, ütem 150 ms).
- Kép: `szzs_sw_eth_ksz8863_wan/bin/v1.4.1/sw_wan-v1.4.1_app.bin`, fájl-MD5 6bcdf6e2…,
  166316 B, commit 6975076 (tag `v1.4.1`). **Kiadásként csomagolva, tagellenőrzéssel:** a
  sw_wan munkapéldánya nem volt tiszta (`CMakeLists.txt` módosítva), ezért a `fw_pack
  --repo` a v1.4.1 tag tiszta klónjára mutatott (a scratchpadben); aláírva; own
  d0aebde7ac1c251cd511a1150ee218aa.
- Eszközök: 192.168.48.51 (TEST-M2, hw=MG-LgAqABZQRzFTMjQg, az RTUC-0001 közvetítőjén át),
  192.168.48.71 (az RTUM_IO WAN-kártyája, hw=MG-WQA0AAlQR0JSNTcg); mindkettő a G-ről.

**Menet és megfigyelések:**

| | .51 (RTUC-n át) | .71 (RTUM_IO) |
|---|---|---|
| dl, got=0 miss=325 | 09:05:59,876 | 09:05:59,752 |
| req | 1: 09:05:59,942, from=0, 325 darab | 1: 09:05:59,819, from=0, 325 darab |
| verify | 09:06:49,238 | 09:06:49,187 |
| reboot | nem jött | nem jött |
| st=run, FRISSITVE | 09:07:20,304 | 09:07:18,261 |

- A szerver 09:05:57,04-kor indult, a kártyák ~3 s múlva kértek. Újrakérés egyiknél sem;
  09:07:19,262: küldés vége.
- **A .51 verify-ja most a közvetítőn át is megjött** (az F-nél és a G-nél nem jött).
- A szerver 09:07:28-kor leállt (a testlab kérése szerint a végén).

**Eredmény:** sikeres; mindkét kártya a v1.4.1-et futtatja (`v=1.4.1 md5=d0aebde7…`),
újrakérés nélkül.

**Következmény:** nincs kódváltozás. A tárban (itt és az R9-en) `ethwan/current` = 1.4.1 (a
kártyák ezen maradnak), a többi típus `.off`.
