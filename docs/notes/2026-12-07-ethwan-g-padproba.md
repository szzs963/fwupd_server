# sw_wan G padpróbája mindkét WAN-kártyán (2026-12-07)

**Cél:** a sw_wan G képét (`1.4.1-dev.16+gbeae508`) a pad-szerver mindkét WAN-kártyára
eljuttatja-e: a TEST-M2-re (az RTUC-0001 közvetítőjén át) és az RTUM_IO kártyájára. A sw_wan
kérése, a testlab mehet-je (posta -50a7, módosítva -9f12: mindkét kártya, a felhasználó kérése).

**Összeállítás:**

- Szerver: R9, `~/fwupd_server` (v0.1.0), adat `data/pad`, előtag `mg/fw`, `--debug`;
  napló `~/fwserver-2026-12-07.out`. Csak az `ethwan` bejelentve (chunk 512, ütem 150 ms).
- Kép: `szzs_sw_eth_ksz8863_wan/build_pad_g/sw_wan_app.bin`, fájl-MD5 752a7e73…, 166332 B,
  commit beae508; `fw_pack --no-tag-check` (a munkapéldány nem tiszta, a HEAD már 65e66f9),
  aláírva; a tárban `sw_wan-1.4.1-dev.16_G_app.bin`, own 1cc456843308fcada8f78dade9e6a585.
- Eszközök: 192.168.48.51 (TEST-M2, hw=MG-LgAqABZQRzFTMjQg, az F-ről), 192.168.48.71 (az
  RTUM_IO WAN-kártyája, hw=MG-WQA0AAlQR0JSNTcg; az RTUM_IO az `.mgE`-t futtatja).

**Menet és megfigyelések:**

| | .51 (RTUC-n át) | .71 (RTUM_IO) |
|---|---|---|
| dl, got=0 miss=325 | 15:52:01,416 | 15:52:01,457 |
| req | 1: 15:52:01,482, from=0, 325 darab | 1: 15:52:01,489, from=0, 325 darab |
| utolsó dl status | 15:52:46,351 got=152064 miss=28 | 15:52:46,201 got=151552 miss=29 |
| verify | nem jött | 15:52:50,614 |
| reboot | nem jött | nem jött |
| st=run, FRISSITVE | 15:53:21,123 | 15:53:20,174 |

- A szerver 15:51:58,786-kor indult; a két kártya azonnal kért. A dl status 5 s-onként jött,
  ~3,3 KB/s; a két kártya ugyanazt a darabsort kapta.
- Újrakérés egyiknél sem: a 325 darab elsőre megjött. 15:53:21,124: küldés vége.
- A .51 verify-ja a közvetítőn át most sem jött meg (mint az F-nél, 2026-12-05).
- A szerver 15:54:37-kor leállt (a testlab szavára). A testlab MQTT-naplója egyezik
  (`szzs_sys_testlab/docs/notes/2026-12-07-wan-g.md`).

**Eredmény:** sikeres; mindkét kártya a G-t futtatja (`v=1.4.1-dev.16+gbeae508`), a szerver
egy bejelentéssel két eszközt frissített, újrakérés nélkül.

**Következmény:** nincs kódváltozás. A tárban (itt és az R9-en) `ethwan/current` = G (a testlab
szerint maradhat), a többi típus `.off`.
