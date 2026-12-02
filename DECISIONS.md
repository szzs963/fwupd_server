# Döntések

Szabályok: `/media/wrkvol/Projects/claude/common/feljegyzesek.md`.
A bejegyzések csak bővülnek; egy döntés megváltozásakor új bejegyzés készül.

<!--
## D-001: <a döntés tárgya> (ÉÉÉÉ-HH-NN)

**Állapot:** elfogadva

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
