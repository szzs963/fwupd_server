# Az rtucsl padpróbája: az RTUC_SLAVE saját frissítése MQTT-n (2026-12-05)

**Cél:** az rtucsl típus (RTUC_SLAVE, a WAN-kártyáján át MQTT-n) első frissítése valódi
eszközön; a siker jelzése (`st=run` az új MD5-tel) a szerver naplójában.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a `b2c4676`-tal azonos kód), `--data data/pad
  --debug`; pad-bróker 192.168.48.20:1883. `[type.rtucsl] chunk = 1024` (az rtuc
  `fwupdCHUNK_MAX`-a), az ütem a `[server]` alapértéke, 150 ms. Kijelölve: rtucsl = B,
  ethlan = D (a kártya már azon futott); rtumio, ethwan `current.off`.
- Eszköz: RTUC-0001, eszközazonosító 192.168.48.51 (a WAN-kártyája, TEST-M2, sw_wan
  1.4.0), `hw=MG-NwA0AAlRNTM5MzA1`.
- Képek (rtuc_slave 75c2610, mysc 1.22.2.dev.1, a pad-brókerre fordítva; a kérés:
  `../szzs_sw_rtuc_slave/temp/padkep-2026-12-05-mqtt/keres-testlab.md`):
  - A (kiinduló, SWD-n): `0.0.1-dev+unknown.padA`, own `664ef1ab1d11eab4fd9dc99d33f59ae7`;
  - B (a tárban, `--no-tag-check`, a MasterGood kulccsal aláírva):
    `0.0.1-dev+unknown.padB`, bin MD5 `9bc60bb3436afd376eb1f99380f6bf99`, 110272 B, own
    `d99fc18495b5232b69feb6834adc28cf`; a képben a pad-bróker (`strings`: 192.168.48.20).

**Menet és megfigyelések** (a szerver naplója, R9 `~/fwserver-2026-12-05c.out`):

- 15:22:18 a szerver indul (a testlab „mehet”-jére); 15:22:18,562 `hw=`, `erase`.
- 15:22:20,874 küldés indul (108 darab); 15:22:37,056 `verify` (a letöltés kb. 16 s);
  15:22:37,402 `reboot`.
- **15:23:05,677 `FRISSITVE ? -> d99fc184…` (v=0.0.1-dev+unknown.padB)**, 28,3 s-mal a
  reboot után. (`?`: a szerver indulása óta nem látott `run`-t az A-ról.)
- 15:23:07 a küldés vége; 15:25:07 a szerver leáll (a testlab szavára). Hiba, figyelmeztetés
  nem volt. A testlab szerint az eredmény az ő naplójukkal egyezik.

**Eredmény:** az RTUC_SLAVE MQTT-n, a WAN-kártyáján át frissül; 1024-es darabbal, 150 ms-os
ütemmel a 110 KB kb. 16 s alatt jön le, újrakérés nélkül; a siker `st=run`-nal megerősítve.

**Következmény:** nincs kódváltozás. A pad `config.toml`-ja `[type.rtucsl] chunk = 1024`-et
kapott (nincs gitben).
