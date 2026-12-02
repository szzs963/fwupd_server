# szzs_sw_fw_server

PC-oldali firmware-szerver, Python 3-ban: az MQTT-brókeren keresztül új firmware-t
juttat az eszközökre (RTUM_IO, RTUM_SWITCH, RTUC_SLAVE, RTUC_MASTER),
eszköztípusonként saját topic-ágon.

A tervezett működés (a protokoll még alakul):

- a szerver időnként (pl. 60 s-onként, retain nélkül) bejelenti a legújabb
  firmware MD5-jét, méretét és verzióját;
- az eszköz, ha frissítenie kell, kérést küld, benne a hiányzó darabok listájával;
- a szerver a firmware-t darabolva (offset + MD5 a darabokban) körbe-körbe küldi,
  amíg kérés érkezik;
- az eszközök eszközönként saját topicon jelentik, hol tartanak;
- később Ed25519-aláírás kerül a képre (a titkos kulcs csak a kiadó gépen van,
  gitben soha).

A protokollt az eszközoldal tervezi: `../szzs_sw_rtum_io/docs/`. A topicnevek még
nincsenek eldöntve.

## Állapot

Fejlesztés alatt: kész a `tools/fw_pack.py` (a firmware-tár feltöltése), maga a
szerver még nincs. Kiadás még nem volt (lásd `CHANGELOG.md`).

## Felépítés

```
fwserver/   a szerver és az eszközök közös kódja (a kép ellenőrzése, a kísérőfájl)
tools/      fw_pack.py: kiadott kép elhelyezése a firmware-tárban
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
├── keys/         # 2. fázis: Ed25519
└── log/          # a frissítések naplója
```

A `data/` titkot tartalmaz (a bróker jelszavát, a képekben is): gitbe nem kerülhet, és a
tartalmát nem írjuk ki.

## Futtatás

Python 3.11 vagy újabb (`tomllib`), külső csomag nélkül; a `fw_pack` a `git`-et is
hívja. A kötet noexec, ezért `python3 -B`-vel:

```sh
python3 -B -m unittest discover -s tests     # a projekt gyökeréből
```

A szerver függőségei (MQTT-kliens) a szerver kódjával együtt kerülnek ide.

## Használat

**Kiadott kép a firmware-tárba** (a firmware-projekt kiadásakor, a tag tiszta
checkoutjából; részletek: `docs/firmware_tar.md`):

```sh
python3 -B <fw_server>/tools/fw_pack.py --type rtumio --version 0.1.0 \
    --bin build/bin/rtum_io_app.bin --out <fw_server>/data/firmware
```

A bejelentett verziót ezután kézzel kell kijelölni (`<tár>/<típus>/current`).

A szerver még nincs. A többszörös futás ellen nem védekezik: egy eszköztípusra
egyszerre csak egy szerverpéldány futhat, erről az üzemeltetés gondoskodik (D-003).

## Függőségek

- Az eszközök firmware-projektjei (a firmware-képek forrásai és a protokoll
  eszközoldala): `../szzs_sw_rtum_io`, `../szzs_sw_rtum_switch`,
  `../szzs_sw_rtuc_slave`; RTUC_MASTER: még nincs megnevezve.

## Dokumentáció

- `CHANGELOG.md` — változások verziónként
- `TODO.md` — teendők, ismert hibák, eldöntendő kérdések
- `DECISIONS.md` — tervezési döntések
- `docs/` — leírások; `docs/notes/` — fejlesztési napló
