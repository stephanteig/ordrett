# Bilder og opptak til README

Alt er tatt av den ekte appen, med demovideoen under og uten kundeinformasjon. Bildene og GIF-ene ligger i `design/bilder/`. Opptakene er for store for Git og ligger bare lokalt.

## Demovideoen

«Et døgn ved fjorden» er en tegnet film på et halvt minutt med norsk tale. Den viser ingen ekte personer, steder eller kunder. Filene ligger i `design/demo/`, men ikke på GitHub. Lag dem på nytt med `uv run design/demo/build.py`.

| Fil | Bruk |
|---|---|
| `fjorden.mp4` | Film med tale og bølger. Slipp den i Ordrett. |
| `tale.wav` og `bolger.wav` | De samme lydene hver for seg, like lange som filmen. |

I DaVinci: Lag et nytt prosjekt som heter «Fjorden». Legg inn filmen uten lyd, og så `tale.wav` og `bolger.wav` på hvert sitt lydspor. Del lyden noen steder, så tidslinjen i Ordrett viser flere klipp.

NB-Whisper Large skriver siste linje som «Det er natt». Det som blir sagt, er «Så blir det natt». Det er feilen som rettes i `rediger.mov`.

## Skjermbilder

| Fil | Hva det viser |
|---|---|
| `app.png` | Hovedbildet: ferdig transkripsjon, avspilling og ett ord markert |
| `velg.png` | En tidslinje fra DaVinci med to lydspor, begge modellene og språkvalget |
| `fil.png` | Det samme for en egen fil |
| `del.png` | En del av filen er valgt |
| `rediger.png` | En linje åpen for redigering |
| `undertekstvalg.png` | Valgene før undertekstene legges til |
| `davinci.png` | DaVinci med undertekstsporet |
| `modeller.png` | Vinduet for å legge til en modell |
| `tui.png` | Terminal UI med en transkripsjon åpen |

## Opptak

| Fil | Hva som skjer |
|---|---|
| `ordrett-demo.mp4` | Hele demoen, klippet av opptakene under |
| `demo.mov` | Last tidslinjen, velg modell og språk, transkriber, se resultatet |
| `fil.mov` | Velg en fil, transkriber, spill av |
| `rediger.mov` | Spill av fra et ord, rett linjen og lagre |
| `modell.mov` | Legg til NB-Whisper Small, se fakta, last ned |
| `undertekster-app.mov` og `undertekster-resolve.mov` | Add to DaVinci, i hvert sitt vindu samtidig |

Appen er styrt av et skript, så musepekeren vises ikke. Modellvalg, transkripsjon og undertekster er ekte og vises i vanlig hastighet. Ventingen på modellnedlastingen er klippet kort i demoen og GIF-en.

GIF-er: `transcribe-timeline.gif`, `transcribe-file.gif`, `listen-and-correct.gif`, `add-model.gif` og `add-subtitles.gif`.
