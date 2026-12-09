# A soros szállítás első padpróbája: szzs_sw_mbmc (2026-12-09)

**Cél:** a soros szállítás (D-012, a fwupd `protokoll_serial.md` „CLI-s port”) valódi eszközön
végig megy-e: a szerver a gazda szerepében, bróker nélkül, a konzollal közös porton frissíti a
SyncDAQforPowerGrid `szzs_sw_mbmc`-jét; a gazda alapértelmezett idői elegendők-e.

**Összeállítás:**

- Szerver: R1, a kötetről (`6b812cd`, 0.1.1-dev), `--debug`; adatgyökér
  `/media/wrkvol/Projects/satrax/SyncDAQforPowerGridProject/fw_data/pad` (a felhasználó
  jóváhagyásával létrehozva; `[broker]` nincs, előtag `sdaq/fw`); napló
  `~/fwserver-sdaq-2026-12-09a.out` (az R1-en).
- `[type.mbmc]`: `transport = "serial"`, `max_size = 0x3C000`, `chunk = 256`; a gazda idői az
  alapértékek. `[serial.mbmc1]`: `/dev/serial/by-id/usb-SEGGER_J-Link_000820102652-if00`
  (J-Link VCOM, `/dev/ttyACM0`), 115200 baud, `id = "mbmc-0001"`.
- Kulcs: az SDAQ saját Ed25519-kulcspárja (`…/SyncDAQforPowerGridProject/fw_keys/`, nyilvános
  `451af03b…a099`), az mbmc-be fordítva (`fw_pubkey.h`).
- Eszköz: SAMS70, v311-es kártya; a kártyán `0.0.1-dev` (A, own afe22b4e…), az mbmc
  munkamenete SWD-n írta. Próbakép: `B_0.0.1-dev+proba1_app.bin` (fájl-MD5 8519e761…,
  64492 B, csak app; mindkét kép 99ea997 + commitolatlan helyi változás), `fw_pack
  --no-tag-check --commit 99ea997`, aláírva; own ff0db9c5….

**Menet és megfigyelések:**

| idő | esemény |
|---|---|
| 13:04:50,55 | indulás; `noid` → a szerver `id mbmc-0001` |
| 13:04:51,01 | `st=run`, `hw=SDAQ-ADE4UzlUMzUxNDAyNTAwNQ`, v=0.0.1-dev |
| 13:04:51,31 | `erase`; 31 `busy` (≈11 s, a SAMS70 8 KB-os lépésekben töröl) |
| 13:05:02,28 | letöltés; 252 darab 13:05:02,6 – 13:06:18,6 (76 s) |
| 13:06:18,98 | `st=reboot` |
| 13:06:23,74 | `noid` (újraindult) → `id` |
| 13:06:24,05 | **FRISSITVE afe22b4e… → ff0db9c5… (v=0.0.1-dev+proba1)** |

- Darabonként a válaszidő (a `data` kiküldésétől az `ok`-ig) 0,286–0,310 s, medián 0,299 s
  (a mysc CLI 100 ms-os ciklusa és az írás); a `t_resp` (0,5 s) belefér. Ismétlés, CRC-hiba,
  figyelmeztetés nem volt; a konzol kiírásai nem zavartak.
- Átvitel ≈ 850 B/s (256 B-os darabbal, 115200 baudon).
- A `fw_pack` a `+`-os bemeneti fájlnevet elutasította (a kísérőfájl fájlnév-szabálya,
  félrevezető üzenettel); a képet `+` nélküli névre másolva csomagoltam (TODO.md).

**Eredmény:** a soros szállítás valódi eszközön végig működik; az alapértelmezett gazdaidők
megfelelnek, nem kellett állítani.

**Következmény:** a TODO padpróba-pontja lezárva (CHANGELOG `Verification`); új TODO: a
`fw_pack` és a `+`-os fájlnév. A szerver leállítva, a port szabad; a kártyán a B kép fut.

**Kiegészítés 2026-12-09:** az mbmc commitolta a képek forrását (posta -ac47): az A kép
(`0.0.1-dev`) forrása bájtra a `18b6bf4` (szzs_sw_mbmc, main), a B (`0.0.1-dev+proba1`) csak a
`strgSwVersion`-ben tér el, külön commitja nincs. A tárbeli kísérőfájl `commit` mezője a
csomagoláskor ismert `99ea997` maradt (próbakép, nem írjuk át). Az mbmc jegyzete: `b07a324`,
*docs/notes/2026-12-09-fwupd-padproba-v311.md*.
