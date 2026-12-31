# Bilder og opptak til README

Dette trengs fra Stephan. Legg filene i `design/bilder/` med navnene under. Kryss av i [branding.md](branding.md) når de er på plass.

## Før du starter

- Bruk demovideoen under. Bruker du noe annet, må det være uten kundeinformasjon, også i filnavn, prosjektnavn, tidslinjenavn og klippnavn.
- Lukk andre faner i appen, og se gjennom listen bak **+**. Den viser de siste transkripsjonene dine.
- Se etter navn og varsler i menylinjen og i DaVinci. Slå på Ikke forstyrr.
- La appvinduet stå i samme størrelse hele veien, slik det åpnes.
- **Bilde av ett vindu:** Trykk Shift + Cmd + 4, så mellomrom, hold Option og klikk på vinduet. Da får du PNG uten skygge.
- **Opptak:** Trykk Shift + Cmd + 5 og velg en del av skjermen rundt vinduet. Slå på «Vis museklikk» under Valg.

## Demovideoen

«Et døgn ved fjorden» er en tegnet film på et halvt minutt med norsk tale. Den viser ingen ekte personer, steder eller kunder. Filene ligger i `design/demo/`, men ikke på GitHub. Lag dem på nytt med `uv run design/demo/build.py`.

| Fil | Bruk |
|---|---|
| `fjorden.mp4` | Film med tale og bølger. Slipp den i Ordrett. |
| `tale.wav` og `bolger.wav` | De samme lydene hver for seg, like lange som filmen. |

I DaVinci: Lag et nytt prosjekt som heter «Fjorden». Legg inn filmen uten lyd, og så `tale.wav` og `bolger.wav` på hvert sitt lydspor. Del lyden noen steder, så tidslinjen i Ordrett viser flere klipp.

Bruk NB-Whisper Large. I testen ble siste linje «Det er natt, og fjorden ligger stille igjen». Det som blir sagt, er «Så blir det natt». Det er en fin feil å rette i redigeringsopptaket.

## Skjermbilder

| Fil | Hva som skal synes |
|---|---|
| `app.png` | Hovedbildet. En ferdig transkripsjon med minst seks linjer, avspilling i gang og ett ord markert. Tidslinjen øverst er åpen, med en del valgt. |
| `velg.png` | En tidslinje fra DaVinci er lastet, med flere lydspor. Begge modellene og språkvalget synes. Ikke trykk Transcribe ennå. |
| `rediger.png` | En linje er åpen for redigering, med teksten halvveis rettet. |
| `davinci.png` | Edit-siden i DaVinci med undertekstsporet fra Ordrett. Avspillingshodet står på en undertekst, så den også synes i bildet. |
| `tui.png` | `uv run ordrett tui` med en transkripsjon åpen. Terminalen er minst 120 tegn bred. |

## Skjermopptak

Start og slutt med ett sekund uten bevegelse. Beveg musen rolig. Opptakene trenger ikke klippes, og ventetiden under transkribering kan jeg korte ned.

| Fil | Hva som skjer | Lengde |
|---|---|---|
| `demo.mov` | Last tidslinjen, velg modell og språk, trykk Transcribe og vis resultatet. | 15–25 sek, uten ventetid |
| `rediger.mov` | Spill av, klikk på et ord, rett linjen og lagre. | 10–15 sek |
| `undertekster.mov` | Trykk Add to DaVinci, bytt til DaVinci og spill av med undertekster. | 10–15 sek |

Bruk hele demovideoen i `demo.mov`. Den er på et halvt minutt.

## Dette må bestemmes

- [ ] Er appikonet vi har nå, det endelige?
- [ ] Lisens. Stephan og Eivind velger.
