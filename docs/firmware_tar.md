# A firmware-tár és a kísérőfájl

A szerver a firmware-képeket a firmware-tárból veszi (DECISIONS.md D-001). A tár az
adatgyökér `firmware/` könyvtára (D-003; alapértelmezésben a repó `data/firmware/`). A
protokoll, amelyen a képeket kiküldi: `/media/wrkvol/Projects/fwupd/docs/protokoll.md`.

## A tár szerkezete

```
<tár>/
├── rtumio/
│   ├── current              # a bejelentendő verzió, kézzel írva
│   ├── 0.1.0/
│   │   ├── rtum_io_app.bin
│   │   └── rtum_io_app.toml
│   └── 0.2.0/
│       └── ...
├── rtumsw/
├── rtucsl/
├── ethwan/
└── ethlan/
```

- A tár gitben nincs (a `.gitignore` a `/data/`-t kizárja). **A tár gyökerét előre
  létre kell hozni**: a `fw_pack` csak a típus-alkönyvtárat hozza létre, elírt
  útvonalra nem ír.
- **A képek titkot is tartalmaznak** (a bróker jelszavát, rtum_io D-005), ezért a tár
  csak a jogosultaknak legyen olvasható.
- Az első szint az eszköztípus (a topic-ág neve, `fw/<típus>/...`), a második a
  verzió.
- **A verziókönyvtárat (a képet és a kísérőfájlt) a közös `tools/fw_pack.py`
  készíti** (ebben a repóban, D-002). A firmware-projekt kiadása hívja meg a tag után,
  a tag tiszta checkoutjából fordított képpel; a hívás a firmware-projekt
  `docs/kiadas.md`-jébe kerül (`kiadas_sw.md` 8. lépésének kiegészítése). A
  verziókönyvtár kézzel nem készül, és kiadás után nem változik.

  ```sh
  python3 -B <fw_server>/tools/fw_pack.py --type rtumio --version 0.1.0 \
      --bin build/bin/rtum_io_app.bin --out <tár>
  ```

  | Kapcsoló | Jelentés | Alapérték |
  |---|---|---|
  | `--type` | eszköztípus (beépített: `rtumio`, `rtumsw`, `rtucsl`, `ethwan`, `ethlan`; más: `[a-z0-9]`, 1–16 karakter) | kötelező |
  | `--max-size` | a típus legnagyobb képe bájtban (pl. `0x20000`); egyezzen a szerver `[type.<típus>] max_size`-ával (*docs/server.md*) | a beépített tábla; más típusnál kötelező |
  | `--version` | a verzió: kiadás `X.Y.Z`, próba SemVer előzetes / build-jelöléssel (`0.0.2-dev+unknown`; D-007) | kötelező |
  | `--bin` | az app-kép | kötelező |
  | `--out` | a firmware-tár gyökere; léteznie kell | kötelező |
  | `--repo` | a firmware-projekt git-repója | `.` |
  | `--project` | `source.project` | a repó könyvtárneve |
  | `--commit` | `source.commit` | a repó `HEAD`-je |
  | `--released` | `source.released`, eltolással | a commit ideje (`%cI`) |
  | `--no-tag-check` | a tag- és tisztaság-ellenőrzés kikapcsolása, csak próbához | |

  A `fw_pack` megtagadja a csomagolást, ha:
  - a `--bin` fájl neve más karaktert is tartalmaz, mint betű, szám, `_`, `.`, `+`, `-`,
    vagy ponttal kezdődik (a tárban ezzel a névvel áll, `firmware.file`);
  - a verzió nem SemVer-alakú (legfeljebb 47 karakter: ennyit tárol az eszköz az `info` `v=` mezőjéből, D-008), vagy fejlesztői verzió (`-…`,
    `+…`) `--no-tag-check` nélkül: a kiadás mindig tiszta `X.Y.Z` (D-007);
  - a commiton nincs `vX.Y.Z` tag, a repó `HEAD`-je nem a kiadási commit, vagy a
    munkakönyvtárban commitolatlan változás van (a kép nem a tagből fordult). Ez
    akkor is megakadályozza a csomagolást, ha a `CMakeLists.txt` toolchain-sora
    gépenként át van írva: a kiadást olyan gépen kell fordítani, ahol a sor az
    eredeti;
  - a képben nincs érvényes programinformációs tábla, a programhossz nem egyezik a
    fájl hosszával, nagyobb a mezőhossznál vagy 256 KB-nál, vagy a táblabeli MD5 nem
    egyezik a számolttal (nem a `binprepare` utáni kép);
  - a `<tár>/<típus>/<verzió>/` már létezik.

  Az MD5-öt ugyanazzal a kóddal számolja (`fwserver/image.py`, a mysc
  `bootloader.c` szerint), amellyel a szerver betöltéskor ellenőriz. A könyvtárat
  egy ideiglenes helyen rakja össze, a szerver módján ellenőrzi, és csak utána
  nevezi át a helyére. A `current`-hez nem nyúl.

  `--key <titkos.pem>` (PKCS8 PEM, Ed25519): a képet aláírja, a nyilvános felével
  ellenőrzi, és a kísérőfájl `[signature]` táblájába írja (D-005). Nélküle aláíratlan
  kép készül; a kimenet jelzi, melyik. A kulcs tartalmát nem írja ki.

## A bejelentett verzió: `current`

Kézzel választjuk ki (D-002): a típus könyvtárában a `current` szövegfájl
egyetlen sora a bejelentendő verzió, pl. `0.1.0`. Visszalépéshez elég egy régebbi
verziót beírni.

- Ha a `current` hiányzik, üres, vagy nem létező verzióra mutat, a szerver az adott
  típusra nem jelent be semmit, és ezt naplózza.

## A kísérőfájl

A kép mellett, azonos néven, `.toml` kiterjesztéssel.

```toml
format  = 1

[firmware]
type    = "rtumio"
version = "0.1.0"
file    = "rtum_io_app.bin"
len     = 76440
md5     = "818e50eb6b9a5fb24e96f5f216ecd0b0"

[source]
project  = "szzs_sw_rtum_io"
commit   = "<teljes hash>"
released = 2026-12-02T14:45:00+01:00

[signature]          # csak aláírt képnél
alg = "ed25519"
key = "<a nyilvános kulcs első 8 bájtja, 16 hexa>"
sig = "<128 hexa>"
```

| Mező | Jelentés | A szerver |
|---|---|---|
| `format` | a kísérőfájl formátumának verziója, most `1` | ismeretlen értéknél nem tölti be |
| `firmware.type` | eszköztípus, a topic-ág neve | eltér a könyvtár nevétől: nem tölti be |
| `firmware.version` | a tag `v` nélkül; ez az `info` `v=` mezője | eltér a könyvtár nevétől: nem tölti be |
| `firmware.file` | a kép fájlneve (a `--bin` neve), ugyanebben a könyvtárban; betű, szám, `_`, `.`, `+`, `-`, ponttal nem kezdődhet | más névvel nem tölti be |
| `firmware.len` | a kép hossza (= a táblabeli programhossz) | újraszámolja és összeveti |
| `firmware.md5` | az eszközoldali azonosító: a táblabeli MD5 szabványos alakja (fwupd `protokoll.md`), **nem** a fájl `md5sum`-ja | újraszámolja és összeveti |
| `source.*` | eredet: projekt, a kiadási commit teljes hash-e, ideje (eltolással, pl. `+01:00`, mert a szerver több gépen fut) | csak naplózza |
| `signature.*` | Ed25519-aláírás (pure, RFC 8032) a teljes képfájlra; `key`: kulcsazonosító kulcscseréhez | a formát ellenőrzi; ha van nyilvános kulcsa, az aláírást is, és aláíratlan képet nem jelent be; a `sig` az `info` `sig=` mezője |

Bármely eltérésnél a szerver az adott képet nem jelenti be, és naplózza az okát.

**A kép** a tag tiszta checkoutjából fordított app-rész (`<projekt>_app.bin`, az
AppStore-ba ez kerül), nem a bootloaderes `<projekt>.bin`. Az eszköz a letöltött képet a
táblán túl nem ellenőrzi, ezért a kép nem kerülhet a tárba (a `fw_pack` elutasítja), ha nincs benne érvényes
programinformációs tábla (az első 0x200 bájtban), vagy ha a programhossz nem egyezik a
fájl hosszával.

A darabméret (`chunk`) nincs a kísérőfájlban: az a küldés beállítása, a szerver
konfigurációjában van.
