# Döntések

Szabályok: `/media/wrkvol/Projects/claude/common/feljegyzesek.md`.
A bejegyzések csak bővülnek; egy döntés megváltozásakor új bejegyzés készül.

<!--
## D-001: <a döntés tárgya> (ÉÉÉÉ-HH-NN)

**Állapot:** elfogadva; a tár helye (NAS-megosztás) leváltva: D-003

**Helyzet:**

**Döntés:**

**Indoklás és elvetett lehetőségek:**

**Következmények:**
-->

## D-001: A firmware-tár: kép + kísérőfájl, típus/verzió szerinti könyvtárakban (2026-12-02)

**Állapot:** elfogadva

**Helyzet:** A szerver több gépen fog futni, a firmware-képeket tehát nem veheti
egy gép helyi build-könyvtárából. A verziószám a képből nem olvasható ki (a
programinformációs tábla csak hosszt és MD5-öt tartalmaz,
`../szzs_sw_rtum_io/docs/fw_mqtt.md`), de az `info` üzenetben be kell jelenteni.

**Döntés:** Minden kép mellett egy azonos nevű, `.toml` kiterjesztésű kísérőfájl
áll (verzió, eszköztípus, MD5, hossz; 2. fázisban az aláírás), és a kettő a
kiadási csomag része. A szerver egy beállítható könyvtárból (a firmware-tárból)
olvassa őket, eszköztípus és verzió szerinti alkönyvtárakból, pl.
`<tár>/rtumio/0.1.0/`. A tár egy NAS-megosztáson van, így minden gépről elérhető;
gitben nincs.

**Indoklás és elvetett lehetőségek:**
- *A firmware-projektek `build/`-je:* gépenként más, és nem kiadott állapot.
- *A verzió a fájlnévben:* a kísérőfájl a későbbi mezőket (aláírás) is elbírja,
  a TOML a Python szabványos könyvtárával olvasható (`tomllib`).
- *A képek a szerver repójában:* a bináris nem gitbe való, és a szerver kiadásától
  független kiadási ütemű.

**Következmények:** A tár pontos helye, a kísérőfájl mezői és a „legújabb” verzió
kiválasztása még nyitott (`TODO.md`). Betöltéskor a szerver a kísérőfájl MD5-jét és
hosszát a képből számolt értékkel ellenőrzi.

## D-002: A bejelentett verzió kézzel; a tárat a közös fw_pack tölti (2026-12-02)

**Állapot:** elfogadva

**Helyzet:** A firmware-tárban (D-001) egy típusnak több kiadott verziója is lehet;
el kell dönteni, melyiket jelentse be a szerver.

**Döntés:** Kézi kijelölés: a típus könyvtárában a `current` fájl egyetlen sora a
bejelentendő verzió (`docs/firmware_tar.md`). A kísérőfájlt és a verziókönyvtárat
egy közös eszköz, a fw_server repó `tools/fw_pack.py`-ja készíti; a firmware-projekt
kiadása hívja meg a tag után (a projekt `docs/kiadas.md`-jében).

**Indoklás és elvetett lehetőségek:**
- *A legnagyobb verziószám automatikusan:* egy kiadás a tárba kerülésével azonnal
  terepre menne, és visszalépni csak egy régi kép új verziószámmal való újrakiadásával
  lehetne. A kézi kijelöléssel a kiadás és a terjesztés külön lépés, a visszalépés egy
  sor átírása.
- *Minden firmware-projekt saját szkripttel készíti a kísérőfájlt:* az eszközoldali MD5
  számítása (a tábla keresése, nullázott mező, fordított bájtsorrend) négy másolatban
  eltérhetne. A `fw_pack` ugyanazt a kódot használja, mint a szerver ellenőrzése, és a
  2. fázisban az aláírás is ide kerül (az eszközoldal javaslata).

**Következmények:** Kiadás után a `current` átírása külön, tudatos lépés. A
firmware-projektek kiadása a fw_server repótól függ (a `fw_pack` elérése). Hiányzó
vagy hibás `current` esetén a szerver az adott típusra nem jelent be semmit.

## D-003: Egy adatgyökér a repó `data/` könyvtárában; a többszörös futás emberi feladat (2026-12-02)

**Állapot:** elfogadva

**Helyzet:** A szervert először a fejlesztő gépén futtatjuk. Később, amikor az
eszközök a végleges helyükre kerülnek, egy másik gépen fut, egy teljesen izolált
hálózatban. A kihelyezés előtt, internet-elérés mellett mindent feltelepítenek rá.
Nyitott volt, hol legyen a firmware-tár, a bróker adatai és a kulcsok, és hogyan
legyen kizárva, hogy két szerverpéldány ugyanarra a típus-ágra küldjön.

**Döntés:**
- A szerver minden adata egy **adatgyökérben** van, rögzített belső szerkezettel:
  `config.toml` (bróker, küldési beállítások), `firmware/` (a firmware-tár, D-001,
  D-002), `keys/` (2. fázis), `log/`. A szerver a `--data` kapcsolóval kapja meg.
- Az alapérték a repó `data/` könyvtára, amelyet a `.gitignore` egészében kizár. A
  végleges gépen ugyanez a szerkezet bárhol lehet.
- A többszörös futás ellen a szerver nem védekezik: hogy egy típus-ágra egyszerre
  csak egy példány küldjön, az üzemeltetés feladata.

**Indoklás és elvetett lehetőségek:**
- *NAS-megosztás a firmware-tárnak (D-001):* a végleges gép izolált hálózatban van,
  a NAS-t nem éri el; a fejlesztési szakaszban pedig a szerver egy gépen fut.
- *A titok a repón kívül (`$HOME`, környezeti változó):* ugyanaz a szerkezet több
  helyen lenne szétszórva, és nem költöztethető egyben. A `data/` git nélkül, a
  kötet mentésével együtt ugyanúgy kezeli a titkot, mint a rtum_io `mqtt_secret.h`-ja.
- *Zár vagy kijelölt gép a többszörös futás ellen:* izolált hálózatban, egy-két
  szerverrel a szervezési szabály elég; a zár bonyolítana, és hamis biztonságot adna.

**Következmények:**
- A `data/` a kötet NAS-mentésével együtt a bróker jelszavát és a firmware-képeket
  is menti (a képekben is benne van a jelszó, rtum_io D-005).
- A szerver függőségei a kihelyezés előtt, internet-elérés mellett települnek; az
  izolált hálózatban már nem kell letölteni semmit.
- A `config.toml` pontos mezői a szerver kódjával együtt készülnek.

## D-004: MQTT-kliens: paho-mqtt, virtuális környezetben a `$HOME` alatt (2026-12-02)

**Állapot:** elfogadva

**Helyzet:** A szervernek MQTT-kliens kell (QoS 1-es feliratkozás, újrakapcsolódás,
esetleg TLS). A gépen nem volt telepítve semmilyen MQTT-csomag; a kötet noexec.

**Döntés:** paho-mqtt 2.x (`requirements.txt`), egy `$HOME` alatti virtuális
környezetbe telepítve (`~/.venvs/szzs_sw_fw_server`). A szerver logikája
(`fwserver/core.py`) nem függ tőle; csak az indító modul (`__main__.py`) importálja.

**Indoklás és elvetett lehetőségek:**
- *Saját, minimális MQTT 3.1.1 kliens a szabványos könyvtárral:* nem kellene telepíteni,
  de az újrakapcsolódást, a QoS-t és a TLS-t nekünk kellene karbantartani.
- A telepítés nem akadály: a végleges gépre a kihelyezés előtt, internet mellett
  kerül fel minden (D-003).
- A venv a köteten nem működne (noexec), ezért van a `$HOME` alatt
  (`my_python_style.md` 2.).

**Következmények:** Gépenként egyszer létre kell hozni a környezetet (`README.md`).
A paho 3.x-re váltás külön döntés (a `requirements.txt` felső határa).


## D-005: Ed25519-aláírás: a `fw_pack` ír alá, a szerver ellenőriz; a titkos kulcs a köteten (2026-12-03)

**Állapot:** elfogadva

**Helyzet:** A 2. fázisban az eszköz (rtum_io `f01622e`, az ottani D-009) csak aláírt
képet fogad el: pure Ed25519 (RFC 8032) a teljes képfájlra, előzetes hash nélkül; az
`info`-ban `sig=<128 hexa>`. Aláírás nélküli bejelentésre `bad why=sig`. A kulcspárt az
eszközoldal hozta létre a `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_keys/`
alatt (titkos: PKCS8 PEM, 0600; nyilvános: 64 hexa).

**Döntés:**
- A `fw_pack --key <titkos.pem>` aláírja a képet, a nyilvános felével ellenőrzi, és a
  kísérőfájl `[signature]` táblájába írja (`alg`, `key` = a nyilvános kulcs első 8 bájtja,
  `sig`). `--key` nélkül aláíratlan kép készül (az aláírást még nem ellenőrző eszközökhöz).
- A szerver, ha az adatgyökérben van `keys/fw_ed25519_public.hex`, minden képet
  betöltéskor ellenőriz: aláíratlan vagy rossz aláírású képet nem jelent be. Kulcs nélkül
  az 1. fázis szerint működik; a meglévő aláírást akkor is továbbadja.
- Könyvtár: pyca `cryptography` (a `requirements.txt`-ben; a `fw_pack`-nek és a
  teszteknek is kell).
- **A titkos kulcs a köteten marad** (a felhasználó döntése), a projekt eredeti szabálya
  (CLAUDE.md: „csak a kiadó gépen él”) ellenére.

**Indoklás és elvetett lehetőségek:**
- Titkos kulcs a kiadó gép `$HOME`-jában: biztonságosabb (nem kerül a NAS-mentésbe és
  minden gépre), de a kiadás bármelyik gépről történhet, és a felhasználó a kényelmet
  választotta.
- Saját, tisztán Python Ed25519: nincs külső függőség, de saját kriptókód kellene; a
  `cryptography` bevált, és a rendszeren már megvan.
- Aláírás a szerverben (betöltéskor): akkor a titkos kulcsnak a szerver gépén kellene
  lennie; így csak a nyilvános kell oda.

**Következmények:** A titkos kulcs minden gépen és a NAS-mentésben is ott van: aki a
kötethez vagy a mentéshez hozzáfér, aláírhat. Kulcscserekor a `key` mező mutatja, melyik
kulccsal készült egy kép. A `fw_pack` a kiadó gépen is a `cryptography`-t igényli.

## D-006: A protokoll 2. változata; az 1. megszűnik, a chunk típusonként a `config.toml`-ban (2026-12-03)

**Állapot:** elfogadva

**Helyzet:** Az eszközoldal a protokollt a közös fwupd modulba vitte, és 2. változatot
tervezett (fwupd D-010, `/media/wrkvol/Projects/fwupd/docs/protokoll.md`): szöveges
`data` Base64-gyel (a BC660K a vett tartalmat szövegként adja), ablakos `req`,
32–1024-es chunk, minden üzenet `p=2`-vel kezdődik. A rtum_io átállt (e128a97).

**Döntés:** A szerver csak a 2. változatot beszéli; az 1. változat kódja megszűnt. A
`chunk` és a `chunk_interval` eszköztípusonként a `config.toml` `[type.<típus>]`
táblájában állítható, alapértéke a `[server]` táblából jön.

**Indoklás és elvetett lehetőségek:**
- Mindkét változat kiszolgálása (átmenetként): 1. változatú firmware ma csak a pad
  eszközein fut, ezek debuggerrel frissíthetők; a kettős kód nem érte meg.
- A chunk a kép kísérőfájljában: a chunk az átvitel tulajdonsága (a modem, a bróker
  szabja meg), nem a képé; így újracsomagolás nélkül változtatható.

**Következmények:** 1. változatú eszközt ez a szerver nem tud frissíteni. Ha terepen
is lesz ilyen, a kettős kiszolgálást újra mérlegelni kell (fwupd protokoll.md
„Nyitott”). A chunk egy kép kiszolgálása közben nem változhat: a szerver induláskor
olvassa be.

## D-007: Fejlesztői verzió a firmware-tárban: SemVer, csak próbához (2026-12-04)

**Állapot:** elfogadva; a hosszkorlátot leváltja: D-008

**Helyzet:** a fejlesztés közbeni firmware-képek verziója `0.0.2-dev+unknown` alakú
(előzetes kiadási és buildjelölés). A `fw_pack` és a szerver csak `X.Y.Z`-t fogadott el,
ezért a 2026-12-04-i padpróbán a B kép 0.0.3 címkével került a tárba, miközben az eszköz
0.0.2-dev-et jelentett (`docs/notes/2026-12-04-padproba-hw.md`).

**Döntés:** a verzió SemVer 2.0.0-alakú lehet (`X.Y.Z[-pre][+build]`, legfeljebb 64
karakter). Tagellenőrzéssel (kiadás) csak tiszta `X.Y.Z` csomagolható; fejlesztői verzió
csak `--no-tag-check`-kel.

**Indoklás és elvetett lehetőségek:** a szerver nem hasonlít össze verziókat (a `current`
kézzel kijelölt, az eszköz md5 alapján dönt), így az alak csak címke; a SemVer
karakterkészlete könyvtárnévnek és a szóközzel tagolt `info` mezőnek is biztonságos.
Elvetve: a fejlesztői verzió átírása `X.Y.Z`-re csomagoláskor (a tár és az eszköz más
verziót mutat, mint ma); tetszőleges szöveg (útvonal- és protokollhiba lehetősége).

**Következmények:** a verziót továbbra is kézzel adjuk meg a `fw_pack`-nek, ezért eltérhet
a képben lévőtől (TODO.md).


## D-008: A verzió legfeljebb 47 karakter, az eszköz `v=` korlátja (2026-12-04)

**Állapot:** elfogadva

**Helyzet:** a D-007 64 karakteres verziót engedett. Az eszköz (fwupd) az `info` `v=`
mezőjét rögzített pufferbe teszi; ha a verzió nem fér el, az egész `info`-t elutasítja
(`infoerr`), status és req nem jön. Az ethwan padpróbán egy 26 karakteres verzió így akadt
el (`docs/notes/2026-12-04-ethwan-padproba.md`). A fwupd `04587cd` a korlátot 23-ról 47-re
emelte (`fwupdVER_MAX`, protokoll.md „info”), és a fwupd meg a sw_wan munkamenete kérte,
hogy a `fw_pack` ehhez igazodjon.

**Döntés:** a verzió legfeljebb 47 karakter (`VERSION_MAX`, *fwserver/sidecar.py*). A
`fw_pack` a hosszabbat nem csomagolja, a szerver a tárban talált hosszabbat nem jelenti be.

**Indoklás és elvetett lehetőségek:** a hibát csomagoláskor jobb látni, mint a padon, ahol
csak a néma `infoerr` mutatja. Elvetve: a 64 megtartása (olyan képet enged a tárba, amelyet
egyetlen eszköz sem fogad el); a 23 (a 0.2.0-ig érvényes korlát; a fejlesztői verziók
jellemzően 25–30 karakteresek, és a régi fwupd-s eszközök kifutnak).

**Következmények:** a fwupd 0.2.0-ig fordult eszközök (a 2026-12-04-i padképek) 23
karakternél hosszabb verziót most is elutasítanak; ezekhez próbán rövidebb verzió kell. Ha
a fwupd a korlátot változtatja, a `VERSION_MAX`-ot vele együtt kell módosítani.

## D-009: UDP-bemenet ugyanabban a szerverben; a szállítás típusonként (2026-12-04)

**Állapot:** elfogadva (a fwupd munkamenetével egyeztetve; a protokoll: fwupd D-008, fwupd `b2b5244`)

**Helyzet:** a fwupd D-004 és D-008 szerint a közvetlen UDP-s eszközök (első: a
MasterGood LAN-kártyája, `ethlan`) UDP-n frissülnek, ugyanazzal a szerverrel. Az eszköz
kérdez (`poll`), a szerver a feladó címére válaszol; minden datagram jellemzően kétszer
érkezik (PRP-lite); a datagram legfeljebb 1472 B.

**Döntés:**
- Egy UDP-socket (`[udp] bind`) ugyanabban a folyamatban és ugyanazzal a `core.py`-jal,
  mint az MQTT. A szállítást típusonként a `[type.<típus>] transport` adja (`mqtt` vagy
  `udp`); az UDP-s típus MQTT-n nem jelenik meg, és egy típus nem megy mindkettőn.
- UDP-n eszközönként (típus, azonosító) külön küldendő halmaz és ütem; a cél a legutóbbi
  datagram feladója.
- Kettőzésszűrés: a halmaz miatt a `req`-re nem kell; az `info`-ra eszközönként 1 s;
  a `status`-ra a meglévő változásfigyelés.
- Forrásszűrés: IP-alapú `allow` (alapból ki); a forrásport-szűrés (`require_src_port`)
  opció, alapból ki.

**Indoklás és elvetett lehetőségek:**
- Közös küldendő halmaz UDP-n nem lehet: nincs üzenetszórás, a darabot címenként kell
  elküldeni.
- Elvetve: külön UDP-szerverfolyamat — a tár, a képbetöltés és az állapotnapló
  ugyanaz; két folyamat ugyanazt a típust is kiszolgálhatná (D-003).
- Elvetve: egy típus mindkét szállításon — nincs rá eszköz; az MQTT-s `info` UDP-s típusra
  csak fölösleges forgalom (és a kép tartalmát is szétküldené).
- Az `allow` azért kell, mert egy hamis feladójú, kb. 230 B-os `req` akár 512 × 1435 B
  választ indíthat egy idegen címre (visszaverődés); zárt LAN-on alapból ki.
- A forrásport-szűrés NAT mögött hibás volna (a port változik), ezért csak opció; a
  LAN-kártya P-ről P-re küld (fwupd D-008, a felhasználó döntése), rá bekapcsolható.

**Következmények:** egy UDP-s típushoz `[udp]` kell, különben a szerver nem indul. A
szerver MQTT nélkül nem fut (a `[broker]` kötelező); UDP-only telepítéshez ezt
később oldani kell (`TODO.md`).

## D-010: Brókerenként egy szerverpéldány, külön adatgyökérrel (2026-12-06)

**Állapot:** elfogadva (a felhasználó, 2026-12-06)

**Helyzet:** a padon (pad-bróker, R9) és a Satrax-brókeren is kell firmware-szerver. A
gazda (RTUM_IO, RTUC_SLAVE) a brókert a képébe fordítva kapja, a WAN-kártya a gazdán át
kapcsolódik. A felhasználó terve: a pad-szerver a gazdát egy Satrax-brókeres képre
frissíti, utána a Satrax-brókeren futó második példány frissíti a gazdát és a mögötte lévő
WAN-kártyát. A Satrax-brókeren ACL nincs, és később egy másik projekt eszközei is lesznek
rajta. A próba sikeres: `docs/notes/2026-12-06-satrax-broker-proba.md`.

**Döntés:**
- Brókerenként egy példány, ugyanabból a kódból, külön adatgyökérrel (D-003): a padon az R9
  (`data/pad`, a kód rsync-kel felmásolt példánya), a Satrax-brókeren az R1 (`data/satrax`,
  közvetlenül a kötetről, MQTT-kliens `fw_server_r1`).
- A topic-gyökér mindkét brókeren `mg/fw` (szzs_sys_mqtt_protocol D-006); a `data/satrax`
  config.toml-jában beállítva, a padon a próbák alatt `--prefix`-szel.
- Ugyanazt az eszközt egyszerre csak az egyik példány éri el: az eszköz a képébe fordított
  brókerre kapcsolódik. A brókerváltás egy másik brókeres kép bejelentése; a visszaút
  képét (a régi brókerrel) a váltás előtt az új bróker tárába kell tenni.
- A brókerváltó képet (más brókerrel fordított képet) a próba után nem szabad kijelölve
  (`current`) hagyni; a bróker jelszavát hordozó próbaképek a próba után törlődnek.
- A Satrax-brókeres példány indítása a felhasználó kifejezett kérésére (MasterGoodProject
  CLAUDE.md), a pad-eszközt érintő lépés a testlab „mehet”-jére is.

**Indoklás és elvetett lehetőségek:**
- Elvetve: egy példány több brókerre — a szerver egy brókerhez kapcsolódik, és a két tár
  tartalma eltér (a bróker a képben van, a pad- és a Satrax-kép különböző bináris).
- Elvetve: a pad-tár másolata a Satrax-oldalon — a Satrax-tár külön tartalom, egyetlen
  helyen él (a köteten), így szinkronizálni csak a pad-tárat kell (kötet ↔ R9).
- Saját kliensazonosító, hogy a brókeren a két példány (és a későbbi éles szerver)
  megkülönböztethető legyen.

**Következmények:** a pad-tárat a köteten és az R9-en egyezően kell tartani. A szerver a
Satrax-brókeren egyelőre a közös (gyenge) belépéssel megy; saját belépés később (`TODO.md`).
Egy brókerváltás után az eszközt csak az új bróker példánya éri el (vagy SWD).

## D-011: Közös program a fwupd mellett; a MasterGood adatai a projektjénél (2026-12-06)

**Állapot:** elfogadva (a felhasználó, 2026-12-06)

**Helyzet:** a felhasználó egy másik projekt eszközeihez (mysc bootloader, MQTT, fwupd) is
ezt a szervert használná. A program eddig `szzs_sw_fw_server` néven a MasterGoodProject
alatt élt, a MasterGood adatgyökereivel (`data/pad`, `data/satrax`) a saját `data/`
könyvtárában; a remote a `SatraxKft/szzs_sw_fw_server`.

**Döntés:**
- A program helye `/media/wrkvol/Projects/fwupd_server`, a fwupd modul mellett; a repó
  `szzs963/fwupd_server` (elsődleges, onnan a fetch), a push a régi
  `SatraxKft/szzs_sw_fw_server`-be is megy (a mysc mintájára). A git-történet megmaradt.
- Klónozás nincs: a projektek a saját adatgyökerükkel, típusaikkal (`[type.<t>] max_size`),
  előtagjukkal és kulcsukkal használják ugyanazt a programot.
- A MasterGood adatgyökerei a projektjénél: `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_data/{pad,satrax}`
  (a kulcs mellett: `/media/wrkvol/Projects/satrax/MasterGoodProject/fw_keys/`), indítás `--data`-val. Az R9-en a
  kódmásolat `~/fwupd_server`, benne a pad adatgyökere (`data/pad`). A venv
  `~/.venvs/fwupd_server`.
- A MasterGood üzemeltetési szabályai (testlab, éles bróker) a `CLAUDE.md`-ben behúzva.

**Indoklás és elvetett lehetőségek:**
- Elvetve: klón a másik projektnek — két másolatban minden javítás kétszer kell, és szétválnak.
- Elvetve: a MasterGood adatai a program `data/`-jában — a közös program nem hordoz egy
  projekt titkát és képeit; a `data/` (D-003) alapértéke a próbákra marad.
- A python-csomag neve (`fwserver`) nem változott: a parancsok és a kód változatlanok.

**Következmények:** a munkamenet postacíme `Projects/fwupd_server` (a régi
`Projects/satrax/MasterGoodProject/szzs_sw_fw_server` helyett). A régi útvonalra hivatkozó
élő leírásokat a gazdáik frissítik; a lezárt jegyzetek változatlanok.

## D-012: Soros szállítás a szerverben: a szerver maga a gazda; a `[broker]` elhagyható (2026-12-09)

**Állapot:** elfogadva (a felhasználó, 2026-12-09; a fwupd kérésére, posta
20261209-120236-60a0)

**Helyzet:** az első SAMS70-es eszköz (SyncDAQforPowerGrid `szzs_sw_mbmc`, `sdaq4pg_mcu`
kártya) a fwupd soros szállítását (fwupd D-006) a konzollal közös UART0-n futtatja. Nincs
rajta MQTT, és nincs RTUM/RTUC gazda: a gazda a PC (USB-soros átalakító). Kell egy PC-s
gazda a közvetítő (fwupd `src/relay/fwupd_relay.c`) szerepében. A projektnek nincs
brókere.

**Döntés:**
- A szerver új szállítást kap: `[type.<t>] transport = "serial"`, portonként egy eszköz
  (`[serial.<név>]`: port, típus, eszközazonosító, sebesség, a gazda idői). A szerver maga
  a gazda: kérdez (`id`, `info`, `data`, `poll`), a soros protokoll menete és idői szerint
  (`fwserver/serial.py`, `SerialLink`), ugyanabban a folyamatban és ugyanazzal a
  `core.py`-jal, mint az MQTT és az UDP (D-009).
- A `[broker]` elhagyható, ha nincs MQTT-s típus; ilyenkor nincs MQTT-kapcsolat.
- A `data` ütemét a válasz adja (a következő darab a válasz után megy); a
  `chunk_interval` soros típusra nem számít.
- A port nyitása a szabványos könyvtárral (`termios`, csak Linux), kizárólagosan
  (`TIOCEXCL`); megnyitáskor egy Ctrl-C a CLI félsorát törli.
- A konzol szemete ellen: a sort az utolsó `FWU `-tól vesszük (a CRC onnan véd), így a
  sor elején álló prompt nem rontja el a választ.

**Indoklás és elvetett lehetőségek:**
- Elvetve: külön Python-gazda soros ↔ MQTT között (a C-közvetítő PC-s mása) — brókert
  kívánna egy bróker nélküli projektben, és egy folyamattal több futna; a szerverben a
  szállítás típusonként már megvan (D-009).
- Elvetve: pyserial — a `termios` elég (nyers mód, sebesség, időkorlátos olvasás), és nem
  kell új függőség; a szerver úgyis Linuxon fut.
- A gazda nem tárolja az `info`-t (`T_INFO_MAX`): a szerver maga a forrás, minden
  bejelentés friss.
- Portonként egy eszköz: a soros protokollban nincs címzés, egy vonalon egy eszköz van.

**Következmények:** a D-009 „a szerver MQTT nélkül nem fut” következménye ezzel megszűnt.
Egy port egyszerre csak egy szerverpéldányé (D-003); futás közben a konzol nem
használható. A típus neve és az eszközazonosító a fogyasztó projekt döntése
(`config.toml`). A gazda idői a padpróba után véglegesek.

## D-013: Egy brókeren projektenként külön példány; a SyncDAQ az MQTT-n is (2026-12-14)

**Állapot:** elfogadva (a felhasználó, 2026-12-14; a döntései a sam9x60 munkamenet útján,
posta 20261214-154539-9535)

**Helyzet:** a SyncDAQ S70-e (`szzs_sw_mbmc`, típus `mbmc`) ezentúl a SAM9X60 kártyán át
is frissül: a SAM MQTT-kliens, a fwupd p=2 közvetítője, és a J9-en éri el az S70-et. A
felhasználó döntései (2026-12-14): a bróker a Satrax-bróker (a SyncDAQ-nak nem lesz
sajátja), a szerver az R1-en fut a kötetről, kézzel indítva; `id` = `mbmc-0001`, a SAM
beállításából; a konzolos (soros, padi) frissítés is megmarad (D-012). A Satrax-brókeren már
fut a MasterGood példánya (D-010, `mg/fw`).

**Döntés:**
- A SyncDAQ-nak a Satrax-brókeren **saját példánya** van, saját adatgyökérrel:
  `/media/wrkvol/Projects/satrax/SyncDAQforPowerGridProject/fw_data/satrax` (D-011 szerint a
  projektnél). Topic-gyökér `sdaq/fw`, MQTT-kliens `fw_server_sdaq_r1`, a közös belépéssel
  (D-010). Az `mbmc` itt MQTT-s típus.
- A D-010 „brókerenként egy példány” szabálya így pontosodik: **brókerenként és
  projektenként** (topic-gyökerenként) egy példány. Egy brókeren a példányok
  kliensazonosítója különbözik.
- A soros padi példány (`fw_data/pad`, D-012) változatlanul megmarad; ugyanaz az `mbmc`
  típus két példányban, két szállítással.
- A két tár külön van. Az mbmc képében nincs bróker, tehát ugyanaz a kép mindkettőbe
  mehet, de a pad-tárban a próbaképeket a mbmc munkamenet váltogatja; a Satrax-tárba csak
  kiadott (vagy kifejezetten oda szánt) kép kerül, a `fw_pack --out`-tal.

**Indoklás és elvetett lehetőségek:**
- Elvetve: egy példány a MasterGooddal közösen — egy példánynak egy topic-gyökere
  (`topic_prefix`), egy nyilvános kulcsa (D-005: a kulcs projektenként) és egy
  adatgyökere van; a SyncDAQ-é `sdaq/fw`, más kulcs, és az adatai a saját projektjénél
  vannak (D-011). Ehhez kódváltozás kellene, és a két projekt képei egy tárba kerülnének.
- Elvetve: közös tár a paddal (symlink) — a pad `current`-jét a próbák alatt váltogatják;
  az éles brókeren ez véletlen bejelentést okozna.
- Kód nem változik: a közvetítő a szerver felől ugyanolyan, mint a MasterGood gazdái.

**Következmények:** az indítás `--data …/SyncDAQforPowerGridProject/fw_data/satrax`; éles
brókeren csak a felhasználó kifejezett kérésére (MasterGoodProject CLAUDE.md). Egy
`mbmc`-eszközt egyszerre csak az egyik példány éri el (a SAM vagy a konzol). A darabméret
(`chunk`, most 256, mint a konzolon) a J9-keret korlátja szerint véglegesítendő (fwupd,
mbmc). A Satrax-brókeren ACL nincs; a SAM is a közös belépést használja (a felhasználó, 2026-12-14).
