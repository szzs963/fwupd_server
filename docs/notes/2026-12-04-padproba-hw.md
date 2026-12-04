# Padpróba: rtum_io a fwupd 0.2.0-dev-vel, hw= naplózás (2026-12-04)

**Cél:** a szerver p=2 letöltése az új fwupd-s rtum_io-val, és a status `hw=` mezőjének
naplózása (fwupd D-003) valódi eszközön.

**Összeállítás:** R9 pad, rtum 03 (`hw=MG-UgA4ABdRNTQ3NjQ0`, eszközazonosító
`192.168.48.71`), a pad-bróker (192.168.48.20:1883, a `data/pad/config.toml` belépésével; a
szerver saját belépése még nincs meg). Szerver: develop `91834f4` + a commitolatlan `hw=`
naplózás (*fwserver/core.py*). Kép: a rtum_io HEAD `eea2ed2` + commitolatlan fwupd-másolat
(fwupd develop `c42d04d`); A = 0.0.1-dev (SWD-vel beírva), B = 0.0.2-dev.

**Menet és megfigyelések:**

- Az első A kép a Satrax éles brókerére kapcsolódott (rossz bróker-beállítás). A
  bejelentés visszatartva, a rtum_io pad-brókeres A/B-t fordított (`build_padB`).
- A B a tárba `--no-tag-check`-kel került, **0.0.3** címkével: a `fw_pack` és a szerver csak
  X.Y.Z-t fogad el (*fwserver/sidecar.py* `VERSION_RE`), a `0.0.2` könyvtárban a régi,
  Satrax-brókeres B maradt. Táblabeli md5 `82d4d756da289db9c7e9c30b03cde022` (az app-fájl
  md5sum-ja `4d7b8e1d…`).
- Napló: 11:04:26 `hw=MG-UgA4ABdRNTQ3NjQ0` (első látás, INFO), erase; 11:04:28 letöltés,
  190 darab; 11:04:57 verify, reboot; 11:05:23 `FRISSITVE ? -> 82d4d756… (v=0.0.2-dev+unknown)`;
  11:05:27 a küldés vége. Kb. 57 s a frissítés.
- Nyers status üzenet nincs rögzítve: a szerver INFO-szinten nem naplózza; egy 70 s-os külön
  feliratkozás (11:07) alatt `run` állapotban nem jött status.

**Eredmény:** a p=2 frissítés az új fwupd-vel sikeres; a `hw=` naplózás valódi eszközön
működik. Nem igazolt, hogy az újraindulás utáni `run` status-ban volt-e `hw=` (a szerver csak
a változását naplózza).

**Következmény:** a `hw=` naplózás commitja a felhasználó jóváhagyására vár. A fwupd oldali
jegyzet: fwupd `docs/notes/2026-12-04-padproba-0.2.0-dev.md`. Eldöntendő: kell-e a
`fw_pack`-nek pre-release verzió (`0.0.2-dev`).
