"""MCP server: use the game data from Claude Desktop or Claude Code.

``chess-insights mcp`` speaks the Model Context Protocol over stdio and offers
the same tools as the in-app chat (:mod:`assistant`). Questions are then asked
in a normal Claude conversation, so they run on the user's Claude plan instead
of the pay-per-use API. ``chess-insights mcp install`` registers the server
with Claude Desktop.
"""

from __future__ import annotations

import json
import os
import platform
import sys
from pathlib import Path

from .assistant import Tools

NAME = "schaaktool"

INSTRUCTIONS = """Deze server geeft toegang tot de eigen online schaakpartijen van de gebruiker \
(Chess.com/Lichess), allemaal geanalyseerd met Stockfish: per eigen zet evaluatie voor/na \
(centipionnen vanuit zijn standpunt), verlies aan winstkans in procentpunten, classificatie \
(onnauwkeurigheid >=10, fout >=20, blunder >=30), fase en patroonlabels. Baseer antwoorden \
over zijn spel op deze tools, verzin geen partijen of cijfers, noem partijen met datum, \
tegenstander en link en zetten in SAN met zetnummer. Begin bij brede vragen met get_overview; \
gebruik list_games + get_game om concrete partijen te bespreken. Filters: period (30d, 90d, \
6m, 1y), tc (bullet, blitz, rapid, classical, daily; komma-gescheiden), color (white/black), \
family (openingsfamilie), phase (opening, middlegame, endgame), platform (chesscom/lichess)."""


def _f(period, tc, color, family, phase, platform_):
    return {"filters": {k: v for k, v in {"period": period, "tc": tc, "color": color,
                                          "family": family, "phase": phase,
                                          "platform": platform_}.items() if v}}


def build_server(data: Path):
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    from .app import Store

    store = Store(data)
    tools = Tools(store)

    def call(name: str, inp: dict) -> str:
        store.reload()  # picks up games added by a sync since the last call
        try:
            return tools.run(name, inp)
        except ValueError as exc:  # bad input: tell Claude what to fix
            raise ToolError(str(exc)) from None

    server = MCPServer(NAME, instructions=INSTRUCTIONS)

    def get_overview(period: str = "", tc: str = "", color: str = "", family: str = "",
                     phase: str = "", platform: str = "") -> str:
        """Statistieken voor een selectie partijen: score t.o.v. rating-verwachting,
        nauwkeurigheid, fouten per fase, tijdsgebruik/tijdnood, omzetten van gewonnen
        stellingen, foutpatronen, hoe partijen verloren gaan en voortgang per maand/week."""
        return call("get_overview", _f(period, tc, color, family, phase, platform))

    def list_games(period: str = "", tc: str = "", color: str = "", family: str = "",
                   phase: str = "", platform: str = "", result: str = "", opponent: str = "",
                   sort: str = "recent", limit: int = 15) -> str:
        """Partijen met id, datum, tempo, kleur, tegenstander, uitslag, opening,
        nauwkeurigheid, fouten/blunders en grootste fout. result: win/draw/loss.
        sort: recent, oldest, worst_accuracy, best_accuracy, most_blunders,
        biggest_mistake. Gebruik de id met get_game."""
        inp = _f(period, tc, color, family, phase, platform)
        inp.update(result=result, opponent=opponent, sort=sort, limit=limit)
        return call("list_games", inp)

    def get_game(game_id: str) -> str:
        """Eén partij zet voor zet: SAN, klok, en per eigen zet evaluatie voor/na,
        winstkansverlies, classificatie, beste zet volgens Stockfish en patroonlabels.
        game_id komt uit list_games (een partij-URL mag ook)."""
        return call("get_game", {"game_id": game_id})

    def get_openings(period: str = "", tc: str = "", color: str = "", family: str = "",
                     phase: str = "", platform: str = "") -> str:
        """Openingen per kleur: partijen, score, punten t.o.v. rating-verwachting,
        fouten in de openingsfase en slechtst scorende zetvolgordes."""
        return call("get_openings", _f(period, tc, color, family, phase, platform))

    def get_instructive_games(period: str = "", tc: str = "", color: str = "",
                              family: str = "", phase: str = "", platform: str = "",
                              limit: int = 10) -> str:
        """De leerzaamste partijen: grote beslissende fouten met kritieke zet,
        betere zet en patroonlabels."""
        inp = _f(period, tc, color, family, phase, platform)
        inp["limit"] = limit
        return call("get_instructive_games", inp)

    def get_training_plan(period: str = "", tc: str = "", color: str = "", family: str = "",
                          phase: str = "", platform: str = "") -> str:
        """Het berekende trainingsplan: focuspunten, openingen om bij te stellen,
        tactische thema's en weekschema."""
        return call("get_training_plan", _f(period, tc, color, family, phase, platform))

    for fn in (get_overview, list_games, get_game, get_openings, get_instructive_games,
               get_training_plan):
        server.add_tool(fn, structured_output=False)
    return server


def serve(data: Path) -> None:
    build_server(data).run("stdio")


# ------------------------------------------------------------------ installation

def server_entry(data: Path) -> dict:
    exe = Path(sys.executable)
    return {"command": str(exe), "args": ["-m", "chess_insights", "mcp", "serve",
                                          "--data", str(data.resolve())]}


def desktop_config_paths() -> list[Path]:
    """Claude Desktop config locations (the Windows Store build has its own)."""
    system = platform.system()
    if system == "Windows":
        out = [Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Claude"]
        pkgs = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Packages"
        if pkgs.is_dir():
            out += [p / "LocalCache" / "Roaming" / "Claude" for p in pkgs.glob("Claude_*")]
    elif system == "Darwin":
        out = [Path.home() / "Library" / "Application Support" / "Claude"]
    else:
        out = [Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Claude"]
    return [p / "claude_desktop_config.json" for p in out]


def install(data: Path, paths: list[Path] | None = None) -> str:
    """Add (or update) the server in every Claude Desktop config found."""
    paths = paths or desktop_config_paths()
    # Always write the primary location; also every other config dir that exists
    # (the Windows Store build may read either one).
    existing = paths[:1] + [p for p in paths[1:] if p.parent.is_dir()]
    done = []
    for p in existing:
        cfg = {}
        if p.exists():
            try:
                cfg = json.loads(p.read_text(encoding="utf-8") or "{}")
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{p} is geen geldige JSON ({exc}); pas het bestand eerst aan.") from None
            p.with_suffix(".json.bak").write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        cfg.setdefault("mcpServers", {})[NAME] = server_entry(data)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        done.append(str(p))
    entry = server_entry(data)
    cc = " ".join([f'"{entry["command"]}"'] + [f'"{a}"' if " " in a else a for a in entry["args"]])
    return ("Toegevoegd aan Claude Desktop: " + ", ".join(done) +
            "\nLet op: Claude Desktop overschrijft dit bestand als het open staat. Sluit het dus eerst"
            " volledig af (Taakbeheer), voer dit commando opnieuw uit en start Claude daarna."
            f"\nVoor Claude Code: claude mcp add {NAME} -- {cc}")
