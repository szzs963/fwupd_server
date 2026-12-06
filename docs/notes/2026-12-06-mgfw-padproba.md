# Az mg/fw topic-gyökér padpróbája a rtum_io-val (2026-12-06)

**Cél:** a többszintű topic-előtag (`a598d46`, szzs_sys_mqtt_protocol D-006) első próbája
valódi eszközzel: a szerver `mg/fw` előtaggal bejelent, kérést fogad, és a `status`-okat
feldolgozza (FRISSITVE). Egyben a régi `fw/`-s eszköz átvitele az új gyökérre.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a `a598d46`-tal azonos kód), `--data data/pad
  --debug`, az előtag parancssorból (`--prefix`), a `config.toml` nem változott. Pad-bróker
  192.168.48.20:1883; `[type.rtumio]` nincs, így chunk 512, ütem 150 ms. Csak a rtumio volt
  kijelölve; az ethlan, az ethwan és az rtucsl `current.off` (a testlab kérése).
- Eszköz: a pad RTUM_IO-ja, `rtumio/192.168.48.71`, `hw=MG-UgA4ABdRNTQ3NjQ0`; kiinduló kép a
  `0.0.2-dev+unknown` (md5 387c925e…, régi `fw/` gyökér).
- Képek (rtum_io develop `7f59a82`, fwupd develop `4b3a770`, `fwupdTOPIC_ROOT "mg/fw"`, csak
  app, 102384 B, pad-bróker a képben, `--no-tag-check`, aláírva; kérés: posta
  `20261206-154253-636d`, a testlab menete: testlab D-013, probe nélkül):

| | verzió | bin MD5 | own= |
|---|---|---|---|
| A | 0.0.1-dev+unknown.mgA | `f22b232b…` | `c0c69f67b59cab786206191abfaa9d74` |
| B | 0.0.2-dev+unknown.mgB | `2cd8a01c…` | `129f0e6bd8642198e31fc65d15cdf255` |

- Az első B (`0.0.2-dev+unknown`) verziója ütközött egy régebbi tárbeli képpel (a `fw_pack`
  nem írja felül); a rtum_io egyedi build-metaadattal fordította újra (`.mgA`, `.mgB`).

**Menet és megfigyelések** (a szerver naplója, az R9 órája):

1. kör, `--prefix fw`, current = A (napló `~/fwserver-2026-12-06c.out`):

| Esemény | Időpont |
|---|---|
| indítás | 15:48:47,220 |
| erase | 15:48:47,288 |
| dl got=0 miss=200 / küldés indul | 15:48:49,148 / ,212 |
| verify (újrakérés nélkül) | 15:49:19,178 |
| reboot | 15:49:19,482 |
| st=run (`mg/fw/...`, a testlab mosquitto_sub-ja) | 15:49:44,283 |
| leállítás | 15:51:27,395 |

- Az A st=run-ját a `fw` előtagú szerver nem látta (a naplóban nincs `mg/fw`), FRISSITVE
  sincs; utána `fw/` alatt status nem jött (testlab). Ez a várt [TÖRÉS].

2. kör, `--prefix mg/fw`, current = B (napló `~/fwserver-2026-12-06d.out`):

| Esemény | Időpont |
|---|---|
| indítás | 15:51:56,738 |
| erase | 15:51:56,807 |
| dl got=0 miss=200 / küldés indul | 15:51:58,702 / ,767 |
| verify (újrakérés nélkül) | 15:52:28,734 |
| reboot | 15:52:29,045 |
| **st=run, FRISSITVE ? -> 129f0e6b…** | 15:52:53,910 |
| még egy st=run | 15:52:56,808 |
| leállítás | 15:54:41,398 |

- A letöltés mindkét körben ~30 s (200 × 512 B, 150 ms); reboot → st=run 24,8–24,9 s.

**Eredmény:** a szerver `mg/fw` előtaggal hibátlanul dolgozik: feliratkozás, bejelentés, req,
minden status (`mg/fw/rtumio/<IP>/status`), FRISSITVE. Az átállás sorrendje bevált: az első
`mg/fw`-s képet a régi, `fw` előtagú szerver viszi fel, utána a szerver vált.

**Következmény:** szerveroldali változás nem kell. A pad RTUM_IO-ja már `mg/fw`-n van: a
pad-szervert mostantól rá `--prefix mg/fw`-vel kell indítani (vagy a `config.toml`-ban
átállítani, ha a pad többi eszköze is átállt). A tár (itt és az R9-en): rtumio current = mgB,
a többi `current.off`.
