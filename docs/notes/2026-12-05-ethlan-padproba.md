# Az ethlan padpróbája: UDP-s frissítés a LAN-kártyán (2026-12-05)

**Cél:** az ethlan típus (LAN-kártya, UDP, fwupd D-008, itt D-009) első frissítése
valódi kártyán; a letöltés ideje, az elveszett darabok, és a siker jelzése (`st=run` az új
MD5-tel) a szerver naplójában.

**Összeállítás:**

- Szerver: az R9-en (`~/szzs_sw_fw_server`, a develop `72d584a` munkapéldányából másolva,
  venv `~/.venvs/szzs_sw_fw_server`: paho 2.2.0, cryptography 51.0.1), `--data data/pad
  --debug`. UDP: `10.20.1.250:47100` (az R9 goose-a adaptere, enx6c4cbca78e98, a PAD
  GOOSE-hálózata, testlab D-005), `allow = 10.20.1.0/24`, `require_src_port = true`;
  `[type.ethlan]` chunk 1024. A rtumio és az ethwan `current`-je kivéve (`current.off`),
  csak az ethlan volt kijelölve.
- Kártya: 00-3, `ethlan/10.20.1.11`, `hw=MG-LgBGABZQRzFTMjQg`; a szerver címét a gazda
  (RTUC) adja `AT+SXFWSRV`-vel.
- Képek (sw_lan, mind `--no-tag-check`, a MasterGood kulccsal aláírva; mysc 1.22.2.dev.1):

| | verzió | commit | bin MD5 | own= |
|---|---|---|---|---|
| A (a kiinduló) | — | — | — | `3c3e1dbe…` |
| B | 1.7.1-dev.14+g8dc4871 | 8dc4871 | `9251242c…` | `9146a192849548a3f1bc0dabdda8f3de` |
| C | 1.7.1-dev.15+ge265300 | e265300 | `f05d8d5d…` | `6e40ff7122ccba10154eeaf1b3e3ac86` |
| D | 1.7.1-dev.16+gd574b9b | d574b9b | `f76cac77…` | `67dce17b2e3fdab89158f176d1061386` |

- A pad naplózása és a mérés a kártya oldaláról: testlab
  `docs/notes/2026-12-05-lan-udp-frissites`.

**Menet és megfigyelések:**

1. **A → B, `chunk_interval` 10 ms** (a szerver 14:52:43-kor indult):
   erase 14:52:48, küldés 14:52:51 (164 darab), verify és reboot 14:54:46. A letöltés
   115 s. A kártya (a fwupd elemzése a testlab naplójából) 482 fogadott datagramból
   318-at foglalt pufferrel eldobott (`ubusy`); egy 1024 B-os darab feldolgozása ott kb.
   30 ms, a 10 ms-os sorozatból kb. minden harmadik ment át, a többit 10 s
   (`fwupdT_REQ_MS`) múlva kérte újra. A kártyán a B fut (14:55:12, a testlab).
   **`st=run` nem jött**: a szerver 14:56:47-kor „121 s-mal az újraindulás után sem
   jelentkezett … SWD” hibát írt, pedig a kártya élt és pollolt (a kártya számlálói:
   polls=1, infos=1). A szerver a `poll`-t akkor nem naplózta.
2. **Szerverjavítás, újraindítás 15:00:52** (a testlab szavára): `chunk_interval` 40 ms,
   `--debug`-gal minden datagram hexában, a `poll` a `reboot` után életjel (lásd
   Következmény). Az első poll 15:01:13,195:
   `46575520706f6c6c206574686c616e2f31302e32302e312e3131` (`FWU poll ethlan/10.20.1.11`),
   info 15:01:13,197. A B ezután sem küldött `run`-t. Ok (sw_lan): ARP, az eszközoldalon
   (javítás: e265300).
3. **B → C, 40 ms:** current = C 15:01:54; erase 15:03:13,194; küldés 15:03:15,669; verify
   15:03:22,204 (**a letöltés 6,5 s, újrakérés nélkül**); reboot 15:03:22,719;
   **15:03:49,320 `FRISSITVE ? -> 6e40ff71…` (v=1.7.1-dev.15+ge265300)**. A `?`: a
   szerver az újraindítása óta nem látott `run`-t. A `run` 26,6 s-mal a reboot után, a
   `poll` előtt jött.
4. **C → D, 40 ms:** current = D 15:04:32,399; a szerver 15:04:52,619-kor vette át; erase
   15:05:49,318; küldés 15:05:51,500; verify 15:05:58,035 (6,5 s); reboot 15:05:58,570;
   **15:06:25,160 `FRISSITVE 6e40ff71… -> 67dce17b…` (v=1.7.1-dev.16+gd574b9b)**, ismét
   26,6 s-mal a reboot után. A `run` nyers hexája:
   `46575520737461747573206574686c616e2f31302e32302e312e313120703d322073743d72756e2068773d4d472d4c67424741425a51527a46544d6a516720763d312e372e312d6465762e31362b6764353734623962206d64353d3637646365313762326533666461623839313538663137366431303631333836`.

A szerver naplói az R9-en: `~/fwserver-2026-12-05.out` (1. menet), `~/fwserver-2026-12-05b.out`
(2–4.), és `~/szzs_sw_fw_server/data/pad/log/fw_server.log`.

**Eredmény:** az UDP-s frissítés valódi LAN-kártyán működik: a 167 KB-os kép 40 ms-os
ütemmel 6,5 s alatt, újrakérés nélkül jön le, és a C/D képtől (az ARP-javítással) a siker
`st=run`-nal megerősítve, a szerver `FRISSITVE`-t naplóz. 10 ms-os ütemmel a darabok kb.
kétharmada elveszik, a letöltés 115 s.

**Következmény:**

- Az ethlan mintaüteme 40 ms (*config.example.toml*, a pad `config.toml`-ja is).
- A szerver UDP-n a `reboot` utáni `poll`-t életjelnek veszi, de nem sikernek (a
  bootloader a régi képre is visszaállhat; a fwupd kikötése): figyelmeztet, hogy az új kép
  nincs megerősítve, a hiba csak akkor marad, ha `poll` sem jön. `--debug`-gal a datagram
  hexában, a `poll` és az `info` is naplózódik (*docs/server.md* „UDP”).
- Az `st=run` hiánya a B-ben eszközoldali hiba volt (sw_lan e265300).
