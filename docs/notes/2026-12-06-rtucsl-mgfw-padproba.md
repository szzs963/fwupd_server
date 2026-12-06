# Az RTUC_SLAVE átállása az mg/fw gyökérre, padon (2026-12-06)

**Cél:** az RTUC-0001 (RTUC_SLAVE és a mögötte lévő WAN-kártya) átvitele a régi `fw/`
gyökérről az `mg/fw`-re (szzs_sys_mqtt_protocol D-006), és a közvetítő `mg/fw/ethwan/...`
topicjainak igazolása. A felhasználó kérése; az rtum_io átállása után
(`2026-12-06-mgfw-padproba.md`).

**Összeállítás:**

- Szerver: az R9-en (`a598d46`), `--data data/pad --debug`, az előtag parancssorból; pad-bróker
  192.168.48.20; `[type.rtucsl] chunk = 1024`, ütem 150 ms. Mindegyik lépésben csak a
  megnevezett típus volt kijelölve.
- Eszköz: RTUC-0001, `rtucsl/192.168.48.51`, `hw=MG-NwA0AAlRNTM5MzA1`; kiinduló kép a fw04B
  (`b43a53fa…`, `fw/`). WAN-kártyája: `ethwan/192.168.48.51`, `hw=MG-LgAqABZQRzFTMjQg`, F
  (`1.4.1-dev.10+ga4e2eaf`, own `d2cbb912…`).
- Képek (rtuc_slave develop `2788af5`, fwupd 0.5.0, `fwupdTOPIC_ROOT "mg/fw"`, csak app,
  110464 B, pad-bróker, `--no-tag-check`, aláírva; kérés: posta `20261206-164025-4b7b`,
  testlab `20261206-164021-e5cc`):

| | verzió | bin MD5 | own= |
|---|---|---|---|
| A | 0.0.1-dev+unknown.mgA | `e0fa92a3…` | `1574eb40daaa45c85711c441925cdf2c` |
| B | 0.0.1-dev+unknown.mgB | `a04b1c0e…` | `33c83ab42a4b7cd18a620e61e7f67388` |

**Menet és megfigyelések** (a szerver naplói az R9-en, R9 óra):

| Lépés | napló | erase | verify | reboot | st=run |
|---|---|---|---|---|---|
| 1. `--prefix fw`, fw04B → A | `~/fwserver-2026-12-06f.out` | 16:41:28,565 | 16:41:47,135 | 16:41:47,480 | 16:42:15,775 (`mg/fw`, testlab) |
| 2. `--prefix mg/fw`, A → B | `~/fwserver-2026-12-06g.out` | 16:43:04,644 | 16:43:23,173 | 16:43:23,519 | **16:43:51,794, FRISSITVE** |

- A letöltés mindkét körben 108 × 1024 B, ~16 s, újrakérés nélkül; reboot → st=run 28,3 s.
- 3. lépés (`--prefix mg/fw`, csak ethwan = F, az RTUM_IO áramtalanítva, mert a WAN-kártyáján
  1.4.0 fut; `~/fwserver-2026-12-06h.out`): 16:44:47,111 `mg/fw/ethwan/192.168.48.51/status`
  st=run v=F a közvetítőn át; ~70 s alatt (két info) req/erase nem jött; leállítva 16:45:57.

**Eredmény:** az RTUC-0001 és a WAN-kártyája `mg/fw`-n van; a frissítés és a közvetítő az új
gyökéren hibátlan. A sorrend (első `mg/fw`-s kép a `fw` előtagú szerverrel) itt is bevált.

**Következmény:** szerveroldali változás nem kellett. A padon a MasterGood MQTT-s eszközei
(RTUM_IO, RTUC_SLAVE, a WAN-kártyák) mind `mg/fw`-n vannak: a pad-szerver `config.toml`-jában
a `topic_prefix` átállítható `mg/fw`-re (a felhasználó szavára). A tár (itt és az R9-en):
minden típus `current.off`.
