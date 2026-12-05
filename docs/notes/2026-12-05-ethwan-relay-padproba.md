# Az ethwan padpróbája: a WAN-kártya frissítése az RTUC_SLAVE-en át (2026-12-05)

**Cél:** az RTUC-0001 WAN-kártyájának (ethwan) frissítése a gazdáján (RTUC_SLAVE)
közvetítve, MQTT-n; a siker jelzése (`st=run` az új MD5-tel) a szerver naplójában.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a `b2c4676`-tal azonos kód), `--data data/pad
  --debug`; pad-bróker 192.168.48.20:1883. `[type.ethwan] chunk = 512` (a gazda
  `fwupdRELAY_CHUNK_MAX`-a), az ütem a `[server]` alapértéke, 150 ms. Kijelölve: ethwan = B,
  ethlan = D (a kártya már azon futott); rtucsl és rtumio `current.off` (az rtucsl a
  rtuc_slave kérésére, hogy az RTUC ne kezdjen saját letöltésbe). Az RTUM_IO tápja ki volt
  kapcsolva, így az ethwan-bejelentést csak az RTUC-0001 kártyája kapta.
- Eszköz: az RTUC-0001 WAN-kártyája, eszközazonosító 192.168.48.51,
  `hw=MG-LgAqABZQRzFTMjQg`; kiinduló kép az A (sw_wan 1.4.0, own `41f437ba…`).
- Kép (sw_wan b598c70, a sw_wan kérése, a felhasználó jóváhagyta): B
  `1.4.1-dev.7+gb598c70`, fájl-MD5 `215c073b84afb0b4138a31c9ffa4c48e`, 166164 B, own
  `61f733268c954222db523b7901a9d4db`; `--no-tag-check`, a MasterGood kulccsal aláírva. A tárban
  `sw_wan-1.4.1-dev.7_app.bin` néven (a `fw_pack` a fájlnévben a `+`-t nem fogadja el). A
  képben nincs bróker (a gazda adja).

**Menet és megfigyelések** (a szerver naplója, R9 `~/fwserver-2026-12-05d.out`):

- 15:31:11 a szerver indul (a testlab „mehet”-jére); 15:31:14,140 `hw=`, `dl got=0
  miss=325` (`erase` status nem jött); 15:31:14,207 küldés indul (325 darab).
- A `dl` 5 s-onként, egyenletesen kb. 3,4 KB/s (512 B / 150 ms). 15:32:04 got=165652
  miss=1; 15:32:13,489 újrakérés (1 darab); 15:32:44,108 a küldés vége.
- `verify` és `reboot` status nem jött (a gazda a kártya újraindulása alatt nem szól).
- **15:32:44,553 `FRISSITVE ? -> 61f73326…` (v=1.4.1-dev.7+gb598c70)**: a `dl` utáni
  `run` az új MD5-tel. (`?`: a szerver indulása óta nem látott `run`-t az A-ról.)
- 15:34:45 a szerver leáll (a testlab szavára). Hiba, figyelmeztetés nem volt; a testlab
  szerint az eredmény az ő naplójukkal egyezik.

**Eredmény:** a WAN-kártya a gazdáján át frissül; 512-es darabbal, 150 ms-os ütemmel a
166 KB kb. 60 s alatt jön le (egy darab újrakéréssel), a siker a `dl` utáni `run`-ból
látszik.

**Következmény:** nincs kódváltozás. A pad `config.toml`-ja `[type.ethwan] chunk = 512`-t
kapott (nincs gitben). Az ethwan `current` minden ethwan kártyának szól (az RTUM-okénak is):
indítás előtt a kijelölést a testlabbal egyeztetni kell.
