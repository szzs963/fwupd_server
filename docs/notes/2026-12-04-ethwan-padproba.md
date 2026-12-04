# Padpróba: ethwan (WAN-kártya) frissítése a gazdán át (2026-12-04)

**Cél:** az `ethwan` típus (`bd9816f`) első próbája: a WAN-kártya p=2 frissítése a gazda
(rtum_io, közvetítő kép) MQTT-jén át, `reboot` status nélkül.

**Összeállítás:** R9 pad, a pad-bróker (192.168.48.20:1883, a `data/pad/config.toml`
belépésével). Eszközazonosító `192.168.48.71`, a kártya `hw=MG-WQA0AAlQR0JSNTcg`. Szerver:
develop `bd9816f`, `data/pad`; a `rtumio/current` a próbára `current.off`-ra félretéve
(csak az ethwan frissüljön). Kép: szzs_sw_eth_ksz8863_wan `build_pad_fwB`, A = own
`e423b711…` (SWD), B = 1.3.2-dev.5+gd3f182a.dirty, táblabeli md5
`4305b9c18aba8b34f37951fca4c4f28b`, 165 972 B, chunk 512, a közös kulccsal (`f620b462…`).

**Menet és megfigyelések:**

- Az első B-t (`c7e6404e…`) a sw_wan hibajavítás miatt lecserélte; a csere előtt a md5
  bájtsorrendje is tisztázódott: a sw_wan a táblában tárolt nyers bájtokat adta meg (16 bájt
  fordítva), a kártya a szabványos alakot jelenti, mint a `fw_pack`.
- 15:56:19-től a bejelentés `v=1.3.2-dev.5+gd3f182a.dirty`-vel ment: a kártya minden
  info-t elutasított (testlab: `infos=3, infoerr=3, reqs=0`), status és req nem jött;
  az `fw/#` 40 s-os figyelése csak a szerver info-ját mutatta.
- Ok: a fwupd a `v=`-t `caVer[24]`-be teszi (fwupd *src/core/fwupd_core.h*,
  *src/core/fwupd_v2.c* `prveParseInfo`), legfeljebb 23 karakter; a verzió 26 volt. A
  protokoll.md ezt nem írta le. A D-007 64 karaktert enged.
- Ugyanaz a kép `1.3.2-dev.5`-tel újracsomagolva, `current` átírva; a szerver újraindítás
  nélkül váltott (16:00:20 `kepvaltas`).
- 16:00:23 `hw=`, letöltés, 325 darab; 16:01:25 `verify`; 16:01:55 `FRISSITVE ? ->
  4305b9c1…` (`erase` és `reboot` status nem jött). A letöltés kb. 62 s, a kártya
  újraindulása kb. 30 s.

**Eredmény:** az ethwan frissítése a gazdán át sikeres; a `reboot` nélküli sikerfelismerés
működik. A régi md5 helyén `?` áll, mert az A `run` status-a a szerver indulása előtt ment ki.

**Következmény:** a fwupd `04587cd` a `v=` korlátot 47-re emelte (`fwupdVER_MAX`,
protokoll.md „info”; a 0.2.0-ig és a mostani padképekben 23). A `fw_pack` verziókorlátját
ehhez kell igazítani (64 → 47) — a felhasználó jóváhagyására vár. A `rtumio/current`
visszaállításáról a fwupd dönt.

**Kiegészítés 2026-12-04 16:30:** két további menet, ugyanazon a padon, a fwupd 47
karakteres `v=` korlátjával (fwupd `04587cd`, a 3. menetben `535753e`):

- 2. menet: A own `96600ad7…`, B `v=1.3.2-dev.12+gbbd1780.dirty` (27 karakter), md5
  `b992eef5…`, 166 076 B. 16:23:13 bejelentés, 16:23:16 letöltés (325 darab), 16:24:18
  `verify`, 16:24:48 `FRISSITVE`. A hosszú `v=` átment.
- A 2. menet előtt a testlab a régi B (`4305b9c1…`) töltését látta, pedig szerver nem futott
  (nincs folyamat; 65 s alatt 0 `fw/ethwan/info` a brókeren): a régi ajánlatot a gazda
  relay-e adta tovább.
- 3. menet: A3 own `c7e6d66f…`, B `v=1.3.2-dev.14+g8f28585.dirty`, md5 `647b22eb…`,
  166 180 B. 16:27:46 bejelentés, 16:27:48 letöltés, 16:28:37 `verify` (kb. 49 s, az előző
  kettő kb. 62 s), 16:29:07 `FRISSITVE`.

**Kiegészítés 2026-12-04 17:15:** az ethwan kiadott 1.4.0-ja és a gazda fwupd v0.3.0-s
próbája, ugyanazon a padon:

- 4. menet (ethwan 1.4.0): a kép a sw_wan `v1.4.0` annotált tagjéből (`b9802f6`),
  `git show v1.4.0:bin/v1.4.0/sw_wan-v1.4.0_app.bin`-nel kivéve; a munkapéldánybeli fájllal
  bájtra egyezett. A checkout nem volt tiszta, ezért `--commit <a tag commitja>
  --no-tag-check`-kel csomagolva. md5 `41f437ba…`, 166 148 B, chunk 512. 16:48:31
  bejelentés, 16:48:33 `hw=`, letöltés (325 darab), 16:49:51 `FRISSITVE ? -> 41f437ba…`.
  **Eltérés:** `verify` status most nem jött (a `dl` után közvetlenül `run`); az eredményt
  nem érinti, az ok a gazda továbbításában vagy az 1.4.0-ban lehet (sw_wan, fwupd).
- 5. menet (rtumio, a gazda fwupd v0.3.0-val): A own `e3e0e291…`, B `0.0.2-dev+unknown`,
  md5 `387c925e…`. 17:11:40 bejelentés, 17:11:41 `erase`, 17:11:43 letöltés, 17:12:38
  `FRISSITVE` (letöltés kb. 30 s, újraindulás kb. 25 s; `verify` és `reboot` status is jött).
- A szerver 17:13:04-kor (±1 s) leállt a testlab relay-lejárati próbájához; az utolsó
  info kb. 17:12:40-kor ment ki.
