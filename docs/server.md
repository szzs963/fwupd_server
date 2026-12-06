# A szerver

A szerver az MQTT-brókeren át, illetve UDP-n (ha be van állítva) juttatja ki a
firmware-tárban kijelölt képeket. A
protokoll gazdája az eszközoldal, a közös fwupd modul: `/media/wrkvol/Projects/fwupd/docs/protokoll.md`, 2. változat
(`p=2`; a topicok, az üzenetek, az eszköz állapotgépe); ez a leírás csak a szerver működését és
beállításait írja le.

## Indítás

A projekt gyökeréből, a virtuális környezet Pythonjával (telepítés: `README.md`):

```sh
~/.venvs/fwupd_server/bin/python -B -m fwserver            # adatgyökér: ./data
~/.venvs/fwupd_server/bin/python -B -m fwserver --data DIR --debug
```

A verziót a `--version` írja ki, és az induló naplósor (`fw_server <verzió> indul; …`) is
tartalmazza.

Próbához, egy futó szerver mellett: `--store DIR` (más firmware-tár), `--prefix P`
(más topic-előtag), `--client-id ID` (más MQTT-azonosító); ezek felülírják a
`config.toml`-et. Ezeket használja a `tools/fw_e2e.py`.

**Aláírás** (D-005): ha az adatgyökérben van `keys/fw_ed25519_public.hex` (a nyilvános
kulcs, 64 kisbetűs hexa), a szerver minden képet betöltéskor ellenőriz, és aláíratlan vagy
rossz aláírású képet nem jelent be (a napló megmondja, miért). Az aláírást az `info`
`sig=` mezőjében küldi. Kulcsfájl nélkül nem ellenőriz; az induláskor a napló jelzi,
melyik eset áll fenn. Hibás kulcsfájlnál a szerver nem indul (kilépési kód 1).

Az eszköz MD5-ellenőrzésének próbájához: `--flip-byte OFFSET` (decimális vagy `0x…`) a
küldött kép adott bájtját átbillenti (XOR 0xFF), a bejelentett MD5 és a darabok MD5-je
az eredeti marad, a darab-CRC az átbillentett adatból számolódik. Az eszköznek a letöltés
végén el kell vetnie a képet (`bad why=md5`). A napló minden képbetöltéskor
figyelmeztet rá. Éles szerveren nem használható; alapértéke: ki.

Leállítás: Ctrl+C vagy `SIGTERM`. A kilépési kód 1, ha az adatgyökér vagy a
`config.toml` hiányzik vagy hibás.

## Működés

Eszköztípusonként (alapból a beépített MasterGood-típusok: `rtumio`, `rtumsw`, `rtucsl`,
`ethwan`, `ethlan`; más projekt típusai: lent, „Más projekt eszköztípusai”; az UDP-s típus
eltéréseit lásd lent, „UDP”):

- **Bejelentés:** `info_interval`-onként (60 s) újraolvassa a `<típus>/current`-et, és
  ha van érvényes kép, elküldi az `info`-t (QoS 0, retain nélkül). Ha nincs kapcsolat
  (pl. induláskor), 1 s múlva újrapróbálja, nem vár egy teljes periódust. A `current`
  változását így legfeljebb egy perc alatt követi. Ha a `current` hiányzik, a típusra
  nem jelent be semmit; ha hibás, vagy a kép nem tölthető be, szintén nem, és ezt
  figyelmeztetésként naplózza. Új kép betöltésekor a régi képre gyűjtött kérések
  elvesznek.
- **Betöltés:** a kísérőfájlt és a képet a `fw_pack`-kal azonos kód ellenőrzi
  (tábla, MD5, hossz); a kiküldött bájtokat a szerver maga is újraellenőrzi.
- **Üzenetek:** mind szöveg, `p=2`-vel kezdődik, a mezők sorrendje kötött. Más
  változatú, ismeretlen vagy hiányzó mezős, rossz sorrendű üzenetet a szerver eldob és
  naplóz.
- **Kérés (`req`, QoS 1):** egy ablakra szól (`from=` az első darab indexe, `miss=` a
  bittérkép, 1–64 bájt). Csak az aktuális kép MD5-jére és a típus `chunk`-jával fogadja
  el; ha a `from` vagy a bittérkép egy egész bájtja a képen túlra mutat, eldobja és
  naplózza. Az ablak hiányzó darabjai a típus „küldendő” halmazába kerülnek; több
  eszköz kérései ugyanoda.
- **Küldés (`data`, QoS 0):** a halmazból index szerint körbe-körbe, `chunk_interval`-
  onként egy darab (alapérték: 512 B / 150 ms, típusonként állítható):
  `p=2 img=<az MD5 első 8 hexája> i=<index> crc=<8 hexa> d=<Base64>`. A CRC-32/MPEG-2
  (`fwserver/crc.py`) a teljes MD5-re, az offsetre (LE4), a hosszra (LE2) és az adatra
  számolódik. Ha nincs kapcsolat, nem küld, és a darab a halmazban marad. Lemaradás
  után nem pótol gyorsabb ütemben.
- **A küldés vége:** ha a halmaz kiürült, és `idle_timeout`-ig (30 s) nem jött kérés.
- **Állapot (`status`):** naplózza az eszközök állapotváltásait. Külön jelzi:
  - `FRISSITVE <régi md5> -> <új md5>`: a `reboot` után az új MD5-tel jött `run`; ha
    `reboot` nem jön (az `ethwan` gazdája a kártya újraindulása alatt nem szól), a letöltés
    (`dl`) utáni `run` az új MD5-tel; ha ilyenkor a régivel fut, figyelmeztetés;
  - hibát, ha a `reboot` után más MD5-tel jelentkezik, vagy `reboot_timeout`-ig
    (120 s) nem jelentkezik (az eszköz lehet, hogy csak SWD-vel javítható);
  - figyelmeztetést, ha `erase` / `dl` / `verify` állapotban `stuck_timeout`-ig
    (120 s) nincs előrehaladás;
  - a `bad` jelentést az okával;
  - a hardverazonosítót (`hw=`), amikor egy eszköznél először látja, és figyelmeztetést
    (`HARDVERCSERE`), ha ugyanazon az eszközazonosítón új `hw=` jelenik meg.

A többszörös futás ellen a szerver nem védekezik (DECISIONS.md D-003).

## UDP

A `transport = "udp"` típus (első: `ethlan`, a LAN-kártya) a protokoll UDP-keretezését
beszéli (`/media/wrkvol/Projects/fwupd/docs/protokoll_udp.md`, fwupd D-008;
DECISIONS.md D-009): `FWU <fajta> <típus>/<eszközazonosító>[ <üzenet>]`. A szerver egy
socketen fogad (`[udp] bind`), ugyanabban a folyamatban, mint az MQTT. Eltérések:

- **Nincs bejelentés MQTT-n**, és a típus topicjaira nem iratkozik fel. Az eszköz kérdez
  (`poll`); ha a típusnak van képe, az `info` a feladó címére (IP, port) megy, különben
  nincs válasz.
- **Eszközönként külön küldendő halmaz és ütem** (`chunk_interval` eszközönként); a
  `data` a legutóbbi datagram feladójának megy (ha a cím változik, a napló jelzi). A
  küldés vége eszközönként, `idle_timeout` után.
- **Kettőzés** (a LAN-kártya PRP-lite, minden datagram jellemzően kétszer jön): a
  kettőzött `req` nem okoz kétszeres küldést (halmaz), egy eszköznek 1 s-on belül
  legfeljebb egy `info` megy, a kettőzött `status` egyszer naplózódik.
- **Nem aktuális képre szóló `req`:** `info` megy rá az aktuális képpel (letöltés közben
  nincs `poll`, az eszköz ebből tudja meg, hogy a kép változott).
- **Eldobja és naplózza:** a `req`-et, ha az `id=` nem a keret azonosítója, vagy ha a
  leghosszabb `data`-datagram 1472 B-nál hosszabb lenne (1024-es darabbal az azonosító
  így legfeljebb kb. 49 karakter); a hibás keretet; a nem engedélyezett forrást
  (`allow`, `require_src_port`; forrásonként egyszer naplózva). Nem UDP-s típus
  datagramját csendben eldobja (`--debug`-gal naplózza).
- **Forráscím:** ha az eszközazonosító IP-cím (`ethlan`: a kártya fix IP-je), és nem
  egyezik a feladó IP-jével, figyelmeztet (NAT vagy hibás beállítás), de válaszol.
- **`poll` a `reboot` után:** életjel, de nem siker (a bootloader a régi képre is
  visszaállhatott; fwupd `protokoll.md` „status”). A napló egyszer jelzi („él …, az új kép
  még nincs megerősítve”); `reboot_timeout` után hiba helyett figyelmeztetés jön, és egy
  későbbi `run` az új MD5-tel még `FRISSITVE`. `poll` nélkül a hiba marad.
- **`--debug`:** minden beérkezett datagram hexában, a `poll` és a kiküldött `info` is.
- A `status` ugyanúgy naplózódik, mint MQTT-n (`FRISSITVE`, `HARDVERCSERE` stb.).

## Beállítások: `<adatgyökér>/config.toml`

Minta: `config.example.toml`. **A fájl a bróker jelszavát tartalmazza**: gitben nincs,
a tartalmát nem írjuk ki. Ismeretlen kulcs vagy rossz típus hibát ad.

| Kulcs | Alapérték | Jelentés |
|---|---|---|
| `[broker] host` | kötelező | a bróker címe |
| `port` | 1883 | |
| `username`, `password` | üres | üres felhasználónévvel nincs hitelesítés |
| `client_id` | `fw_server` | |
| `keepalive` | 60 | s |
| `tls`, `ca_file` | `false`, üres | TLS; üres `ca_file`-lal a rendszer tanúsítványai |
| `[server] topic_prefix` | `fw` | a topicok eleje: `<prefix>/<típus>/...`; több szintű is lehet: a MasterGoodé `mg/fw` (szzs_sys_mqtt_protocol D-006); az eszközök fwupd-jének `fwupdTOPIC_ROOT`-jával egyeznie kell |
| `info_interval` | 60.0 | s, a bejelentés periódusa |
| `chunk` | 512 | darabméret: 32, 64, 128, 256, 512 vagy 1024 |
| `chunk_interval` | 0.15 | s két darab között, eszköztípusonként |
| `idle_timeout` | 30.0 | s kérés nélkül a halmaz kiürülése után |
| `stuck_timeout` | 120.0 | s előrehaladás nélkül: figyelmeztetés |
| `reboot_timeout` | 120.0 | s a `reboot` és a `run` között: hiba |
| `[type.<típus>] chunk`, `chunk_interval` | a `[server]` értéke | eszköztípusonként eltérő darabméret és ütem (DECISIONS.md D-006) |
| `[type.<típus>] transport` | `mqtt` | `udp`: a típus UDP-n megy (kell hozzá `[udp]`; `chunk` legfeljebb 1024) |
| `[type.<típus>] max_size` | a beépített tábla (`rtumio`, `rtumsw`, `rtucsl`: 0x40000; `ethwan`, `ethlan`: 0x3c000) | a legnagyobb kép bájtban; nem beépített típusnál kötelező |
| `[server] device_types` | üres: a beépített és a `max_size`-zal megadott típusok | a kiszolgált típusok listája, pl. `["xysens"]` |
| `[udp] bind` | nincs (nincs UDP) | `"cím:port"`, pl. `"0.0.0.0:47100"`; alapértelmezett port nincs |
| `[udp] allow` | üres: bármi | forráshálózatok listája, pl. `["10.0.0.0/8"]` |
| `[udp] require_src_port` | `false` | `true`: csak a szerver portjáról küldött datagram (a LAN-kártya P-ről P-re küld; NAT mögött nem használható) |

A `chunk` egy kép kiszolgálása közben nem változik: a szerver induláskor olvassa be.

## Próba eszköz nélkül: `tools/fw_e2e.py`

Elindítja a szervert `fwtest` előtaggal, egy ideiglenes adatgyökérrel (a `config.toml`
linkelve, egy eldobható Ed25519-kulcspár) és egy ezzel aláírt mesterséges képpel, és
egy eszközt játszik: `info` → `req` (ablakos) → `data` (CRC és MD5 ellenőrzése, az első
körben minden 5. darab szándékosan eldobva) → `verify` → `reboot` / `run`. Sikeres, ha a
kép hibátlan, és a szerver naplózza a frissítést (kb. 10 s).

```sh
~/.venvs/fwupd_server/bin/python -B tools/fw_e2e.py [--data DIR] [--drop N] [--size B]
```

`--udp [--port P]`: ugyanez UDP-n, `ethlan` típusként, a 127.0.0.1-en (`allow`
127.0.0.0/8); brókert nem használ (a generált `config.toml` egy nem használt címet ad meg,
a szerver kapcsolódási figyelmeztetései ezért várhatók). Az eszköz `poll`-lal kezd, és
minden datagramot kétszer küld, mint a PRP-s kártya. A kimenet a legnagyobb kapott
datagramot is mutatja (`max_dgram`).

A kép szándékosan mesterséges: a valódi kép a bróker jelszavát is viszi, és aki a
`data` topicra feliratkozik, megkapja. Az első eredmény:
`docs/notes/2026-12-02-e2e-proba.md`.

## Napló

A konzolra és a `<adatgyökér>/log/fw_server.log`-ba (1 MB, 5 régi példány). A
`--debug` minden kérést és `dl` jelentést is naplóz, MQTT-n minden beérkező `status`-t
nyersen (`mqtt rx <topic> <szöveg>`), a megismételtet is (pl. a két `st=run` induláskor).

## Felépítés

| Modul | Feladat |
|---|---|
| `fwserver/__main__.py` | indítás, MQTT (paho-mqtt), UDP-socket, napló |
| `fwserver/core.py` | a szerver logikája MQTT és socket nélkül (tesztelhető) |
| `fwserver/protocol.py` | az üzenetek felépítése és feldolgozása |
| `fwserver/crc.py` | CRC-32/MPEG-2 |
| `fwserver/config.py` | a `config.toml` beolvasása és ellenőrzése |
| `fwserver/store.py` | a firmware-tár: `current`, a kép betöltése |
| `fwserver/image.py`, `sidecar.py` | a kép és a kísérőfájl ellenőrzése (a `fw_pack`-kal közös); mesterséges kép próbához |
| `tools/fw_e2e.py` | próba a valódi brókeren, eszköz nélkül |

## Más projekt eszköztípusai

A szerver nem csak a MasterGood eszközeit szolgálhatja ki: egy másik projekt a saját
adatgyökerével (D-003, D-010) és a saját típusaival fut, kódváltozás nélkül. Feltétel, hogy
az eszközök a fwupd modult használják (`p=2`, MQTT vagy UDP), és a képük a mysc
bootloaderének programinformációs tábláját hordozza (*docs/firmware_tar.md*).

```toml
[server]
topic_prefix = "xy/fw"         # a projekt gyökere; egyezzen az eszközök fwupdTOPIC_ROOT-jával
device_types = ["xysens"]      # csak ezeket szolgálja ki (a MasterGood-tipusokat nem)

[type.xysens]
max_size = 0x20000             # a tipus app-teruletenek merete (a firmware linker-leirasa)
chunk    = 512
```

- A típusnév egy topic-szint és egy könyvtárnév: `[a-z0-9]`, 1–16 karakter.
- A képet a `fw_pack` ugyanazzal a mérettel csomagolja: `--type xysens --max-size 0x20000`.
- A projektnek saját Ed25519-kulcspár kell; a nyilvános fele az adatgyökér `keys/`-ében.

