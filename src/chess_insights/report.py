"""Render statistics + training plan as a self-contained HTML dashboard and
a Markdown report (the Markdown version renders nicely on GitHub)."""

from __future__ import annotations

import html
import json
from datetime import date

from .plan import COLOR_NL, PHASE_NL, build_plan

TC_NL = {"bullet": "Bullet", "blitz": "Blitz", "rapid": "Rapid", "classical": "Klassiek",
         "daily": "Daily (correspondentie)"}
RESULT_NL = {"win": "winst", "draw": "remise", "loss": "verlies"}
PLATFORM_NL = {"chesscom": "Chess.com", "lichess": "Lichess"}
SERIES = ["var(--s1)", "var(--s2)", "var(--s3)"]

CSS = """
.viz-root{color-scheme:light;--surface-1:#fff;--surface-2:#f6f6f4;--text-primary:#191919;
--text-secondary:#666;--grid:#e4e4e4;--s1:#257de0;--s2:#f47230;--s3:#00b894;--pos:#257de0;
--neg:#ec4647;--mid:#efefef}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--surface-1:#191919;
--surface-2:#222;--text-primary:#efefef;--text-secondary:#9c9c9c;--grid:#333;--s1:#338ced;
--s2:#e76624;--s3:#00a888;--pos:#338ced;--neg:#eb6263;--mid:#383838}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
.viz-root{background:var(--surface-1);color:var(--text-primary);min-height:100vh}
main{max-width:1080px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:40px 0 8px;padding-top:8px;
border-top:1px solid var(--grid)}h3{font-size:16px;margin:20px 0 6px}
.sub{color:var(--text-secondary);margin:0 0 20px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.tile{background:var(--surface-2);border-radius:10px;padding:12px 14px}
.tile .v{font-size:26px;font-weight:650;white-space:nowrap}
.tile .v.sm{font-size:19px;line-height:39px}.tile .l{color:var(--text-secondary);font-size:13px}
table{border-collapse:collapse;width:100%;font-size:14px;margin:8px 0;table-layout:fixed}
table.auto{table-layout:auto}td.nw{white-space:nowrap}
th:first-child,td:first-child{width:26%}table.auto th:first-child,table.auto td:first-child{width:auto}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid)}
th{color:var(--text-secondary);font-weight:600}td.n,th.n{text-align:right;
font-variant-numeric:tabular-nums}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:24px}
svg text{fill:var(--text-primary);font-size:12px}svg .muted{fill:var(--text-secondary)}
svg .gridline{stroke:var(--grid)}svg rect:hover,svg circle:hover{opacity:.8}
.focus li{margin:6px 0}.note{color:var(--text-secondary);font-size:13px}
a{color:var(--s1)}code{background:var(--surface-2);padding:1px 4px;border-radius:4px}
.legend{display:flex;gap:16px;font-size:13px;color:var(--text-secondary)}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
"""


def esc(x) -> str:
    return html.escape(str(x))


def hbar(items: list[tuple[str, float, str]], unit: str = "", diverging: bool = False,
         width: int = 480) -> str:
    """Horizontal bar chart as inline SVG. items = (label, value, tooltip)."""
    if not items:
        return "<p class='note'>Geen data.</p>"
    label_w, row_h, pad = 190, 26, 50
    vals = [v for _, v, _ in items]
    lo, hi = (min(0, min(vals)), max(0, max(vals)))
    left_pad = pad if lo < 0 else 0          # room for labels of negative bars
    right_pad = pad if hi > 0 else 8
    plot_w = width - label_w - left_pad - right_pad
    span = (hi - lo) or 1
    origin = label_w + left_pad
    x0 = origin + plot_w * (0 - lo) / span
    h = row_h * len(items) + 8
    out = [f'<svg viewBox="0 0 {width} {h}" width="100%" role="img">']
    out.append(f'<line class="gridline" x1="{x0:.1f}" x2="{x0:.1f}" y1="0" y2="{h}"/>')
    for i, (label, v, tip) in enumerate(items):
        y = i * row_h + 4
        x1 = origin + plot_w * (v - lo) / span
        left, w = min(x0, x1), max(2.0, abs(x1 - x0))
        color = ("var(--pos)" if v >= 0 else "var(--neg)") if diverging else "var(--s1)"
        out.append(f'<text x="{label_w - 8}" y="{y + 15}" text-anchor="end">{esc(label)}</text>')
        out.append(f'<rect x="{left:.1f}" y="{y + 4}" width="{w:.1f}" height="{row_h - 10}" '
                   f'rx="4" fill="{color}"><title>{esc(tip)}</title></rect>')
        tx = (x1 + 6) if v >= 0 else (x1 - 6)
        anchor = "start" if v >= 0 else "end"
        out.append(f'<text class="muted" x="{tx:.1f}" y="{y + 15}" text-anchor="{anchor}">'
                   f'{v:+g}{unit}</text>' if diverging else
                   f'<text class="muted" x="{tx:.1f}" y="{y + 15}">{v:g}{unit}</text>')
    out.append("</svg>")
    return "".join(out)


def line_chart(series: dict[str, list[tuple[str, int]]], width: int = 960,
               height: int = 260) -> str:
    """Monthly rating lines, one per time class, labelled at the line end."""
    series = {k: v for k, v in series.items() if len(v) >= 3}
    if not series:
        return "<p class='note'>Geen ratingdata.</p>"
    months = sorted({m for v in series.values() for m, _ in v})
    vals = [r for v in series.values() for _, r in v]
    lo, hi = min(vals) - 25, max(vals) + 25
    ml, mr, mt, mb = 44, 70, 10, 24
    pw, ph = width - ml - mr, height - mt - mb
    X = lambda m: ml + pw * months.index(m) / max(1, len(months) - 1)  # noqa: E731
    Y = lambda v: mt + ph * (1 - (v - lo) / (hi - lo))  # noqa: E731
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" role="img">']
    step = 100 if hi - lo > 300 else 50
    for g in range(int(lo // step + 1) * step, int(hi) + 1, step):
        out.append(f'<line class="gridline" x1="{ml}" x2="{ml + pw}" y1="{Y(g):.1f}" '
                   f'y2="{Y(g):.1f}"/><text class="muted" x="{ml - 6}" y="{Y(g) + 4:.1f}" '
                   f'text-anchor="end">{g}</text>')
    for i, m in enumerate(months):
        if i % max(1, len(months) // 8) == 0:
            out.append(f'<text class="muted" x="{X(m):.1f}" y="{height - 6}" '
                       f'text-anchor="middle">{m}</text>')
    for i, (name, pts) in enumerate(series.items()):
        col = SERIES[i % len(SERIES)]
        d = " ".join(f"{'M' if j == 0 else 'L'}{X(m):.1f},{Y(v):.1f}"
                     for j, (m, v) in enumerate(pts))
        out.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="2"/>')
        for m, v in pts:
            out.append(f'<circle cx="{X(m):.1f}" cy="{Y(v):.1f}" r="5" fill="transparent">'
                       f'<title>{TC_NL.get(name, name)} {m}: {v}</title></circle>')
        m, v = pts[-1]
        out.append(f'<text x="{X(m) + 6:.1f}" y="{Y(v) + 4:.1f}">{TC_NL.get(name, name)} '
                   f'{v}</text>')
    out.append("</svg>")
    return "".join(out)


def _summary_table(groups: dict, label_map: dict) -> str:
    rows = "".join(
        f"<tr><td>{esc(label_map.get(k, k))}</td><td class=n>{s['games']}</td>"
        f"<td class=n>{s['win']}/{s['draw']}/{s['loss']}</td><td class=n>{s['score']}%</td>"
        f"<td class=n>{s['vs_expected']:+}</td><td class=n>{s['accuracy']}</td>"
        f"<td class=n>{s['acpl']}</td></tr>" for k, s in groups.items())
    return ("<table><tr><th></th><th class=n>Partijen</th><th class=n>W/R/V</th>"
            "<th class=n>Score</th><th class=n>± verwachting</th><th class=n>Nauwk.</th>"
            f"<th class=n>ACPL</th></tr>{rows}</table>")


def render_html(user: str, s: dict, meta: dict) -> str:
    plan = build_plan(s)
    o = s["overview"]
    ph = s["phases"]
    t = s["time"]
    c = s["conversion"]
    parts = [f"<!DOCTYPE html><html lang=nl><head><meta charset=utf-8>"
             f"<meta name=viewport content='width=device-width,initial-scale=1'>"
             f"<title>Schaakanalyse {esc(user)}</title><style>{CSS}</style></head>"
             f"<body><div class=viz-root><main>"]
    parts.append(f"<h1>Schaakanalyse: {esc(user)}</h1><p class=sub>{o['games']} partijen "
                 f"({o['first']} t/m {o['last']}) · Stockfish {esc(meta.get('engine', ''))}, "
                 f"{meta.get('nodes', 0):,} nodes per stelling · gegenereerd {date.today()}</p>")
    parts.append("<div class=tiles>" + "".join(
        f"<div class=tile><div class='v{' sm' if len(str(v)) > 8 else ''}'>{v}</div>"
        f"<div class=l>{lab}</div></div>" for v, lab in [
            (o["games"], "partijen"), (f"{o['score']}%", "score"),
            (f"{o['win']}/{o['draw']}/{o['loss']}", "winst / remise / verlies"),
            (f"{o['vs_expected']:+}", "punten t.o.v. rating-verwachting"),
            (o["acpl"], "gem. centipion-verlies per zet"),
            (f"{t['time_trouble_games']}%", "partijen met tijdnood (<10% klok)")]) + "</div>")

    # Focus points
    parts.append("<h2>Belangrijkste zwakke punten</h2><ol class=focus>" +
                 "".join(f"<li>{_md_inline(f)}</li>" for f in plan["focus"]) + "</ol>")

    # Results
    parts.append("<h2>Resultaten per tijdsformaat, kleur en platform</h2>")
    parts.append(_summary_table(s["by_time_class"], TC_NL))
    parts.append(_summary_table(s["by_color"], {"white": "Wit", "black": "Zwart"}))
    parts.append(_summary_table(s["by_platform"], PLATFORM_NL))
    parts.append("<p class=note>± verwachting = behaalde punten min verwachte punten op basis "
                 "van het ratingverschil (Elo-formule). Negatief = je verliest hier punten. "
                 "Nauwkeurigheid volgens de Lichess-formule; ACPL = gemiddeld centipion-verlies "
                 "per zet.</p>")
    parts.append("<h3>Rating per maand (Chess.com)</h3>" + line_chart(s["rating"]))

    # Openings
    parts.append("<h2>Openingen: waar win en verlies je punten?</h2>")
    grid = []
    for color in ("white", "black"):
        ops = [x for x in s["openings"] if x["color"] == color]
        items = [(x["family"], x["vs_expected"],
                  f"{x['games']} partijen, score {x['score']}%, opening-ACPL {x['opening_acpl']}")
                 for x in sorted(ops, key=lambda x: x["vs_expected"])]
        grid.append(f"<div><h3>Met {COLOR_NL[color]} (punten t.o.v. verwachting)</h3>"
                    f"{hbar(items, diverging=True)}</div>")
    parts.append("<div class=grid2>" + "".join(grid) + "</div>")
    rows = "".join(
        f"<tr><td>{esc(x['family'])}</td><td>{COLOR_NL[x['color']]}</td>"
        f"<td class=n>{x['games']}</td><td class=n>{x['score']}%</td>"
        f"<td class=n>{x['vs_expected']:+}</td><td class=n>{x['opening_acpl']}</td>"
        f"<td class=n>{x['accuracy']}</td></tr>"
        for x in sorted(s["openings"], key=lambda x: (x["color"], -x["games"])))
    parts.append("<table><tr><th>Opening</th><th>Kleur</th><th class=n>Partijen</th>"
                 "<th class=n>Score</th><th class=n>± verw.</th><th class=n>ACPL opening</th>"
                 f"<th class=n>Nauwk.</th></tr>{rows}</table>"
                 "<p class=note>Alleen openingen met minstens 12 partijen per kleur.</p>")

    # Phases
    parts.append("<h2>Fouten per fase</h2><div class=grid2>")
    parts.append("<div><h3>Fouten + blunders per 100 zetten</h3>" + hbar(
        [(PHASE_NL[p].capitalize(), round(ph[p]["mistake"] + ph[p]["blunder"], 2),
          f"{ph[p]['moves']} zetten") for p in PHASE_NL]) + "</div>")
    parts.append("<div><h3>Gemiddeld centipion-verlies per zet</h3>" + hbar(
        [(PHASE_NL[p].capitalize(), ph[p]["acpl"], f"nauwkeurigheid {ph[p]['accuracy']}")
         for p in PHASE_NL], unit=" cp") + "</div></div>")
    rows = "".join(f"<tr><td>{PHASE_NL[p].capitalize()}</td><td class=n>{ph[p]['moves']}</td>"
                   f"<td class=n>{ph[p]['inaccuracy']}</td><td class=n>{ph[p]['mistake']}</td>"
                   f"<td class=n>{ph[p]['blunder']}</td><td class=n>{ph[p]['acpl']}</td></tr>"
                   for p in PHASE_NL)
    parts.append("<table><tr><th>Fase</th><th class=n>Zetten</th><th class=n>Onnauwk./100"
                 "</th><th class=n>Fouten/100</th><th class=n>Blunders/100</th>"
                 f"<th class=n>ACPL</th></tr>{rows}</table>")
    tcrows = "".join(f"<tr><td>{TC_NL.get(tc, tc)}</td>" + "".join(
        f"<td class=n>{v.get(p, '–')}</td>" for p in PHASE_NL) + "</tr>"
        for tc, v in ph["errors_by_time_class"].items())
    parts.append("<h3>Fouten + blunders per 100 zetten, per tijdsformaat</h3><table><tr><th>"
                 "</th><th class=n>Opening</th><th class=n>Middenspel</th><th class=n>"
                 f"Eindspel</th></tr>{tcrows}</table>")
    parts.append("<p class=note>Onnauwkeurigheid / fout / blunder = verlies van ≥10 / ≥20 / ≥30 "
                 "procentpunt winstkans (Lichess-definitie). Fase: eindspel bij ≤6 stukken "
                 "(excl. pionnen en koningen), opening tot zet 15 zolang de stelling nog niet "
                 "vereenvoudigd of ontwikkeld is.</p>")

    # Patterns
    parts.append("<h2>Terugkerende patronen in je fouten en blunders</h2><div class=grid2>")
    parts.append("<div><h3>Alle fasen</h3>" + hbar(
        [(m, n, f"{n} keer") for m, n in s["motifs"]["total"][:10]]) + "</div><div>")
    for p in PHASE_NL:
        top = s["motifs"]["by_phase"].get(p, [])[:3]
        if top:
            parts.append(f"<h3>{PHASE_NL[p].capitalize()}</h3><p>" + ", ".join(
                f"{esc(m)} ({n})" for m, n in top) + "</p>")
    parts.append("</div></div><p class=note>Patronen worden heuristisch herkend uit de "
                 "zet van de engine en zijn hoofdvariant (bv. de tegenstander slaat een ongedekt "
                 "stuk, of de beste zet was een vork). Zie README voor de definities.</p>")

    # Time
    b = t["clock_buckets"]
    parts.append("<h2>Tijdsgebruik</h2><div class=grid2>")
    parts.append("<div><h3>Blunders per 100 zetten, naar resterende klok</h3>" + hbar(
        [(k, v["blunder"], f"{v['moves']} zetten, fouten+blunders {v['mistake_or_blunder']}")
         for k, v in b.items()]) + "</div>")
    spent = t["spent_by_phase"]
    srows = "".join(f"<tr><td>{TC_NL[tc]}</td>" + "".join(
        f"<td class=n>{v[p]['median_s'] if p in v else '–'} s</td>" for p in PHASE_NL) + "</tr>"
        for tc, v in spent.items())
    parts.append("<div><h3>Mediane bedenktijd per zet</h3><table><tr><th></th><th class=n>"
                 "Opening</th><th class=n>Middenspel</th><th class=n>Eindspel</th></tr>"
                 f"{srows}</table><ul><li>{t['time_trouble_games']}% van je partijen kom je "
                 f"onder 10% van je bedenktijd (score in die partijen: "
                 f"{t['time_trouble_score']}%).</li><li>{t['lost_on_time']} keer verloren op "
                 f"tijd, waarvan {t['lost_on_time_while_better']} keer in een gelijke of betere "
                 f"stelling; {t['won_on_time']} keer gewonnen op tijd.</li><li>"
                 f"{t['fast_error_share']}% van je fouten speelde je in &lt;3 s terwijl je nog "
                 f"&gt;30% van je tijd had.</li></ul></div></div>")

    # Conversion and losses
    los = s["losses"]
    parts.append("<h2>Waar verlies je punten?</h2><div class=grid2><div>")
    parts.append(f"<h3>Gewonnen stellingen</h3><p>In <b>{c['winning_games']}</b> partijen stond "
                 f"je gewonnen (≥85% winstkans): {c['converted']} gewonnen, "
                 f"{c['drawn_from_winning']} remise, {c['lost_from_winning']} verloren "
                 f"(<b>{c['points_thrown']}</b> punten weggegeven). Omgekeerd stond je in "
                 f"{c['losing_games']} partijen verloren en redde je {c['saved_draw']} remises "
                 f"en {c['comeback_win']} overwinningen.</p></div><div>")
    parts.append("<h3>Hoe eindigen je verliespartijen?</h3>" + hbar(
        [(k, v, f"{v} partijen") for k, v in los["how"].items()]))
    parts.append("<h3>Fase van de beslissende fout</h3>" + hbar(
        [(PHASE_NL.get(k, k), v, f"{v} verliespartijen") for k, v in
         sorted(los["decisive_phase"].items(), key=lambda kv: -kv[1])]) + "</div></div>")

    # Plan
    parts.append(_plan_html(plan))
    parts.append(_lessons_html(s["lessons"]))
    parts.append("<p class=note>Gemaakt met <code>chess-insights</code>. Data: publieke "
                 "Chess.com- en Lichess-API. Analyse: Stockfish.</p></main></div></body></html>")
    return "".join(parts)


def _md_inline(text: str) -> str:
    out = esc(text)
    while "**" in out:
        out = out.replace("**", "<b>", 1).replace("**", "</b>", 1)
    return out


def _plan_html(plan: dict) -> str:
    p = ["<h2>Persoonlijk trainingsplan</h2><h3>1. Openingen bijstellen</h3>"]
    if plan["openings"]:
        p.append("<ul>" + "".join(
            f"<li><b>{esc(o['name'])}</b> ({COLOR_NL[o['color']]}): {esc(o['why'])}. "
            f"{esc(o['action'])} <span class=note>Meest gespeeld: "
            f"{esc('; '.join(o['lines']))}</span></li>" for o in plan["openings"]) + "</ul>")
    else:
        p.append("<p>Geen opening scoort duidelijk onder verwachting.</p>")
    if plan["best_openings"]:
        p.append("<p>Behouden (scoren boven verwachting): " + ", ".join(
            f"<b>{esc(o['family'])}</b> met {COLOR_NL[o['color']]} ({o['vs_expected']:+})"
            for o in plan["best_openings"]) + ".</p>")
    p.append("<h3>2. Tactische en technische thema's</h3><ol>" + "".join(
        f"<li><b>{esc(t['motif'])}</b> ({t['count']}×): {esc(t['advice'])}</li>"
        for t in plan["themes"]) + "</ol>")
    p.append("<h3>3. Weekschema</h3><table class=auto>" + "".join(
        f"<tr><td><b>{d}</b></td><td>{esc(x)}</td></tr>" for d, x in plan["week"]) + "</table>")
    return "".join(p)


def _lessons_html(lessons: list[dict]) -> str:
    rows = "".join(
        f"<tr><td>{i}</td><td class=nw><a href='{esc(x['url'])}'>{x['date']}</a></td>"
        f"<td>{TC_NL.get(x['time_class'], x['time_class'])}</td>"
        f"<td>{COLOR_NL[x['color']]} vs {esc(x['opponent'])} ({x['opp_rating']})</td>"
        f"<td>{RESULT_NL[x['result']]}</td><td>{esc(x['opening'])}</td>"
        f"<td>zet {x['move_no']}: <b>{esc(x['san'])}</b> (beter: {esc(x['best'] or '?')}) – "
        f"{PHASE_NL[x['phase']]}, winstkans −{x['drop']} pp; {esc(', '.join(x['motifs']))}</td></tr>"
        for i, x in enumerate(lessons, 1))
    return ("<h3>4. Je leerzaamste eigen partijen</h3><p class=note>Geselecteerd op grootte van "
            "de beslissende fout, weggegeven voordeel en tempo (tragere partijen wegen zwaarder)."
            " Analyseer ze eerst zelf, dan met de engine.</p><table class=auto><tr><th>#</th><th>Datum"
            "</th><th>Tempo</th><th>Partij</th><th>Uitslag</th><th>Opening</th><th>Kritiek "
            f"moment</th></tr>{rows}</table><p class=note>pp = procentpunt winstkans die de zet "
            "kostte.</p>")


def render_markdown(user: str, s: dict, meta: dict) -> str:
    plan = build_plan(s)
    o, ph, t, c = s["overview"], s["phases"], s["time"], s["conversion"]
    L = [f"# Schaakanalyse: {user}", "",
         f"{o['games']} partijen ({o['first']} t/m {o['last']}), Stockfish "
         f"{meta.get('engine', '')} met {meta.get('nodes', 0):,} nodes per stelling.", "",
         f"**Score {o['score']}%** ({o['win']} winst / {o['draw']} remise / {o['loss']} "
         f"verlies), {o['vs_expected']:+} punten t.o.v. rating-verwachting, ACPL {o['acpl']}.",
         "", "## Belangrijkste zwakke punten", ""]
    L += [f"{i}. {f}" for i, f in enumerate(plan["focus"], 1)]
    L += ["", "## Resultaten per tijdsformaat", "",
          "| Tempo | Partijen | W/R/V | Score | ± verwachting | ACPL |", "|---|---:|---:|---:|---:|---:|"]
    L += [f"| {TC_NL.get(k, k)} | {v['games']} | {v['win']}/{v['draw']}/{v['loss']} | "
          f"{v['score']}% | {v['vs_expected']:+} | {v['acpl']} |"
          for k, v in s["by_time_class"].items()]
    L += ["", "## Resultaten per kleur", "", "| Kleur | Partijen | Score | ± verwachting |",
          "|---|---:|---:|---:|"]
    L += [f"| {COLOR_NL[k]} | {v['games']} | {v['score']}% | {v['vs_expected']:+} |"
          for k, v in s["by_color"].items()]
    L += ["", "## Openingen (≥12 partijen per kleur, slechtste eerst)", "",
          "| Opening | Kleur | Partijen | Score | ± verwachting | ACPL opening |",
          "|---|---|---:|---:|---:|---:|"]
    L += [f"| {x['family']} | {COLOR_NL[x['color']]} | {x['games']} | {x['score']}% | "
          f"{x['vs_expected']:+} | {x['opening_acpl']} |" for x in s["openings"]]
    L += ["", "## Fouten per fase (per 100 zetten)", "",
          "| Fase | Onnauwkeurigheden | Fouten | Blunders | ACPL |", "|---|---:|---:|---:|---:|"]
    L += [f"| {PHASE_NL[p]} | {ph[p]['inaccuracy']} | {ph[p]['mistake']} | {ph[p]['blunder']} | "
          f"{ph[p]['acpl']} |" for p in PHASE_NL]
    L += ["", "## Tijdsgebruik", "", "| Resterende klok | Zetten | Blunders/100 |",
          "|---|---:|---:|"]
    L += [f"| {k} | {v['moves']} | {v['blunder']} |" for k, v in t["clock_buckets"].items()]
    L += ["", f"- Tijdnood (<10% klok) in {t['time_trouble_games']}% van de partijen.",
          f"- {t['lost_on_time']}× verloren op tijd ({t['lost_on_time_while_better']}× in een "
          f"gelijke/betere stelling).",
          f"- {t['fast_error_share']}% van de fouten in <3 s gespeeld met nog >30% tijd.",
          f"- Gewonnen stellingen (≥85%): {c['winning_games']}, waarvan "
          f"{c['drawn_from_winning']} remise en {c['lost_from_winning']} verlies "
          f"({c['points_thrown']} punten weggegeven).", "",
          "## Terugkerende patronen", ""]
    L += [f"- {m}: {n}×" for m, n in s["motifs"]["total"]]
    L += ["", "## Trainingsplan", "", "### Openingen bijstellen", ""]
    L += [f"- **{o_['name']}** ({COLOR_NL[o_['color']]}): {o_['why']}. {o_['action']}"
          for o_ in plan["openings"]] or ["- Geen opening scoort duidelijk onder verwachting."]
    L += ["", "### Tactische thema's", ""]
    L += [f"{i}. **{x['motif']}** ({x['count']}×): {x['advice']}"
          for i, x in enumerate(plan["themes"], 1)]
    L += ["", "### Weekschema", "", "| Dag | Training |", "|---|---|"]
    L += [f"| {d} | {x} |" for d, x in plan["week"]]
    L += ["", "### Leerzaamste eigen partijen", "",
          "| # | Partij | Tempo | Uitslag | Kritiek moment |", "|---:|---|---|---|---|"]
    L += [f"| {i} | [{x['date']} vs {x['opponent']}]({x['url']}) | {x['time_class']} | "
          f"{RESULT_NL[x['result']]} | zet {x['move_no']} {x['san']} (beter {x['best']}), "
          f"winstkans −{x['drop']} pp, {', '.join(x['motifs'])} |"
          for i, x in enumerate(s["lessons"], 1)]
    return "\n".join(L) + "\n"


def summary_json(s: dict) -> str:
    """Statistics without per-move rows, for reuse in other tools."""
    return json.dumps({k: v for k, v in s.items() if not k.startswith("_")},
                      indent=2, ensure_ascii=False, default=str)
