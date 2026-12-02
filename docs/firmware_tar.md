# A firmware-tár és a kísérőfájl

A szerver a firmware-képeket a firmware-tárból veszi (DECISIONS.md D-001). A
protokoll, amelyen a képeket kiküldi: `../szzs_sw_rtum_io/docs/fw_mqtt.md`.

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
└── rtucsl/
```

- A tár egy NAS-megosztáson van, gitben nincs. A helye a szerver beállítása
  (gépenként más lehet); a pontos helye még nyitott (`TODO.md`).
- Az első szint az eszköztípus (a topic-ág neve, `fw/<típus>/...`), a második a
  verzió.
- **A verziókönyvtárat (a képet és a kísérőfájlt) a közös `tools/fw_pack.py`
  készíti** (ebben a repóban, D-002). A firmware-projekt kiadása hívja meg a tag után,
  a tag tiszta checkoutjából fordított képpel; a hívás a firmware-projekt
  `docs/kiadas.md`-jébe kerül (`kiadas_sw.md` 8. lépésének kiegészítése). A
  verziókönyvtár kézzel nem készül, és kiadás után nem változik.

  ```sh
  python3 -B <fw_server>/tools/fw_pack.py --type rtumio --version 0.1.0 \
      --project szzs_sw_rtum_io --commit <teljes hash> \
      --bin build/bin/rtum_io_app.bin --out <tár>
  ```

  A `fw_pack` ugyanazzal a kóddal számolja az MD5-öt, amellyel a szerver betöltéskor
  ellenőriz, és elutasítja a képet, ha nincs benne érvényes programinformációs tábla,
  vagy a programhossz nem egyezik a fájl hosszával. A 2. fázisban az aláírás is itt
  készül. (A `fw_pack` még nincs megírva, `TODO.md`.)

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

# 2. fázis
# [signature]
# alg = "ed25519"
# key = "<kulcsazonosító>"
# sig = "<128 hexa>"
```

| Mező | Jelentés | A szerver |
|---|---|---|
| `format` | a kísérőfájl formátumának verziója, most `1` | ismeretlen értéknél nem tölti be |
| `firmware.type` | eszköztípus, a topic-ág neve | eltér a könyvtár nevétől: nem tölti be |
| `firmware.version` | a tag `v` nélkül; ez az `info` `v=` mezője | eltér a könyvtár nevétől: nem tölti be |
| `firmware.file` | a kép fájlneve, ugyanebben a könyvtárban | |
| `firmware.len` | a kép hossza (= a táblabeli programhossz) | újraszámolja és összeveti |
| `firmware.md5` | az eszközoldali azonosító: a táblabeli MD5 szabványos alakja (fw_mqtt.md), **nem** a fájl `md5sum`-ja | újraszámolja és összeveti |
| `source.*` | eredet: projekt, a kiadási commit teljes hash-e, ideje (eltolással, pl. `+01:00`, mert a szerver több gépen fut) | csak naplózza |
| `signature.*` | 2. fázis: algoritmus, kulcsazonosító (kulcscseréhez), aláírás | a 2. fázisban rögzül |

Bármely eltérésnél a szerver az adott képet nem jelenti be, és naplózza az okát.

**A kép** a tag tiszta checkoutjából fordított app-rész (`<projekt>_app.bin`, az
AppStore-ba ez kerül), nem a bootloaderes `<projekt>.bin`. Az eszköz a letöltött képet a
táblán túl nem ellenőrzi, ezért a kép nem kerülhet a tárba (a `fw_pack` elutasítja), ha nincs benne érvényes
programinformációs tábla (az első 0x200 bájtban), vagy ha a programhossz nem egyezik a
fájl hosszával.

A darabméret (`chunk`) nincs a kísérőfájlban: az a küldés beállítása, a szerver
konfigurációjában van.
