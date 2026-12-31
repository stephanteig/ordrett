# Ordrett: sjekkliste for branding

Rekkefølgen står i [CLAUDE.md](../CLAUDE.md). Starter når Stephan sier ifra.

## Branding

- [x] Logo, symbol og fargepalett
- [x] Endelig appikon: `logo/app-icon`, hovedversjonen `primary`, som appen bruker
- [x] Social preview image til GitHub (1280 × 640 px): `banner/social-preview.png`

## Skjermbilder

Hvordan hvert bilde tas, står i [bilder.md](bilder.md).

- [x] Hovedskjermbilde av Ordrett med ferdig transkripsjon, avspilling og markert ord: `bilder/app.png`
- [x] Ordrett med modell- og språkvalg: `bilder/velg.png` og `bilder/fil.png`
- [x] Ordrett under redigering av en transkripsjon: `bilder/rediger.png`
- [x] DaVinci Resolve med det genererte undertekstsporet: `bilder/davinci.png`
- [x] Terminal UI med en transkripsjon åpen: `bilder/tui.png`

## Skjermopptak

- [x] Hoveddemo (15–25 sek): Last inn timeline → velg modell og språk → transkriber → vis resultatet: `demo.mov`
- [x] Redigering: Spill av transkripsjonen, klikk på et ord og korriger en linje: `rediger.mov`
- [x] Undertekster: Trykk Add to DaVinci og vis resultatet i Resolve: `undertekster-app.mov` og `undertekster-resolve.mov`

Skjermbildene tas helst i PNG og skjermopptakene i høy oppløsning, uten kundeinformasjon. Opptakene trenger ikke redigeres.

## Teknisk informasjon

- [x] Bekreft endelige systemkrav og installasjonsmetode: prøvd fra en ren kopi 31.12.2026
- [x] Oppdatert liste over funksjoner når utviklingen er ferdig: per 0.1.0, i overleveringen
- [x] Versjon: 0.1.0, ingen utgivelse på GitHub ennå
- [ ] Lisens. Stephan og Eivind velger

## Grafikk og README

Lages av det som er samlet over.

- [x] Branded hero-banner med animasjon: `banner/hero.svg`
- [x] Social preview image
- [x] Illustrert arbeidsflyt: `readme/workflow.svg`
- [x] Egne funksjonsikoner: `readme/icons`
- [x] Grafiske skillelinjer, badges og navigasjon: `readme/divider.svg`, `readme/badges` og `readme/nav`
- [x] GIF-er fra skjermopptakene: `bilder/*.gif`
- [ ] Endelig README med dokumentasjon og FAQ. Lages i ChatGPT fra `README-HANDOFF`
- [ ] Last opp `banner/social-preview.png` på GitHub: Settings → General → Social preview
