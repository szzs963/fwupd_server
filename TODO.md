# TODO

Szabályok: `/media/wrkvol/Projects/claude/common/feljegyzesek.md`.

## Hibák

## Tervezett

- A protokoll átvétele az eszközoldalról (`../szzs_sw_rtum_io/docs/`): topicnevek,
  bejelentés, kérés (hiányzó darabok), darabformátum (offset + MD5), állapotjelentés. (2026-12-02)
- Az első programkód: bejelentés, darabolt küldés, kérések fogadása. (2026-12-02)
- Ed25519-aláírás a firmware-képen; a titkos kulcs csak a kiadó gépen. (2026-12-02)

## Ötletek, eldöntendő

- **A szerver nem csak ezen a gépen fog futni:** honnan veszi a firmware-eket? (2026-12-02)
  - forrás (a firmware-projektek `build/`-je, kiadási csomag, megosztott könyvtár, NAS…),
    elhelyezés, rend eszköztípus és verzió szerint;
  - melyik verzió a „legújabb”, amit bejelent (kiadott tag, kézi kijelölés…).
- **Hol tartja a bróker adatait és a kulcsokat**, úgy, hogy gitbe ne kerüljenek, és
  gépenként beállíthatók legyenek (helyi konfigurációs fájl a repón kívül, környezeti
  változó, …). (2026-12-02)
- Python-stílusleírás a közös szabályok közé (`claude/sw/`), a C és Rust mintájára;
  a felhasználóval egyeztetendő. (2026-12-02)
- A verziószám forrása és kezelése Python-projektben (`claude/sw/verzio_sw.md`). (2026-12-02)
