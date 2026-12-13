# Schaakanalyse: larsvdb16

3196 partijen (2024-12-13 t/m 2026-11-29), Stockfish 16 met 30,000 nodes per stelling.

**Score 53.5%** (1608 winst / 203 remise / 1385 verlies), +36.8 punten t.o.v. rating-verwachting, ACPL 46.2.

## Belangrijkste zwakke punten

1. **Middenspel** is de fase met de meeste fouten (4.3 fouten/blunders per 100 zetten, gem. verlies 57.2 cp per zet).
2. **Tijdnood kost punten**: met <10% bedenktijd blunder je 3.9× per 100 zetten, tegenover 0.9× met >50% op de klok. 25.3% van je partijen kom je in tijdnood; 208 partijen verloor je op tijd (52 daarvan stond je niet slechter).
3. **Te snel gespeeld**: 26.2% van je fouten speelde je in minder dan 3 seconden terwijl je nog ruim tijd had. Bouw een vaste blunder-check in op kritieke momenten (slagen, schaak, dreigingen).
4. **Gewonnen stellingen afmaken**: in 1498 partijen stond je gewonnen (≥85% winstkans), maar 209 daarvan (14%) werden geen winst; dat is 179.5 weggegeven punten.

## Resultaten per tijdsformaat

| Tempo | Partijen | W/R/V | Score | ± verwachting | ACPL |
|---|---:|---:|---:|---:|---:|
| Blitz | 2597 | 1271/165/1161 | 52.1% | +20.6 | 45.4 |
| Bullet | 366 | 178/23/165 | 51.8% | +8.2 | 60.8 |
| Rapid | 175 | 109/13/53 | 66.0% | +3.5 | 36.1 |
| Daily (correspondentie) | 58 | 50/2/6 | 87.9% | +4.4 | 22.5 |

## Resultaten per kleur

| Kleur | Partijen | Score | ± verwachting |
|---|---:|---:|---:|
| zwart | 1601 | 53.6% | +16.6 |
| wit | 1595 | 53.4% | +20.2 |

## Openingen (≥12 partijen per kleur, slechtste eerst)

| Opening | Kleur | Partijen | Score | ± verwachting | ACPL opening |
|---|---|---:|---:|---:|---:|
| Queens Pawn Opening | zwart | 134 | 47.0% | -7.2 | 27.6 |
| English Opening | zwart | 68 | 45.6% | -3.6 | 30.5 |
| Philidor Defense | wit | 40 | 43.8% | -3.5 | 29.5 |
| Queens Gambit | zwart | 91 | 51.1% | -3.3 | 22.5 |
| French Defense | zwart | 16 | 37.5% | -2.6 | 47.8 |
| Vienna Game | zwart | 66 | 48.5% | -2.4 | 29.2 |
| Bishops Opening | zwart | 30 | 45.0% | -2.1 | 33.1 |
| Nimzowitsch Defense | wit | 23 | 39.1% | -1.9 | 31.5 |
| Catalan Opening | zwart | 15 | 36.7% | -1.7 | 18.1 |
| Nimzowitsch Larsen Attack | zwart | 32 | 43.8% | -1.7 | 41.3 |
| Alekhines Defense | wit | 36 | 47.2% | -1.2 | 25.7 |
| Pirc Defense | wit | 39 | 48.7% | -1.2 | 26.1 |
| Reti Opening | zwart | 20 | 47.5% | -1.1 | 33.0 |
| Kings Gambit | zwart | 73 | 50.0% | -0.6 | 40.9 |
| Scandinavian Defense | wit | 103 | 52.4% | -0.1 | 30.0 |
| Owens Defense | wit | 33 | 51.5% | +0.1 | 33.1 |
| Colle System | zwart | 15 | 50.0% | +0.1 | 28.9 |
| Ruy Lopez | wit | 308 | 53.4% | +0.4 | 23.9 |
| Birds Opening | zwart | 14 | 53.6% | +0.6 | 29.1 |
| Polish Opening | zwart | 12 | 54.2% | +0.6 | 34.1 |
| Slav Defense | zwart | 14 | 57.1% | +0.6 | 21.7 |
| Danish Gambit | zwart | 19 | 57.9% | +0.8 | 41.6 |
| Center Game | zwart | 14 | 60.7% | +1.0 | 45.8 |
| Four Knights Game | zwart | 73 | 56.2% | +1.1 | 25.1 |
| Scotch Game | wit | 16 | 71.9% | +1.3 | 17.5 |
| Modern Defense | wit | 67 | 50.7% | +1.5 | 26.6 |
| Petrov Defense | wit | 45 | 56.7% | +1.6 | 28.3 |
| Kings Fianchetto Opening | zwart | 13 | 65.4% | +1.8 | 28.0 |
| Queens Pawn Opening | wit | 12 | 75.0% | +2.0 | 18.5 |
| Kings Pawn Opening | zwart | 43 | 59.3% | +2.6 | 36.2 |
| Ponziani Opening | zwart | 16 | 71.9% | +2.8 | 25.9 |
| Indian Game | zwart | 29 | 60.3% | +3.0 | 24.0 |
| Caro-Kann Defense | wit | 207 | 53.1% | +4.4 | 24.5 |
| Ruy Lopez | zwart | 138 | 56.5% | +4.8 | 22.6 |
| Sicilian Defense | wit | 377 | 53.4% | +5.5 | 22.6 |
| French Defense | wit | 171 | 54.1% | +5.6 | 20.5 |
| London System | zwart | 68 | 63.2% | +6.1 | 20.9 |
| Kings Pawn Opening | wit | 45 | 70.0% | +6.7 | 38.3 |
| Scotch Game | zwart | 102 | 56.9% | +6.8 | 25.6 |
| Italian Game | zwart | 286 | 55.6% | +7.6 | 23.7 |
| Semi Slav Defense | zwart | 89 | 65.7% | +10.5 | 17.2 |

## Fouten per fase (per 100 zetten)

| Fase | Onnauwkeurigheden | Fouten | Blunders | ACPL |
|---|---:|---:|---:|---:|
| opening | 3.28 | 0.66 | 0.45 | 26.1 |
| middenspel | 7.66 | 2.37 | 1.96 | 57.2 |
| eindspel | 4.02 | 1.5 | 2.3 | 51.3 |

## Tijdsgebruik

| Resterende klok | Zetten | Blunders/100 |
|---|---:|---:|
| > 50% | 73692 | 0.94 |
| 20-50% | 25979 | 2.16 |
| 10-20% | 8674 | 3.01 |
| < 10% | 11642 | 3.91 |

- Tijdnood (<10% klok) in 25.3% van de partijen.
- 208× verloren op tijd (52× in een gelijke/betere stelling).
- 26.2% van de fouten in <3 s gespeeld met nog >30% tijd.
- Gewonnen stellingen (≥85%): 1498, waarvan 59 remise en 150 verlies (179.5 punten weggegeven).

## Terugkerende patronen

- stuk laten hangen: 773×
- positioneel/plan: 631×
- eindspeltechniek: 585×
- combinatie toegestaan: 528×
- gemiste materiaalwinst: 478×
- vork/dubbele aanval toegelaten: 316×
- gemiste vork/dubbele aanval: 302×
- mat toegestaan: 173×
- gemiste combinatie: 162×
- koningsaanval toegestaan: 93×
- gemiste mat: 78×
- gemiste penning: 53×
- onderste rij: 51×
- promotie toegelaten: 15×
- gemiste promotie: 3×

## Trainingsplan

### Openingen bijstellen

- **Queens Pawn Opening** (zwart): 134 partijen met zwart, score 47.0%, -7.2 punten t.o.v. verwachting (rating); veel fouten al in de opening (gem. 27.6 cp/zet). Grootste probleem: 1.d4 d5 2.Nf3 Nf6 (21 partijen, 42.9%). Theorie opfrissen: herhaal de hoofdlijnen tot zet 10-12 met een repertoire-tool (Chessable / Lichess Study) en speel thematische posities tegen een engine.
- **English Opening** (zwart): 68 partijen met zwart, score 45.6%, -3.6 punten t.o.v. verwachting (rating); veel fouten al in de opening (gem. 30.5 cp/zet). Grootste probleem: 1.c4 e5 2.Nc3 Nf6 (15 partijen, 26.7%). Theorie opfrissen: herhaal de hoofdlijnen tot zet 10-12 met een repertoire-tool (Chessable / Lichess Study) en speel thematische posities tegen een engine.
- **Philidor Defense** (wit): 40 partijen met wit, score 43.8%, -3.5 punten t.o.v. verwachting (rating); veel fouten al in de opening (gem. 29.5 cp/zet). Grootste probleem: 1.e4 e5 2.Nf3 d6 (39 partijen, 42.3%). Theorie opfrissen: herhaal de hoofdlijnen tot zet 10-12 met een repertoire-tool (Chessable / Lichess Study) en speel thematische posities tegen een engine.
- **Queens Gambit** (zwart): 91 partijen met zwart, score 51.1%, -3.3 punten t.o.v. verwachting (rating). De opening zelf gaat redelijk; leer de typische middenspelplannen (bekijk 5 masterpartijen in deze structuur) of overweeg een solidere variant.

### Tactische thema's

1. **stuk laten hangen** (773×): Blunder-check vóór elke zet: welke stukken staan ongedekt en wat slaat/schaakt/valt de tegenstander aan na mijn zet?
2. **positioneel/plan** (631×): Plannen maken in het middenspel: pionnenstructuren en stukkenactiviteit; analyseer per partij één kritiek moment zonder engine.
3. **eindspeltechniek** (585×): Eindspeltechniek: torens- en pionneneindspelen (Lucena, Philidor, oppositie, actieve koning). Speel winnende posities uit tegen Stockfish.
4. **combinatie toegestaan** (528×): Rekenen van gedwongen varianten (schaak, slag, dreiging) voor de tegenstander, 2-3 zetten diep. Oefen met 'defensieve' puzzels.
5. **gemiste materiaalwinst** (478×): Thema 'Hanging piece' en 'Capturing defender': scan elke zet op ongedekte vijandelijke stukken.
6. **vork/dubbele aanval toegelaten** (316×): Let op paard-velden en ongedekte stukken op dezelfde lijn/diagonaal; thema 'Fork' ook vanuit de verdediger.

### Weekschema

| Dag | Training |
|---|---|
| Ma | 30 min tactiek op je zwakste thema's (zie punt 2) + 1 rapidpartij 15+10. |
| Di | 30 min eindspeltraining (torens- en pionneneindspelen) + analyse 1 leerzame partij uit de lijst, eerst zónder engine. |
| Wo | Openingswerk: 30 min op de openingen die je moet bijstellen. |
| Do | 30 min tactiek (gemengd, 'rated' puzzels) + 2 rapidpartijen 15+10 met bewuste tijdsverdeling (max. 10% van je tijd op de opening). |
| Vr | Rust of blitz voor plezier (max. 5 partijen; stop na 2 verliespartijen op rij). |
| Za | Lange partij (30+0 of trager / clubpartij) en die meteen zelf analyseren. |
| Zo | Wekelijkse review: draai `chess-insights all` opnieuw en vergelijk je fouten per fase en tijdnood-cijfers met vorige week. |

### Leerzaamste eigen partijen

| # | Partij | Tempo | Uitslag | Kritiek moment |
|---:|---|---|---|---|
| 1 | [2025-11-04 vs Nati_G](https://www.chess.com/game/live/b5324342-b98e-11f0-ad6a-779f7f01000f) | blitz | verlies | zet 32 Ra8 (beter Qxf7+), winstkans −95 pp, gemiste mat, mat toegestaan, onderste rij, gemiste vork/dubbele aanval |
| 2 | [2026-01-16 vs flipisreal49](https://www.chess.com/game/live/5685b505-f2de-11f0-95a4-473b3e01000f) | blitz | verlies | zet 29 Nxf4 (beter Qf5#), winstkans −88 pp, gemiste mat, vork/dubbele aanval toegelaten |
| 3 | [2025-03-02 vs ssajedi](https://www.chess.com/game/live/35bed218-f7a4-11ef-9a4e-f7d4a301000f) | blitz | verlies | zet 48 Qf6 (beter Rd2), winstkans −86 pp, mat toegestaan, onderste rij |
| 4 | [2026-03-05 vs sissy_puffer27](https://www.chess.com/game/live/68b25575-1894-11f1-83ae-d8c84601000f) | rapid | verlies | zet 22 Nd5 (beter Qa3), winstkans −66 pp, stuk laten hangen |
| 5 | [2025-08-04 vs hennessym](https://www.chess.com/game/live/a7209a7a-711c-11f0-8c00-fdf47001000f) | blitz | verlies | zet 26 Rd3 (beter Qh5), winstkans −90 pp, mat toegestaan, onderste rij, stuk laten hangen |
| 6 | [2025-02-05 vs spiritualbeing6](https://www.chess.com/game/live/998890cd-e3be-11ef-9baf-6cfe544c0428) | blitz | verlies | zet 41 c6 (beter Ra4+), winstkans −79 pp, gemiste combinatie |
| 7 | [2026-04-09 vs sissy_puffer27](https://www.chess.com/game/live/b52ea06a-3417-11f1-b755-ca11e201000f) | rapid | verlies | zet 30 Kb8 (beter a6), winstkans −72 pp, mat toegestaan, onderste rij |
| 8 | [2024-12-20 vs OlehBiletskyi](https://www.chess.com/game/live/54de3d6e-beba-11ef-82f6-6cfe544c0428) | blitz | verlies | zet 31 Kxa2 (beter c4), winstkans −77 pp, mat toegestaan, onderste rij |
| 9 | [2025-07-10 vs Abdallah23Abdallah](https://www.chess.com/game/live/acc1f9af-5dc1-11f0-9740-f690a301000f) | blitz | verlies | zet 42 Qf6+ (beter Qg5), winstkans −75 pp, stuk laten hangen |
| 10 | [2025-05-29 vs LordAbhro](https://www.chess.com/game/live/346da7f4-3c7f-11f0-80bc-bcc8c601000f) | rapid | verlies | zet 13 Nxa1 (beter Nxe3), winstkans −59 pp, stuk laten hangen, gemiste materiaalwinst |
| 11 | [2025-05-31 vs Shabazz9292](https://www.chess.com/game/live/07e830dd-3e6d-11f0-b97f-a9dff601000f) | rapid | verlies | zet 40 Kd3 (beter Kb5), winstkans −61 pp, eindspeltechniek |
| 12 | [2025-02-10 vs DeADoaA](https://www.chess.com/game/live/b761ec38-e7f0-11ef-b220-6cfe544c0428) | rapid | verlies | zet 47 Rg5 (beter Rg4+), winstkans −43 pp, vork/dubbele aanval toegelaten |
| 13 | [2025-02-09 vs thijnschaakt](https://www.chess.com/game/live/a597e2df-e702-11ef-b220-6cfe544c0428) | blitz | verlies | zet 28 Re6 (beter Nd5), winstkans −73 pp, stuk laten hangen |
| 14 | [2025-07-29 vs dineshpkmdk](https://www.chess.com/game/live/4255280c-6cb6-11f0-9740-f690a301000f) | blitz | verlies | zet 46 Kf5 (beter Qe7), winstkans −82 pp, vork/dubbele aanval toegelaten, gemiste penning |
| 15 | [2025-02-06 vs HungryHighlander](https://www.chess.com/game/live/bfa0374b-e4bb-11ef-9baf-6cfe544c0428) | blitz | verlies | zet 15 Nxd4 (beter Qxd5), winstkans −70 pp, stuk laten hangen, gemiste materiaalwinst |
