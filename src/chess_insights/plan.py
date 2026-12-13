"""Turn statistics into a concrete, personal training plan (in Dutch)."""

from __future__ import annotations

COLOR_NL = {"white": "wit", "black": "zwart"}
PHASE_NL = {"opening": "opening", "middlegame": "middenspel", "endgame": "eindspel"}

MOTIF_ADVICE = {
    "stuk laten hangen": "Blunder-check vóór elke zet: welke stukken staan ongedekt en wat "
                         "slaat/schaakt/valt de tegenstander aan na mijn zet?",
    "combinatie toegestaan": "Rekenen van gedwongen varianten (schaak, slag, dreiging) voor de "
                             "tegenstander, 2-3 zetten diep. Oefen met 'defensieve' puzzels.",
    "gemiste combinatie": "Combinaties van 3+ zetten: dagelijks 20-30 min puzzels op "
                          "1900-2300 niveau, met volledig uitrekenen vóór je zet.",
    "gemiste vork/dubbele aanval": "Thema-puzzels 'Fork' en 'Double attack' (Lichess Puzzle "
                                   "Themes) tot je ze patroonmatig ziet.",
    "vork/dubbele aanval toegelaten": "Let op paard-velden en ongedekte stukken op dezelfde "
                                      "lijn/diagonaal; thema 'Fork' ook vanuit de verdediger.",
    "gemiste mat": "Matpatronen in 2-4 (thema's 'Mate in 2/3', 'Back rank', 'Smothered').",
    "mat toegestaan": "Koningsveiligheid: luchtgaten, onderste rij en checks van de "
                      "tegenstander altijd eerst bekijken.",
    "onderste rij": "Thema 'Back rank mate': maak tijdig luft (h3/h6) in het middenspel.",
    "gemiste materiaalwinst": "Thema 'Hanging piece' en 'Capturing defender': scan elke zet "
                              "op ongedekte vijandelijke stukken.",
    "gemiste penning": "Thema's 'Pin' en 'Skewer'.",
    "gemiste promotie": "Thema 'Promotion' en 'Advanced pawn'; vrijpionnen tellen in "
                        "eindspelen.",
    "promotie toegelaten": "Vrijpionnen van de tegenstander tijdig blokkeren (thema "
                           "'Advanced pawn').",
    "koningsaanval toegestaan": "Koningsveiligheid: eerst verdedigen, dan pas actief "
                                "worden; thema 'Attacking f2/f7' en 'Kingside attack'.",
    "eindspeltechniek": "Eindspeltechniek: torens- en pionneneindspelen (Lucena, Philidor, "
                        "oppositie, actieve koning). Speel winnende posities uit tegen "
                        "Stockfish.",
    "positioneel/plan": "Plannen maken in het middenspel: pionnenstructuren en "
                        "stukkenactiviteit; analyseer per partij één kritiek moment zonder "
                        "engine.",
}


def build_plan(s: dict) -> dict:
    """Return {'focus': [...], 'openings': [...], 'themes': [...], 'week': [...]}."""
    focus: list[str] = []
    ph = s["phases"]
    worst_phase = max(("opening", "middlegame", "endgame"),
                      key=lambda p: ph[p]["mistake"] + ph[p]["blunder"])
    focus.append(
        f"**{PHASE_NL[worst_phase].capitalize()}** is de fase met de meeste fouten "
        f"({ph[worst_phase]['mistake'] + ph[worst_phase]['blunder']:.1f} fouten/blunders per "
        f"100 zetten, gem. verlies {ph[worst_phase]['acpl']} cp per zet).")

    t = s["time"]
    buckets = t["clock_buckets"]
    calm = buckets.get("> 50%", {}).get("blunder", 0)
    rush = buckets.get("< 10%", {}).get("blunder", 0)
    if rush > 1.5 * calm and rush > 0:
        focus.append(
            f"**Tijdnood kost punten**: met <10% bedenktijd blunder je {rush:.1f}× per 100 "
            f"zetten, tegenover {calm:.1f}× met >50% op de klok. {t['time_trouble_games']}% "
            f"van je partijen kom je in tijdnood; {t['lost_on_time']} partijen verloor je op "
            f"tijd ({t['lost_on_time_while_better']} daarvan stond je niet slechter).")
    if t["fast_error_share"] >= 25:
        focus.append(
            f"**Te snel gespeeld**: {t['fast_error_share']}% van je fouten speelde je in "
            f"minder dan 3 seconden terwijl je nog ruim tijd had. Bouw een vaste "
            f"blunder-check in op kritieke momenten (slagen, schaak, dreigingen).")

    c = s["conversion"]
    if c["winning_games"]:
        thrown = c["drawn_from_winning"] + c["lost_from_winning"]
        pct = round(100 * thrown / c["winning_games"])
        if pct >= 10:
            focus.append(
                f"**Gewonnen stellingen afmaken**: in {c['winning_games']} partijen stond je "
                f"gewonnen (≥85% winstkans), maar {thrown} daarvan ({pct}%) werden geen "
                f"winst; dat is {c['points_thrown']} weggegeven punten.")

    openings = []
    for o in s["openings"]:
        if o["vs_expected"] <= -1.5 and len(openings) < 4:
            why = (f"{o['games']} partijen met {COLOR_NL[o['color']]}, score {o['score']}%, "
                   f"{o['vs_expected']:+} punten t.o.v. verwachting (rating)")
            if o["opening_acpl"] >= 25:
                why += f"; veel fouten al in de opening (gem. {o['opening_acpl']} cp/zet)"
                action = ("Theorie opfrissen: herhaal de hoofdlijnen tot zet 10-12 met een "
                          "repertoire-tool (Chessable / Lichess Study) en speel thematische "
                          "posities tegen een engine.")
            else:
                action = ("De opening zelf gaat redelijk; leer de typische middenspelplannen "
                          "(bekijk 5 masterpartijen in deze structuur) of overweeg een "
                          "solidere variant.")
            weak = [x for x in o.get("move_lines", []) if x["score"] < o["score"]]
            if weak:
                w = weak[0]
                why += f". Grootste probleem: {w['line']} ({w['games']} partijen, {w['score']}%)"
            openings.append({"name": o["family"], "color": o["color"], "why": why,
                             "action": action, "lines": o["top_lines"]})
    best = [o for o in sorted(s["openings"], key=lambda o: -o["vs_expected"])
            if o["vs_expected"] >= 1.5][:3]

    themes = []
    for motif, n in s["motifs"]["total"][:6]:
        if motif in MOTIF_ADVICE:
            themes.append({"motif": motif, "count": n, "advice": MOTIF_ADVICE[motif]})

    week = [
        ("Ma", "30 min tactiek op je zwakste thema's (zie punt 2) + 1 rapidpartij 15+10."),
        ("Di", "30 min eindspeltraining (torens- en pionneneindspelen) + analyse 1 leerzame "
               "partij uit de lijst, eerst zónder engine."),
        ("Wo", "Openingswerk: 30 min op de openingen die je moet bijstellen."),
        ("Do", "30 min tactiek (gemengd, 'rated' puzzels) + 2 rapidpartijen 15+10 met "
               "bewuste tijdsverdeling (max. 10% van je tijd op de opening)."),
        ("Vr", "Rust of blitz voor plezier (max. 5 partijen; stop na 2 verliespartijen op rij)."),
        ("Za", "Lange partij (30+0 of trager / clubpartij) en die meteen zelf analyseren."),
        ("Zo", "Wekelijkse review: draai `chess-insights all` opnieuw en vergelijk je fouten "
               "per fase en tijdnood-cijfers met vorige week."),
    ]
    return {"focus": focus, "openings": openings, "best_openings": best,
            "themes": themes, "week": week}
