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

Fejlesztés alatt: csak a projektváz létezik, programkód még nincs. Kiadás még nem
volt (lásd `CHANGELOG.md`).

## Felépítés

```
docs/   leírások (firmware_tar.md: a firmware-tár), fejlesztési napló (docs/notes/)
```

A forráskönyvtár szerkezete a programkóddal együtt készül.

## Futtatás

Még nincs mit futtatni. Python 3; a függőségek (MQTT-kliens) és a futtatás módja
a programkóddal együtt kerül ide.

## Használat

Még nincs. Nyitott kérdés, honnan veszi a szerver a firmware-eket és hol tartja a
bróker adatait, a kulcsokat (lásd `TODO.md`).

## Függőségek

- Az eszközök firmware-projektjei (a firmware-képek forrásai és a protokoll
  eszközoldala): `../szzs_sw_rtum_io`, `../szzs_sw_rtum_switch`,
  `../szzs_sw_rtuc_slave`; RTUC_MASTER: még nincs megnevezve.

## Dokumentáció

- `CHANGELOG.md` — változások verziónként
- `TODO.md` — teendők, ismert hibák, eldöntendő kérdések
- `DECISIONS.md` — tervezési döntések
- `docs/` — leírások; `docs/notes/` — fejlesztési napló
