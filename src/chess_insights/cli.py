"""Command-line interface: ``chess-insights {fetch,analyse,report,all}``."""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

from . import engine, parse, report, stats


def _games_path(data: Path) -> Path:
    return data / "games.jsonl"


def cmd_fetch(args) -> None:
    from .fetch import fetch_all
    raw = args.data / "raw"
    fetch_all(args.user, raw, years=args.years, platforms=tuple(args.platforms))
    games = parse.load_raw(raw, args.user)
    _games_path(args.data).write_text(
        "".join(json.dumps(g.to_dict()) + "\n" for g in games), encoding="utf-8")
    print(f"{len(games)} partijen opgeslagen in {_games_path(args.data)}")


def _load_games(data: Path) -> list[dict]:
    path = _games_path(data)
    if not path.exists():
        sys.exit(f"{path} bestaat niet: draai eerst `chess-insights fetch`.")
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def cmd_analyse(args) -> None:
    games = _load_games(args.data)
    games.sort(key=lambda g: -len(g["moves"]))  # long games first: better load balance
    engine.analyse_all(games, args.data / "analysis.jsonl", nodes=args.nodes,
                       workers=args.workers, stockfish=args.stockfish, limit=args.limit)


def _engine_version(path: str | None) -> str:
    try:
        exe = engine.find_stockfish(path)
        out = subprocess.run([exe], input="quit\n", capture_output=True, text=True, timeout=10)
        return out.stdout.split("\n")[0].replace("Stockfish ", "").split(" by ")[0]
    except Exception:  # pragma: no cover - cosmetic only
        return ""


def cmd_report(args) -> None:
    games = _load_games(args.data)
    analyses = engine.load_cache(args.data / "analysis.jsonl")
    if not analyses:
        sys.exit("Geen analyses gevonden: draai eerst `chess-insights analyse`.")
    s = stats.build(games, analyses)
    nodes = max(a["nodes"] for a in analyses.values())
    meta = {"engine": _engine_version(args.stockfish), "nodes": nodes}
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(report.render_html(args.user, s, meta), encoding="utf-8")
    (out / "REPORT.md").write_text(report.render_markdown(args.user, s, meta), encoding="utf-8")
    (out / "summary.json").write_text(report.summary_json(s), encoding="utf-8")
    print(f"Rapport geschreven naar {out}/index.html en {out}/REPORT.md "
          f"({s['n_games']} geanalyseerde partijen)")


def cmd_all(args) -> None:
    cmd_fetch(args)
    cmd_analyse(args)
    cmd_report(args)


def _user(args) -> str:
    """Username from the command line, else from data/config.json (remembered)."""
    from .sync import load_config, save_config
    if getattr(args, "user", None):
        save_config(args.data, user=args.user)
        return args.user
    user = load_config(args.data).get("user")
    if not user and sys.stdin.isatty():
        user = input("Je Chess.com/Lichess-gebruikersnaam: ").strip()
        if user:
            save_config(args.data, user=user)
    if not user:
        sys.exit("Geef je gebruikersnaam op, bv. `chess-insights serve larsvdb16` "
                 "(wordt daarna onthouden).")
    return user


def _sync_kwargs(args) -> dict:
    from .sync import load_config, save_config
    if args.stockfish:  # remember a custom Stockfish path for scheduled runs
        save_config(args.data, stockfish=args.stockfish)
    return {"platforms": tuple(args.platforms), "years": args.years, "nodes": args.nodes,
            "workers": args.workers,
            "stockfish": args.stockfish or load_config(args.data).get("stockfish")}


def cmd_sync(args) -> None:
    from .sync import SyncLocked, sync
    try:
        st = sync(_user(args), args.data, **_sync_kwargs(args))
    except SyncLocked as exc:
        print(exc)
        return
    if st.get("error"):
        sys.exit(f"Sync mislukt: {st['error']}")
    print(f"{st['new_games']} nieuwe partijen, {st['total_games']} in totaal"
          + (f", {st['pending_analysis']} nog niet geanalyseerd" if st["pending_analysis"] else ""))


def cmd_serve(args) -> None:
    from .app import serve
    user, kwargs = _user(args), _sync_kwargs(args)
    try:
        engine.find_stockfish(kwargs["stockfish"])
    except FileNotFoundError:
        print("Let op: Stockfish niet gevonden. Het dashboard werkt, maar nieuwe partijen worden "
              "pas geanalyseerd als je één keer start met --stockfish <pad naar stockfish>.")
    serve(user, args.data, host=args.host, port=args.port, every_h=args.every,
          open_browser=not args.no_browser, **kwargs)


def cmd_schedule(args) -> None:
    from . import schedule
    if args.action == "install":
        print(schedule.install(_user(args), args.data, args.every))
    elif args.action == "remove":
        print(schedule.remove())
    else:
        print(schedule.status())


def cmd_shortcut(args) -> None:
    from .shortcut import create
    print(create())


def cmd_mcp(args) -> None:
    from . import mcp_server
    if args.action == "install":
        print(mcp_server.install(args.data))
    else:
        mcp_server.serve(args.data)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="chess-insights",
                                description="Analyseer je eigen schaakpartijen met Stockfish.")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, needs_user=True):
        if needs_user:
            sp.add_argument("user", help="gebruikersnaam (Chess.com en/of Lichess)")
        sp.add_argument("--data", type=Path, default=Path("data"), help="datamap (default: data)")

    def fetch_opts(sp):
        sp.add_argument("--years", type=float, default=2.0, help="periode in jaren (default 2)")
        sp.add_argument("--platforms", nargs="+", default=["chesscom", "lichess"],
                        choices=["chesscom", "lichess"])

    def engine_opts(sp):
        sp.add_argument("--nodes", type=int, default=engine.DEFAULT_NODES,
                        help=f"Stockfish-nodes per stelling (default {engine.DEFAULT_NODES})")
        sp.add_argument("--workers", type=int, default=None, help="parallelle engines")
        sp.add_argument("--stockfish", default=None, help="pad naar Stockfish")
        sp.add_argument("--limit", type=int, default=None, help="max. aantal nieuwe partijen")

    def report_opts(sp):
        sp.add_argument("--out", type=Path, default=Path("reports"), help="uitvoermap")
        if not any(a.dest == "stockfish" for a in sp._actions):
            sp.add_argument("--stockfish", default=None)

    sp = sub.add_parser("fetch", help="partijen downloaden")
    common(sp); fetch_opts(sp); sp.set_defaults(func=cmd_fetch)  # noqa: E702
    sp = sub.add_parser("analyse", aliases=["analyze"], help="partijen analyseren met Stockfish")
    common(sp, needs_user=False); engine_opts(sp); sp.set_defaults(func=cmd_analyse)  # noqa: E702
    sp = sub.add_parser("report", help="dashboard en trainingsplan maken")
    common(sp); report_opts(sp); sp.set_defaults(func=cmd_report)  # noqa: E702
    sp = sub.add_parser("all", help="fetch + analyse + report")
    common(sp); fetch_opts(sp); engine_opts(sp); report_opts(sp)  # noqa: E702
    sp.set_defaults(func=cmd_all)

    def opt_user(sp):
        sp.add_argument("user", nargs="?", help="gebruikersnaam (wordt onthouden in data/config.json)")
        sp.add_argument("--data", type=Path, default=Path("data"), help="datamap (default: data)")

    sp = sub.add_parser("sync", help="alleen nieuwe partijen ophalen en analyseren")
    opt_user(sp); fetch_opts(sp); engine_opts(sp); sp.set_defaults(func=cmd_sync)  # noqa: E702
    sp = sub.add_parser("serve", help="interactieve webapp op localhost starten")
    opt_user(sp); fetch_opts(sp); engine_opts(sp)  # noqa: E702
    sp.add_argument("--port", type=int, default=8765)
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--every", type=float, default=6.0,
                    help="automatisch synchroniseren elke N uur zolang de app draait (0 = uit)")
    sp.add_argument("--no-browser", action="store_true", help="browser niet automatisch openen")
    sp.set_defaults(func=cmd_serve)
    sp = sub.add_parser("schedule", help="periodieke sync via cron/launchd/Taakplanner")
    sp.add_argument("action", choices=["install", "remove", "status"])
    opt_user(sp)
    sp.add_argument("--every", type=int, default=6, help="interval in uren (1-23, default 6)")
    sp.set_defaults(func=cmd_schedule)
    sp = sub.add_parser("shortcut", help="snelkoppeling met icoon op het bureaublad maken")
    sp.set_defaults(func=cmd_shortcut)
    sp = sub.add_parser("mcp", help="MCP-server voor Claude Desktop / Claude Code")
    sp.add_argument("action", nargs="?", default="serve", choices=["serve", "install"])
    sp.add_argument("--data", type=Path, default=Path("data"), help="datamap (default: data)")
    sp.set_defaults(func=cmd_mcp)
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    args.func(args)


if __name__ == "__main__":
    main()
