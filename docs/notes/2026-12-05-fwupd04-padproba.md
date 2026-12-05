# A fwupd 0.4 előzetesének padpróbája az RTUC-0001-en: rtucsl, majd ethwan E és F (2026-12-05)

**Cél:** a fwupd develop (`c6444f5`, a 0.4.0 előzetese) próbája a szerver felől: az RTUC
saját frissítése MQTT-n (rtucsl), majd a WAN-kártyáé a gazdáján át (ethwan, két alkör); a
státuszok időbélyege, és a siker (`st=run` az új MD5-tel) a szerver naplójában.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a `b2c4676`-tal azonos kód), `--data data/pad
  --debug`; pad-bróker 192.168.48.20:1883. rtucsl: chunk 1024; ethwan: chunk 512; az ütem
  mindkettőnél a `[server]` alapértéke, 150 ms. Egyszerre csak a soron levő típus volt
  kijelölve; az ethlan is `current.off` (a testlab kérésére).
- Eszköz: RTUC-0001, eszközazonosító 192.168.48.51; az RTUC `hw=MG-NwA0AAlRNTM5MzA1`, a
  WAN-kártyája (TEST-M2) `hw=MG-LgAqABZQRzFTMjQg`. Az RTUM_IO-nak nem volt tápja.
- Képek (mind `--no-tag-check`, a MasterGood kulccsal aláírva; a kérés:
  `../szzs_sw_rtuc_slave/temp/padkep-2026-12-05-fwupd04/keres-testlab.md`):

| típus | | verzió | commit | bin MD5 | len | own= |
|---|---|---|---|---|---|---|
| rtucsl | A (SWD-n) | 0.0.1-dev+unknown.fw04A | 439dfc9 | `150ef220…` | — | `d9327bb5…` |
| rtucsl | B | 0.0.1-dev+unknown.fw04B | 439dfc9 | `d2bfb4a2…` | 110440 | `b43a53fa03870e02b4bef534fcfe27b5` |
| ethwan | B (kiinduló) | 1.4.1-dev.7+gb598c70 | b598c70 | `215c073b…` | 166164 | `61f733268c954222db523b7901a9d4db` |
| ethwan | E | 1.4.1-dev.9+g2bed671 | 2bed671 | `f92bc711…` | 166332 | `eeaba6f497a93516006b6af9c72c506d` |
| ethwan | F | 1.4.1-dev.10+ga4e2eaf | a4e2eaf | `616b1158…` | 166332 | `d2cbb912c01440d6987ae00da99d78ec` |

  Az rtucsl B képében a pad-bróker (`strings`: 192.168.48.20, és 10.20.1.250). A sw_wan
  képében nincs bróker (a gazda adja).

**Menet és megfigyelések** (a szerver naplója, R9 `~/fwserver-2026-12-05f.out`, az R9 órája):

1. **rtucsl A → B** (a testlab „mehet”-jére; a szerver 17:05:41-kor indult): `erase`
   17:05:41,671; `dl got=0 miss=108` 17:05:43,928 (**az erase–dl köz 2,26 s**); küldés
   17:05:43,990; `verify` 17:06:00,203 (a letöltés 16,2 s, újrakérés nélkül); `reboot`
   17:06:00,553; **17:06:28,851 `FRISSITVE ? -> b43a53fa…`** (28,3 s-mal a reboot után).
   Hogy induláskor hány `st=run` jött: a szerver MQTT-n csak az állapotváltást naplózta,
   ezt a testlab mosquitto_sub-naplója adja (lásd Következmény).
2. **ethwan B → E:** current = E 17:07:28 (rtucsl `.off`), a szerver 17:07:41,632-kor vette
   át; `dl got=0 miss=325` 17:07:44,316 (`erase` nem jött); küldés 17:07:44,383 (325 ×
   512 B, kb. 3,4 KB/s); `verify` 17:08:33,321 (**a letöltés 49 s, újrakérés nélkül**;
   délután, a 0.3.0-s gazdán 60 s, egy újrakéréssel, és `verify` nem jött); `reboot` nem
   jött; **17:09:04,399 `FRISSITVE ? -> eeaba6f4…`** (31,1 s-mal a verify után).
3. **ethwan E → F:** current = F 17:11:19, a szerver 17:11:41,634-kor vette át; `dl got=0
   miss=325` 17:11:44,075; küldés 17:11:44,142; az utolsó `dl` 17:12:29,011 (got=152576
   miss=27), az utolsó `req` kb. 17:12:33 (a „kuldes vege 30 s ota nincs req” 17:13:03,114);
   **`verify` ebben az alkörben nem jött**, `reboot` sem; **17:13:03,630 `FRISSITVE eeaba6f4…
   -> d2cbb912…`** (kb. 30,5 s-mal az utolsó req után).
4. A szerver 17:15:37-kor leállt (a testlab szavára). Az egyetlen WARNING a kért rtucsl-
   kikapcsolás (17:07:41, „a bejelentes leall”); ERROR nem volt.

**Eredmény:** mindhárom frissítés sikeres, `st=run`-nal megerősítve. Az RTUC saját képe
1024-es darabbal 16,2 s alatt, a WAN-kártyáé a gazdán át 512-es darabbal kb. 49 s alatt jön
le, újrakérés nélkül. A szektoronkénti törlés az rtucsl-nél 2,26 s erase–dl közt ad. A
WAN-kártya `verify` státusza a gazdán át az E-alkörben megjött, az F-alkörben nem (az ok a
gazda vagy a kártya oldalán keresendő; jelezve a rtuc_slave-nek).

**Következmény:** a szerver `--debug`-gal ezentúl minden MQTT-status-t nyersen naplóz
(`4415b2b`; ezen a próbán még nem futott, a testlab kérésére mérés közben nem cseréltük). A
tár (itt és az R9-en): ethwan = F; rtucsl, ethlan, rtumio `current.off`. Indítás előtt a
kijelölést a testlabbal egyeztetni kell (az ethwan current az RTUM_IO kártyájának is szól).
