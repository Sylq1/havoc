# Brain append — Havoc notes

Append-only notes for Dirk's AI knowledge vault. The vault path
(`C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md`) is not
reachable from the cloud VM, so this file keeps the Havoc notes in the public
repository instead.

## 2026-12-22 — Free edition v1.1.1: 39 UI languages

- **Scope:** public free Havoc (`Sylq1/havoc`, MIT) now ships the same 39 UI
  languages as the paid app: EN, NL, FR, DE, ES, IT, PT, PT-BR, PL, CS, SK, HU,
  RO, BG, EL, HR, SR, SL, SV, DA, NO, FI, ET, LV, LT, UK, RU, TR, AR, HE, HI,
  ID, MS, TH, VI, JA, KO, ZH-Hans, ZH-Hant. The free catalogue contains **305
  keys per language** (224 shared keys reused from the existing translation
  tables + 81 free-edition-specific keys); no Pro-only screens (licences,
  auto-update, profiles, soundboard) are included.
- **Vault check:** `C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md`
  cannot be read from the cloud VM, and the Google Drive search for a matching
  "Dirk"/"AI knowledge"/"Havoc" file returned nothing. Work continued with the
  repository docs (README, CHANGELOG, THIRD-PARTY) and this note.
- **App i18n:**
  - `havoc/i18n.py`: pure-Python `tr()`, `set_language()`,
    `resolve_language()`, `detect_system_language()`, `is_rtl()`,
    `font_families_for_language()`, `reverse_lookup()`. Missing, empty or
    whitespace-only values fall back to the English source text.
  - `havoc/i18n_qt.py`: Qt helpers (`trw`, `apply_language_ui`,
    `retranslate_root`) with live retranslation and RTL layout direction.
  - `havoc/i18n_data.py`: 39 × 305-key catalogues (English is the source).
  - Language follows Windows by default (`Settings.ui_language = "auto"`);
    Settings → General → Interface language offers Automatic + all 39
    languages. The choice is saved in `settings.json` and applies live via the
    context `language` event.
  - All UI text is translated: menus, buttons, tooltips, Settings, dialogs,
    tray menu, hotkey/trigger screens, dashboard, sound and pack editors and
    error messages. The Vosk model language name ("English") is translated;
    the offline Vosk model stays US-English (English trigger words).
  - RTL: Arabic and Hebrew switch layout direction. Windows font fallback:
    Segoe UI, Nirmala UI (Devanagari), Leelawadee UI (Thai), Yu Gothic UI
    (Japanese), Malgun Gothic (Korean), Microsoft YaHei UI (Simplified
    Chinese), Microsoft JhengHei UI (Traditional Chinese), Tahoma/Arial
    (Arabic, Hebrew, Cyrillic, Greek). No fonts are bundled.
- **Installer:** 39 languages, automatic Windows language selection
  (`WizardStyle=modern dynamic`, `ShowLanguageDialog=auto`), 4 translated
  custom messages per language (uninstall shortcut, VB-Cable task, audio
  device group, write-permissions status). Inno Setup `.isl` files are
  unmodified copies from `jrsoftware/issrc` (37 files plus a minimal
  `Hindi.isl`); Hindi uses `compiler:Default.isl` + `Languages\Hindi.isl`
  (English wizard messages + Hindi option labels). `NOTICE.txt` keeps the
  Inno Setup licence notice.
- **Tests:** added `tests/test_i18n.py` covering 39 languages, equal key
  counts, no missing/empty values, placeholder consistency, code-key
  coverage, English fallback, locale/Windows LANGID detection, RTL, font
  fallback, Settings persistence, live language switching and the installer
  language files. Full suite in the Linux sandbox: **531 passed, 3 skipped**
  (skips need the downloaded Vosk model or a real PortAudio device).
- **Public repository hygiene:** no private-repo URL, no Stripe code or
  licence keys; MIT stays unchanged. Release v1.1.1 uses the same asset
  names as v1.1.0: `Havoc-Setup-1.1.1.exe`, `Havoc-1.1.1-portable.zip`,
  `havoc-licenses.zip`, `havoc-data-packs.zip`, `havoc-icons.zip`,
  `vosk-model-small-en-us-0.15.zip`.

## 2026-12-22 — Round 2: Windows UI/installer screenshots and v1.1.2

- **Vault check:** `C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md`
  is still not reachable from the cloud VM; notes stay in this file.
- **Windows UI screenshots:** CI captured 19 languages × 11 screens = **209 PNGs**
  (EN, NL, DE, FR, ES, IT, PL, RU, EL, TR, AR, HE, HI, TH, JA, KO, ZH-Hans,
  ZH-Hant, PT) on windows-latest, including main window, Settings and language list,
  soundboard, Sounds editor, Packs, Dashboard, dialogs, tray menu and error banner.
  `round2-shots/layout-report.json` reports **0 layout issues**. Screens reviewed:
  every language's main/settings/sounds/dashboard/dialogs/tray, with fixes for blank
  Settings, tagline/sidebar wrapping, RTL mirroring and RTL spinboxes, Thai badge,
  Greek wording, dashboard meter titles/table, and Sounds editor clipping in RU, HI,
  EL, PL, FR, IT, TR and AR.
- **Sounds editor fix (v1.1.2):** new `WrapCheckBox` widget in `havoc/gui/widgets.py`;
  `QFormLayout.WrapLongRows` and a stacked hotkey/Clear/Use-free-key row in
  `havoc/gui/sounds_page.py`; label re-translated on language change. Regression test
  `test_sounds_editor_form_fits_scroll_card` (ru, el, hi, fr, pl, de, ar, he at
  1060×749) added to `tests/test_i18n.py`. Local geometry sweep over all 39 languages
  at widths 1060 and 960: 0 clipped cards.
- **Translations:** cleaned 130 machine-translated values across 39 languages for
  visible labels (`Use free key`, `Clear`, `Revert`, `Save changes`, `Cooldown`,
  `Volume trim`, `Soundboard`, Greek `Hotkey`/preset/hint/live badge, Hebrew
  `Audio`/preset, French panic-mute texts, Portuguese/Hindi hints and search).
- **Windows functional check:** PASS on windows-latest — auto language en-US→en,
  live switch nl→ar (RTL)→nl, restart keeps nl, unknown `xx` falls back to English,
  and `set_language('xx')` resolves to English.
- **Installer wizard:** Inno Setup 39 languages (`ShowLanguageDialog=auto`,
  modern dynamic wizard); Hindi = English wizard messages + Hindi options. Checked
  Dutch wizard; v1.1.2 capture script now waits for `Installation process succeeded`
  in the setup log instead of slow window-class polling. Final capture run covers NL,
  AR, HE, HI, ZH-Hans, ZH-Hant, JA and KO on Windows.
- **Tests:** full local Linux suite 587 passed, 3 skipped (skips need Vosk model or
  PortAudio); `tests/test_i18n.py` includes the new clipping test.
- **Release:** tag `v1.1.2` builds Windows installer/portable ZIP and publishes the
  same six asset names: `Havoc-Setup-1.1.2.exe`, `Havoc-1.1.2-portable.zip`,
  `havoc-licenses.zip`, `havoc-data-packs.zip`, `havoc-icons.zip`,
  `vosk-model-small-en-us-0.15.zip`. MIT, no Pro code, no Stripe or private-repo
  references.

## 2026-12-28 — Klankkwaliteit: 32 eigen MP3's weer op volle kwaliteit

- **Brain:** `C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md`
  en de Havoc-notities zijn vanuit de cloud-VM nog steeds niet bereikbaar; deze
  notitie staat daarom in `docs/BRAIN_APPEND.md`.
- **Oorzaak (met cijfers):** niet Vosk (16 kHz alleen voice) en niet de
  decoder/mixer. `scripts/generate_default_sounds.py` decodeerde elk origineel,
  resamplede naar 48 kHz, trimde stilte, verwijderde DC, normaliseerde met een
  soft-knee limiter, zette 6 ms fades en her-encodeerde met libsndfile MP3
  (`compression_level=0.3`). Daardoor was **0 van 32** pack-MP3's byte-identiek
  aan Dirks origineel, hadden **18 van 32** een lagere bitrate, waren **6 van
  32** soft-limited, waren hoorbare tails afgekapt (`slide-up` 5,305 s →
  1,510 s; `shield-block` 0,837 s → 0,300 s) en zakte de uitgelijnde SNR tot
  **14,5 dB** (`cymbal-crash`). De oude publieke packs waren 32 gesynthetiseerde
  48 kHz stereo WAV's; de originelen zijn 32 MP3's in 22,05/24/32/44,1/48 kHz
  (30 stereo, 2 mono; 2.716.656 bytes).
- **Fix:** de 32 originelen staan nu in `data/owner_sounds/` (met toestemming
  van de app-eigenaar) en `process_owner_sound()` kopieert ze byte-voor-byte
  (SHA-256 gecontroleerd) naar `data/packs`; alleen metadata wordt gemeten.
  `ClipCache.load` decodeert op native rate, resamplet alleen indien nodig naar
  48 kHz, mono → stereo en past **één lineaire gain** toe
  (`normalize_for_playback`: -18 dBFS RMS, piek ≤ -1 dBFS). Geen trim, fade,
  DC-verwijdering, limiter of her-encode. `soft_limit` in de mixer is lineaire
  blokschaling i.p.v. tanh; Vosk houdt zijn eigen 16 kHz voice-downmix.
  **Geen UI-wijzigingen.**
- **Tests:** nieuw `tests/test_playback_fidelity.py` bewijst voor alle 32 sounds
  dat de afgespeelde data gelijk is aan het gedecodeerde origineel (alleen
  geresampled indien nodig) × één scalar gain, via `ClipCache`, mixer en
  `AudioEngine`, en dat de Vosk 16 kHz-callback de output niet raakt.
  `tests/test_default_library.py` test byte-identieke originelen, native
  formaten en metadata; `tests/test_mixer.py` test lineaire ceiling. Publiek:
  `compileall` OK; **596 passed, 3 skipped** (PortAudio 2×, Vosk-model 1×).
- **Build:** publieke repo blijft MIT (met bronvermelding voor de 32
  owner-supplied originelen in `LICENSE`/`THIRD-PARTY.md`); buildscripts en
  smoke-test controleren 32 MP3 + 0 WAV. Geen versie-bump of tag deze ronde.

## 2026-12-28 — UI-herontwerp: "neon speeltuin" (Voicemod-stijl)

- **Look:** de gratis repo deelt nu dezelfde donkere, speelse stijl als Havoc
  Pro: midnight-paarse basis (`#080617` / `#0e0b24` / `#15112f`), felle
  violet/roze/cyaan/gele accenten, zachte gradients, ronde kaarten
  (`RADIUS_1/2/3/4 = 8/16/24/32`), pill-knoppen en een nieuw neon-logo.
  QSS in `havoc/gui/theme.py`; geen CSS-shadows (Qt ondersteunt die niet).
- **Gulden snede:** venster `1364x843`; slanke zijbalk `232 px`; content
  `1132 px`; body gesplitst `382/618` (mic-hero links, tegels rechts);
  hero `432`, tegel `700`, `SoundCard` `168 px` hoog. Bij standaardbreedte
  passen er 3 ronde tegels naast elkaar.
- **Mic-hero:** nieuw `havoc/gui/mic_hero.py` — 156 px ronde microfoonknop in
  een 320 px stage; 52 ronde waveform-balken reageren op `input_rms_db` met
  een rustige 40 ms timer (25 fps) en zachte interpolatie; klik gaat via de
  bestaande `_toggle_audio` (live aan/uit). Statuschip `AUDIO OFF` / `AUDIO LIVE`
  en rode noodstand bij panic. Reduced motion zet de ring stil (geen timer)
  maar laat hem wel met het niveau meegroeien. Geen flitsen of snelle
  knipper-effecten.
- **Tegels:** `SoundCard` is volledig custom-painted: ronde gradient-orb met
  play/live-balken, gradientkaart, schaduw, focusring. De gratis repo houdt
  bewust géén drop/remove: `grid.acceptDrops() is False`, geen
  `remove_requested` of `files_dropped`.
- **Zijbalk/topbar:** compacte topbar op één rij; geschilderde lijniconen in
  de zijbalk (geen emoji-tofu in screenshots) en pictogrammen uit badges
  opgeschoond zodat alle 39 talen leesbaar blijven. Geen nieuwe
  onvertaalde sleutels: bestaande catalogussleutels gebruikt.
- **Screenshots (echte Qt-widgets, offscreen 1364x843, Nunito):**
  `assets/screenshots/soundboard.png` (hoofdscherm), `soundboard-live.png`
  (mic live + waveform + spelende tegel), `microfoon-in-gebruik.png` (crop van
  de mic-hero), `settings.png`, plus `dashboard.png`, `editor.png`, `packs.png`;
  `assets/banner.png`, `social-preview.png` en `demo.gif` opnieuw gerenderd.
  Offscreen in de Linux-sandbox gemaakt, niet op een Windows-machine gedraaid.
- **Tests:** `compileall` OK; **596 passed, 3 skipped** (PortAudio 2×,
  Vosk-model 1×). `tests/test_i18n.py` groen (107 tests); bestaande GUI-tests
  groen (46 tests). Geen versie-bump of tag deze ronde.

## 2026-12-28 — Preview-afbeeldingen publieke repo gecontroleerd en vernieuwd

- **Vault:** `C:\Users\Yesse\Documents\AI knowledge\AI knowledge\Dirk\Index.md` is
  vanuit de cloud niet bereikbaar; de controle is op de publieke repo gebaseerd.
- **Beelden nagelopen:** README gebruikt `assets/banner.png`, screenshots
  `soundboard.png`, `dashboard.png`, `editor.png`, `packs.png`, `settings.png` en
  `assets/demo.gif`; de vijf shields.io-badges geven HTTP 200. Nieuwe beelden
  `soundboard-live.png` en `microfoon-in-gebruik.png` staan nu ook in de README.
  Overige docs (CHANGELOG, CONTRIBUTING, SECURITY, THIRD-PARTY, deze notitie) hebben
  geen afbeeldingslinks of diagrammen.
- **Opnieuw gerenderd uit de echte Qt-widgets (offscreen, 1364×843, Nunito):**
  `soundboard.png` (hoofdscherm idle), `soundboard-live.png` (mic live + waveform +
  spelende tegel), `microfoon-in-gebruik.png` (nu volledig venster met mic live en
  Deep Boom), `settings.png` (met normale Windows-apparaten, VB-Cable-melding,
  geïnstalleerd Vosk-model en pad `C:\Program Files\Havoc\...`, zonder
  testwaarschuwingen of `/tmp`-pad), `dashboard.png`, `editor.png`, `packs.png`.
  Noto Emoji toegevoegd als font-fallback voor de speaker-, microfoon-, muis- en
  toetsenbordiconen (geen lege vakjes meer). `demo.gif` opnieuw gemaakt op 1200×741
  (4 frames, 4 packs). `banner.png` (1280×420) en `social-preview.png` (1280×640)
  gebruiken het nieuwe neon-logo en tonen het volledige app-venster.
- **Social preview:** de repo heeft geen eigen social preview; GitHub toont een
  automatisch gegenereerde kaart met avatar "Dirk" (og:image 1200×600). De GitHub-tools
  kunnen deze instelling niet wijzigen. Dirk moet `assets/social-preview.png` zelf
  uploaden via **Settings → Social preview**.
- **Controle:** elk beeld visueel nagekeken op oude UI, Pro-tabbladen, e-mailadressen,
  licentiesleutels en gebruikerspaden; niets daarvan gevonden. Geen code- of
  geluidswijzigingen; `scripts/make_showcase.py` bleef ongewijzigd.

## 2026-12-28 — Auto-update gratis Havoc + release v1.2.0

- **Vault:** `C:\Users\Yesse\Documents\AI knowledge\Dirk\Index.md` is vanuit de cloud
  niet bereikbaar; gewerkt met de publieke repo (`Sylq1/havoc`) en de Pro-repo als
  referentie. Alleen de publieke repo is gewijzigd; privérepo's, licentieserver en
  UI-stijl bleven onaangeroerd.
- **Auto-update (gratis, geen account/licentie/Pro):** `havoc/updater.py` checkt
  `https://api.github.com/repos/Sylq1/havoc/releases/latest` (HTTPS, vaste URL, geen
  auth-header) bij start, elk uur via timer (manager throttle 6 uur) en bij openen van
  Instellingen; knop **Check for updates** in Settings → UPDATES forceert direct, met
  huidig versienummer `Havoc 1.2.0 Free`. Nieuwere stabiele release → asset
  `Havoc-Setup-<ver>.exe` (installer) of `Havoc-<ver>-portable.zip` (portable;
  `Havoc.exe` eruit gepakt). Alleen `https://github.com/Sylq1/havoc/releases/download/`
  `<tag>/<asset>` toegestaan, digest `sha256:` verplicht; download wordt gehasht en op
  grootte gecontroleerd. Installatie via `havoc/update_helper.py` (PowerShell-script):
  installer met `/SILENT /SUPPRESSMSGBOXES /NORESTART`, portable via atomaire exe-swap
  (helper-mode `replace`); back-up van oude exe, restart, success marker; bij fout of
  niet starten rollback naar oude exe + oude app start opnieuw en toont melding.
  `cache/updates/` wordt opgeruimd (downloads 24 u, back-ups 7 d, resultaat 30 d).
- **Behoud van data:** `settings.json` zit niet in de installer; `installer/havoc.iss`
  installeert bestaande packs en het Vosk-model met `onlyifdoesntexist` (en `AppVersion`
  1.2.0), zodat hotkeys/volume/cooldown/enabled in `pack.json` en het model niet
  overschreven worden. Portable vervangt alleen `Havoc.exe`.
- **GUI/i18n:** updatebanner + `UpdateDialog` (versie, changelog, voortgang, Later /
  Download & install, foutmelding + opnieuw proberen); automatische check start de
  download direct. 32 nieuwe teksten in alle 39 talen (340 keys per taal), placeholders
  gelijk.
- **Versie/release:** `__version__ = "1.2.0"`, tag `v1.2.0`; release v1.2.0 bevat
  auto-update, nieuwe Voicemod-look, klankfix (originele 32 MP3's byte-voor-byte),
  Pro-resten opgeruimd en bootstrap-fixes. Zelfde zes assets als v1.1.2.
- **Tests:** `compileall` OK; **675 passed, 3 skipped** (PortAudio 2×, Vosk-model 1×).
  Nieuw: `tests/test_updater.py` (58 tests) en `tests/test_update_ui.py` (21 tests) voor
  versievergelijking, wel/niet updaten, URL/digest-controle, sha256, rollback, behoud
  van settings/packs/hotkeys, GUI, talen en installer-flags.
- **Voor Dirk:** bestaande 1.1.2-gebruikers hebben nog geen updater en moeten 1.2.0 één
  keer handmatig installeren; daarna werkt auto-update. Bij een nieuwe release de tag
  `v*` pushen; de CI publiceert de assets en de app pikt ze op. README, CHANGELOG en
  deze notitie zijn bijgewerkt; social preview staat nog open (vorige notitie).

## 2026-12-28 — Updatelijst op README, in de app en op de Releases-pagina

- **README:** nieuwe sectie **Updates** direct onder de header (badges + downloadlink),
  nieuwste eerst 1.2.0 → 1.0.0; per versie datum en korte regels (16 regels totaal),
  met link naar CHANGELOG.md voor de volledige uitleg.
- **App:** `havoc/update_history.py` is de gedeelde bron voor dezelfde versies, datums en
  korte regels. Getoond in **Settings → UPDATES** (`update_history_view`) en in het
  update-venster (`history_view`). Nieuwe i18n-key "Recent updates" in alle 39 talen
  (341 keys per taal). Verder geen code gewijzigd; geen nieuwe versie, tag of release.
- **Releases-pagina:** alle vijf releases (v1.2.0, v1.1.2, v1.1.1, v1.1.0, v1.0.0)
  hebben eigen opmerkingen met dezelfde "What's new"-punten per versie, via de GitHub
  API bijgewerkt; de bestaande assets en digests zijn ongewijzigd.
- **Controle:** README gerenderd via de GitHub Markdown API: Updates-sectie met 5
  versies en 16 wijzigingsregels, geen afgekapte regels; alle relatieve links,
  afbeeldingen en ankers bestaan; alle 17 externe links gaven HTTP 200.
- **Tests:** `compileall` OK; lokaal **678 passed, 3 skipped** (PortAudio 2×,
  Vosk-model 1×). Release-opmerkingen gecontroleerd tegen `UPDATE_HISTORY`
  (opsommingstekens en datums komen overeen).
- **Voor Dirk:** de in-app updatelijst zit op `main` en komt in de volgende release
  (bijv. 1.2.1) mee; de huidige 1.2.0-installatie toont in het update-venster de
  bijgewerkte GitHub-opmerkingen. Social preview staat nog open.
