# fwupd_server

A fwupd modul (`/media/wrkvol/Projects/fwupd`) szerveroldala: PC-oldali firmware-szerver,
Python 3-ban. Több projekt is használhatja, mindegyik a saját adatgyökerével (D-010,
D-011); az első a MasterGood. A MasterGoodnál: az MQTT-brókeren keresztül új firmware-t
juttat az eszközökre (RTUM_IO, RTUM_SWITCH, RTUC_SLAVE, RTUC_MASTER, a WAN-kártya),
eszköztípusonként saját topic-ágon; a közvetlen UDP-s eszközökre (a LAN-kártya) UDP-n
(D-009). Soros vonalon (USB-soros átalakítón) is frissít, maga a gazda szerepében,
bróker nélkül is (D-012; első: a SyncDAQforPowerGrid `szzs_sw_mbmc`-je).

A tervezett működés (a protokoll még alakul):

- a szerver időnként (pl. 60 s-onként, retain nélkül) bejelenti a legújabb
  firmware MD5-jét, méretét és verzióját;
- az eszköz, ha frissítenie kell, kérést küld, benne a hiányzó darabok listájával;
- a szerver a firmware-t darabolva (offset + MD5 a darabokban) körbe-körbe küldi,
  amíg kérés érkezik;
- az eszközök eszközönként saját topicon jelentik, hol tartanak;
- Ed25519-aláírás kerül a képre (a titkos kulcs a köteten, a fw_keys/ alatt, D-005;
  gitben soha).

A protokollt az eszközoldal tervezi, a közös fwupd modulban: `/media/wrkvol/Projects/fwupd/docs/protokoll.md`
(2. változat, `p=2`).

## Állapot

Fejlesztés alatt: a protokoll 2. változata (`p=2`, MQTT és UDP, Ed25519-aláírás) kész, a
MasterGood eszközein a padon és a Satrax-brókeren kipróbálva (*docs/notes/*). Az utolsó
kiadás: 0.1.0 (lásd `CHANGELOG.md`). 2026-12-06-ig `szzs_sw_fw_server` néven a MasterGoodProject
alatt élt (D-011).

## Felépítés

```
fwserver/   a szerver (python -m fwserver); a tools/ is ezt használja
tools/      fw_pack.py: kiadott kép a firmware-tárba; fw_e2e.py: próba eszköz nélkül
tests/      egységtesztek
docs/       leírások (firmware_tar.md: a firmware-tár), fejlesztési napló (docs/notes/)
data/       a szerver adatgyökere; NINCS gitben (lásd lent)
```

**Az adatgyökér** (DECISIONS.md D-003) a szerver minden adatát tartalmazza, rögzített
szerkezettel; alapértelmezésben a repó `data/` könyvtára, máshol a `--data` kapcsolóval:

```
<adatgyökér>/
├── config.toml   # bróker (cím, port, felhasználó, jelszó), küldési beállítások
├── firmware/     # a firmware-tár (docs/firmware_tar.md)
├── keys/         # fw_ed25519_public.hex: a nyilvános kulcs (D-005)
└── log/          # a frissítések naplója
```

A `data/` titkot tartalmaz (a bróker jelszavát, a képekben is): gitbe nem kerülhet, és a
tartalmát nem írjuk ki.

## Futtatás

Python 3.11 vagy újabb (`tomllib`). A `fw_pack`, a tesztek és a szerver is a pyca
`cryptography`-t használja az Ed25519-aláíráshoz (D-005; a rendszer `python3-cryptography`
csomagja is jó), a `fw_pack` a `git`-et is hívja; a szervernek a paho-mqtt is kell
(`requirements.txt`, DECISIONS.md D-004). A kötet noexec, ezért a virtuális környezet a
`$HOME` alatt van; gépenként egyszer (a végleges gépen a kihelyezés előtt, internet
mellett):

```sh
python3 -m venv ~/.venvs/fwupd_server
~/.venvs/fwupd_server/bin/pip install -r requirements.txt
```

Tesztek, a projekt gyökeréből:

```sh
python3 -B -m unittest discover -s tests
```

## Használat

**Kiadott kép a firmware-tárba** (a firmware-projekt kiadásakor, a tag tiszta
checkoutjából; részletek: `docs/firmware_tar.md`):

```sh
python3 -B /media/wrkvol/Projects/fwupd_server/tools/fw_pack.py --type rtumio --version 0.1.0 \
    --bin build/bin/rtum_io_app.bin \
    --out /media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/satrax/firmware \
    --key /media/wrkvol/Projects/satrax/MasterGoodProject/fw_keys/fw_ed25519_private.pem
```

A bejelentett verziót ezután kézzel kell kijelölni (`<tár>/<típus>/current`).

**A szerver** (részletek, beállítások: `docs/server.md`): az adatgyökérben kell egy
`config.toml` (minta: `config.example.toml`), majd a projekt gyökeréből:

```sh
~/.venvs/fwupd_server/bin/python -B -m fwserver [--data <adatgyökér>] [--debug]
```

Soros típushoz a felhasználónak írási joga kell legyen a portra (jellemzően a `dialout`
csoport).

**A verzió** egyetlen forrása a `fwserver/__init__.py` `__version__`-e (a `fw_pack` és a
`tools/` is ezt a csomagot használja); a szerver induláskor naplózza, a `--version` kiírja.

A többszörös futás ellen nem védekezik: egy eszköztípusra egyszerre csak egy
szerverpéldány futhat, erről az üzemeltetés gondoskodik (D-003).

## Függőségek

- paho-mqtt 2.x (`requirements.txt`; a 2.2.0-val kipróbálva).
- cryptography (pyca; `requirements.txt`; a 41.0.7-tel és az 51.0.0-val kipróbálva), az
  Ed25519-aláíráshoz (D-005).
- Az eszközoldal: a fwupd modul (`/media/wrkvol/Projects/fwupd`). A MasterGood eszközeinek
  firmware-projektjei (a képek forrásai): `/media/wrkvol/Projects/satrax/MasterGoodProject/` alatt a `szzs_sw_rtum_io`,
  `szzs_sw_rtum_switch`, `szzs_sw_rtuc_slave`, `szzs_sw_eth_ksz8863_wan`,
  `szzs_sw_eth_ksz8863_lan`; RTUC_MASTER: még nincs megnevezve.

## A MasterGood példányai (D-010, D-011)

| Példány | Bróker | Gép | Adatgyökér |
|---|---|---|---|
| pad | pad-bróker (R9) | R9, a kód rsync-kel felmásolt példánya: `~/fwupd_server` | ott `~/fwupd_server/data/pad`; a köteten a párja `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/pad` |
| Satrax | Satrax-bróker | R1, a kötetről | `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/satrax` |

A titkos kulcs: `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_keys/`. A MasterGood üzemeltetési szabályai (testlab, éles bróker):
`/media/wrkvol/Projects/satrax/MasterGoodProject/CLAUDE.md`.

## A SyncDAQ példányai (D-012, D-013)

A kulcs: `/media/wrkvol/Projects/satrax/SyncDAQforPowerGridProject/fw_keys/`. Az éles (Satrax) brókeren a szerver csak a felhasználó kifejezett kérésére indul.

| Példány | Szállítás | Gép | Adatgyökér |
|---|---|---|---|
| pad | soros (konzol, J-Link VCOM) | R1, a kötetről | `/media/wrkvol/Projects/satrax/SyncDAQforPowerGridProject/fw_data/pad` |
| Satrax | MQTT (`sdaq/fw`), a SAM9X60 közvetít | R1, a kötetről | `/media/wrkvol/Projects/satrax/SyncDAQforPowerGridProject/fw_data/satrax` |

## Dokumentáció

- `CHANGELOG.md` — változások verziónként
- `TODO.md` — teendők, ismert hibák, eldöntendő kérdések
- `DECISIONS.md` — tervezési döntések
- `docs/server.md` — a szerver működése, beállításai
- `docs/firmware_tar.md` — a firmware-tár, a kísérőfájl, a `fw_pack`
- `docs/notes/` — fejlesztési napló
