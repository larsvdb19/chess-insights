"""Ask Claude about your own games.

The web app's chat panel sends questions here. Claude (Anthropic Messages API,
manual tool-use loop) answers by calling local tools that query the analysed
games: overview statistics, game lists, a single game move by move with engine
evaluations, openings, instructive games and the training plan. The data never
leaves the machine except for what those tool results return to the API.

Credentials, in order: a key saved from the app (``data/secrets.json``, which
lives in the git-ignored data folder), ``ANTHROPIC_API_KEY``, or an
``ant auth login`` profile (the SDK picks the last two up by itself).
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

import chess

from . import stats
from .app import filter_rows, game_list, summary

log = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"
MAX_TOOL_ROUNDS = 12
MAX_TOOL_RESULT_CHARS = 60_000

SYSTEM = """Je bent een schaaktrainer die een club-/online speler helpt beter te worden aan de \
hand van zijn eigen partijen. De speler heet {user} op Chess.com/Lichess en speelt rond \
{rating}.

Je hebt tools die de lokale database van zijn partijen bevragen. Elke partij is met Stockfish \
geanalyseerd: per eigen zet de evaluatie voor/na (centipionnen vanuit zijn standpunt), het \
verlies aan winstkans (procentpunten), een classificatie (onnauwkeurigheid >=10, fout >=20, \
blunder >=30 pp), de fase en heuristische patroonlabels. Gebruik de tools om je antwoorden op \
echte data te baseren; verzin geen partijen, zetten of cijfers. Als een vraag over "mijn" \
partijen gaat, filter dan zoals de speler bedoelt (tijdsformaat, kleur, periode, opening).

Regels:
- Antwoord in het Nederlands, tenzij de speler een andere taal gebruikt.
- Wees concreet: noem partijen met datum, tegenstander en link, zetten in SAN met zetnummer.
- Leg uit *waarom* een zet slecht was en wat het idee achter de betere zet is, op het niveau \
van een ~2000-speler. De engine-zet en evaluaties komen uit de data; je eigen uitleg is \
interpretatie, zeg dat als je twijfelt.
- Sluit waar nuttig af met 1-3 concrete trainingsacties.
- Houd het compact; gebruik korte alinea's en opsommingen.

Samenvatting van alle partijen bij de start van dit gesprek:
{overview}"""

FILTER_SCHEMA = {
    "type": "object",
    "description": "Optionele filters; laat weg wat niet nodig is.",
    "properties": {
        "period": {"type": "string", "enum": ["", "30d", "90d", "6m", "1y"],
                   "description": "Periode tot vandaag; leeg = alles."},
        "tc": {"type": "string",
               "description": "Tijdsformaten, komma-gescheiden: bullet, blitz, rapid, classical, daily."},
        "color": {"type": "string", "enum": ["", "white", "black"]},
        "family": {"type": "string", "description": "Openingsfamilie, bv. 'Sicilian Defense'."},
        "phase": {"type": "string", "enum": ["", "opening", "middlegame", "endgame"],
                  "description": "Beperk foutstatistieken tot deze fase."},
        "platform": {"type": "string", "enum": ["", "chesscom", "lichess"]},
    },
    "additionalProperties": False,
}

TOOLS = [
    {
        "name": "get_overview",
        "description": "Statistieken voor een selectie partijen: score, resultaat t.o.v. "
                       "rating-verwachting, nauwkeurigheid, fouten per fase, tijdsgebruik en "
                       "tijdnood, omzetten van gewonnen stellingen, terugkerende foutpatronen, "
                       "hoe partijen verloren gaan, en de voortgang per maand/week.",
        "input_schema": {"type": "object", "properties": {"filters": FILTER_SCHEMA},
                         "additionalProperties": False},
    },
    {
        "name": "list_games",
        "description": "Lijst van partijen (nieuwste eerst, of gesorteerd) met id, datum, "
                       "tempo, kleur, tegenstander, uitslag, opening, nauwkeurigheid, aantal "
                       "fouten/blunders en de grootste fout. Gebruik de id met get_game.",
        "input_schema": {
            "type": "object",
            "properties": {
                "filters": FILTER_SCHEMA,
                "result": {"type": "string", "enum": ["", "win", "draw", "loss"]},
                "opponent": {"type": "string", "description": "Deel van de naam van de tegenstander."},
                "sort": {"type": "string", "enum": ["recent", "oldest", "worst_accuracy",
                                                    "best_accuracy", "most_blunders",
                                                    "biggest_mistake"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_game",
        "description": "Eén partij zet voor zet: SAN, klok, en voor de eigen zetten de "
                       "evaluatie voor/na, winstkansverlies, classificatie, beste zet volgens "
                       "Stockfish met de verwachte voortzetting, en patroonlabels.",
        "input_schema": {
            "type": "object",
            "properties": {"game_id": {"type": "string", "description": "id uit list_games, "
                                       "bv. 'chesscom:1234' (een partij-URL mag ook)."}},
            "required": ["game_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_openings",
        "description": "Openingen per kleur met aantal partijen, score, punten t.o.v. "
                       "rating-verwachting, fouten in de openingsfase en de slechtst "
                       "scorende zetvolgordes.",
        "input_schema": {"type": "object", "properties": {"filters": FILTER_SCHEMA},
                         "additionalProperties": False},
    },
    {
        "name": "get_instructive_games",
        "description": "De leerzaamste partijen: grote beslissende fouten, liefst in partijen "
                       "die gewonnen of gelijk stonden, met kritieke zet, betere zet en labels.",
        "input_schema": {
            "type": "object",
            "properties": {"filters": FILTER_SCHEMA,
                           "limit": {"type": "integer", "minimum": 1, "maximum": 30}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_training_plan",
        "description": "Het automatisch berekende trainingsplan (focuspunten, openingen om "
                       "bij te stellen, tactische thema's, weekschema) voor een selectie.",
        "input_schema": {"type": "object", "properties": {"filters": FILTER_SCHEMA},
                         "additionalProperties": False},
    },
]

_FILTER_KEYS = ("period", "tc", "color", "family", "phase", "platform")


def _filters(inp: dict) -> dict:
    f = inp.get("filters") or {}
    if not isinstance(f, dict):
        raise ValueError("filters moet een object zijn")
    return {k: str(f[k]) for k in _FILTER_KEYS if f.get(k)}


class Tools:
    """The functions behind :data:`TOOLS`, working on the web app's rows."""

    def __init__(self, store):
        self.store = store

    def run(self, name: str, inp: dict) -> str:
        fn = getattr(self, f"t_{name}", None)
        if fn is None or name not in {t["name"] for t in TOOLS}:
            raise ValueError(f"onbekende tool {name}")
        if not isinstance(inp, dict):
            raise ValueError("input moet een object zijn")
        out = json.dumps(fn(inp), ensure_ascii=False, default=str, separators=(",", ":"))
        if len(out) > MAX_TOOL_RESULT_CHARS:
            out = out[:MAX_TOOL_RESULT_CHARS] + '..."(ingekort: gebruik strengere filters)"'
        return out

    def _rows(self, inp):
        f = _filters(inp)
        return filter_rows(self.store.rows, f), f

    def t_get_overview(self, inp):
        rows, f = self._rows(inp)
        s = summary(rows, f)
        if not s.get("n_games"):
            return {"n_games": 0}
        keep = ("n_games", "overview", "by_time_class", "by_color", "by_platform", "phases",
                "time", "conversion", "losses", "rating", "selected")
        out = {k: s[k] for k in keep if k in s}
        out["motifs"] = s["motifs_selected"][:12]
        out["progress"] = s["progress"]["points"]
        return out

    def t_list_games(self, inp):
        rows, f = self._rows(inp)
        if inp.get("result"):
            rows = [r for r in rows if r["game"]["result"] == inp["result"]]
        if inp.get("opponent"):
            q = str(inp["opponent"]).lower()
            rows = [r for r in rows if q in r["game"]["opponent"].lower()]
        games = game_list(rows, f.get("phase"), limit=len(rows))
        key = {"oldest": lambda g: g["date"], "worst_accuracy": lambda g: g["accuracy"],
               "best_accuracy": lambda g: -g["accuracy"], "most_blunders": lambda g: -g["blunders"],
               "biggest_mistake": lambda g: -(g["worst"] or {}).get("drop", 0)}.get(inp.get("sort"))
        if key:
            games.sort(key=key)
        limit = max(1, min(50, int(inp.get("limit") or 15)))
        for g in games:
            g.pop("family", None)
        return {"total": len(games), "games": games[:limit]}

    def t_get_game(self, inp):
        gid = str(inp.get("game_id", "")).strip()
        row = next((r for r in self.store.rows if r["game"]["id"] == gid
                    or r["game"]["url"].rstrip("/") == gid.rstrip("/")
                    or r["game"]["id"].split(":", 1)[-1] == gid), None)
        if row is None:
            raise ValueError(f"partij {gid!r} niet gevonden; gebruik een id uit list_games")
        g = row["game"]
        mine = {m.ply: m for m in row["moves"]}
        board = chess.Board()
        moves = []
        for ply, uci in enumerate(g["moves"]):
            move = chess.Move.from_uci(uci)
            entry = {"n": f"{ply // 2 + 1}{'.' if ply % 2 == 0 else '...'}",
                     "san": board.san(move)}
            clocks = g.get("clocks") or []
            if ply < len(clocks) and clocks[ply] is not None:
                entry["clock_s"] = round(clocks[ply])
            m = mine.get(ply)
            if m:
                entry.update(me=True, eval_before=m.cp_before, eval_after=m.cp_after,
                             drop_pp=round(m.drop, 1), phase=m.phase)
                if m.cls:
                    entry.update(cls=m.cls, best=m.best_san, motifs=m.motifs)
                if m.spent is not None:
                    entry["spent_s"] = round(m.spent, 1)
            board.push(move)
            moves.append(entry)
        return {"id": g["id"], "url": g["url"], "date": g["date"], "time_class": g["time_class"],
                "time_control": f"{g['base_s']}+{g['inc_s']}", "color": g["color"],
                "opponent": g["opponent"], "my_rating": g["my_rating"],
                "opp_rating": g["opp_rating"], "result": g["result"],
                "termination": g["termination"], "opening": g["opening"], "eco": g["eco"],
                "accuracy": round(row["accuracy"], 1), "max_win_pct": round(row["max_wp"]),
                "note": "eval_* in centipionnen vanuit het standpunt van de speler "
                        "(10000 = mat); drop_pp = verlies aan winstkans",
                "moves": moves}

    def t_get_openings(self, inp):
        rows, _ = self._rows(inp)
        ops = stats._openings(rows, min_games=max(3, min(12, len(rows) // 150)))
        return sorted(ops, key=lambda o: o["vs_expected"])

    def t_get_instructive_games(self, inp):
        rows, f = self._rows(inp)
        lessons = stats._lessons(rows, n=200)
        if f.get("phase"):
            lessons = [x for x in lessons if x["phase"] == f["phase"]]
        ids = {r["game"]["url"]: r["game"]["id"] for r in rows}
        limit = max(1, min(30, int(inp.get("limit") or 10)))
        return [dict(x, id=ids.get(x["url"])) for x in lessons[:limit]]

    def t_get_training_plan(self, inp):
        rows, f = self._rows(inp)
        s = summary(rows, f)
        return s.get("plan", {})


# --------------------------------------------------------------------- credentials

def secrets_path(data: Path) -> Path:
    return data / "secrets.json"


def saved_key(data: Path) -> str | None:
    p = secrets_path(data)
    try:
        return json.loads(p.read_text(encoding="utf-8")).get("anthropic_api_key") if p.exists() else None
    except (OSError, json.JSONDecodeError):
        return None


def save_key(data: Path, key: str | None) -> None:
    p = secrets_path(data)
    if not key:
        p.unlink(missing_ok=True)
        return
    data.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"anthropic_api_key": key.strip()}), encoding="utf-8")
    try:
        p.chmod(0o600)
    except OSError:  # pragma: no cover - Windows
        pass


def credential_source(data: Path) -> str | None:
    if saved_key(data):
        return "key"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return "env"
    return None  # an `ant auth login` profile may still work; the SDK checks that


def sdk_available() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


# ------------------------------------------------------------------------- chat

def _overview_text(rows: list[dict]) -> str:
    if not rows:
        return "(nog geen geanalyseerde partijen)"
    s = summary(rows, {})
    o = s["overview"]
    tc = Counter(r["game"]["time_class"] for r in rows)
    ph = s["phases"]
    lines = [
        f"- {o['games']} partijen van {o['first']} t/m {o['last']}: "
        + ", ".join(f"{n} {k}" for k, n in tc.most_common()),
        f"- score {o['score']}% ({o['win']}/{o['draw']}/{o['loss']}), "
        f"{o['vs_expected']:+} punten t.o.v. rating-verwachting, nauwkeurigheid {o['accuracy']}",
        "- fouten+blunders per 100 zetten: " + ", ".join(
            f"{p} {ph[p]['mistake'] + ph[p]['blunder']:.1f}" for p in stats.PHASES),
        "- laatste rating: " + ", ".join(f"{k} {v[-1][1]}" for k, v in s["rating"].items() if v),
        "- belangrijkste focuspunten: " + " | ".join(
            f.replace("**", "") for f in s["plan"]["focus"][:3]),
    ]
    return "\n".join(lines)


class Chat:
    """Conversations kept in memory; each question runs as a background job so
    the page can show which tools Claude is using while it works."""

    def __init__(self, store, user: str):
        self.store, self.user = store, user
        self.tools = Tools(store)
        self.conversations: dict[str, dict] = {}
        self.jobs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def _client(self):
        import anthropic
        key = saved_key(self.store.data)
        return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()

    def _new_conversation(self) -> dict:
        rows = self.store.rows
        ratings = sorted(r["game"]["my_rating"] for r in rows[-300:] if r["game"]["my_rating"])
        rating = ratings[len(ratings) // 2] if ratings else "?"
        system = SYSTEM.format(user=self.user, rating=rating, overview=_overview_text(rows))
        return {"system": system, "messages": [], "created": time.time()}

    def ask(self, conversation_id: str | None, question: str, context: dict | None = None) -> dict:
        question = (question or "").strip()
        if not question:
            raise ValueError("lege vraag")
        with self._lock:
            if not conversation_id or conversation_id not in self.conversations:
                conversation_id = uuid.uuid4().hex
                self.conversations[conversation_id] = self._new_conversation()
            conv = self.conversations[conversation_id]
            if conv.get("busy"):
                raise RuntimeError("Claude is nog bezig met de vorige vraag.")
            conv["busy"] = True
            job_id = uuid.uuid4().hex
            self.jobs[job_id] = {"id": job_id, "conversation_id": conversation_id,
                                 "status": "running", "steps": [], "reply": None, "error": None}
        threading.Thread(target=self._run, args=(conv, self.jobs[job_id], question, context),
                         daemon=True, name="claude-chat").start()
        return self.jobs[job_id]

    def job(self, job_id: str) -> dict | None:
        return self.jobs.get(job_id)

    def _run(self, conv: dict, job: dict, question: str, context: dict | None) -> None:
        import anthropic
        text = question
        f = {k: v for k, v in (context or {}).items() if k in _FILTER_KEYS and v}
        if f:
            text += ("\n\n(Filters die nu in het dashboard aanstaan, gebruik ze als de vraag "
                     f"daarover gaat: {json.dumps(f, ensure_ascii=False)})")
        messages = conv["messages"]
        start = len(messages)
        messages.append({"role": "user", "content": text})
        try:
            client = self._client()
            for _ in range(MAX_TOOL_ROUNDS):
                response = client.beta.messages.create(
                    model=MODEL,
                    max_tokens=16000,
                    system=conv["system"],
                    tools=TOOLS,
                    messages=messages,
                    output_config={"effort": "medium"},
                    cache_control={"type": "ephemeral"},
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                )
                # Append the full content (thinking, fallback and tool_use blocks included).
                messages.append({"role": "assistant", "content": response.content})
                if response.stop_reason == "refusal":
                    job["reply"] = ("Claude kan deze vraag niet beantwoorden. "
                                    "Probeer het anders te formuleren.")
                    break
                if response.stop_reason == "pause_turn":
                    continue
                calls = [b for b in response.content if b.type == "tool_use"]
                if response.stop_reason != "tool_use" or not calls:
                    job["reply"] = "\n\n".join(b.text for b in response.content
                                               if b.type == "text").strip() or "(geen antwoord)"
                    break
                results = []
                for call in calls:
                    job["steps"].append({"tool": call.name, "input": call.input})
                    try:
                        content, err = self.tools.run(call.name, call.input), False
                    except Exception as exc:  # tool errors go back to Claude
                        content, err = f"Fout: {exc}", True
                    results.append({"type": "tool_result", "tool_use_id": call.id,
                                    "content": content, "is_error": err})
                messages.append({"role": "user", "content": results})
            else:
                job["reply"] = ("Claude had te veel stappen nodig voor deze vraag; probeer "
                                "een concretere vraag.")
                # Close the open tool round so the conversation stays valid.
                messages.append({"role": "assistant", "content": job["reply"]})
            job["status"] = "done"
        except anthropic.AuthenticationError:
            self._fail(conv, start, job, "auth", "Geen geldige Claude-aanmelding. Sla een API-key op "
                       "via het tandwiel in het chatvenster of meld je aan met `ant auth login`.")
        except anthropic.PermissionDeniedError as exc:
            self._fail(conv, start, job, "auth", f"Geen toegang: {exc.message}")
        except anthropic.RateLimitError:
            self._fail(conv, start, job, "rate", "Te veel verzoeken; probeer het zo opnieuw.")
        except anthropic.BadRequestError as exc:
            msg = exc.message
            if "credit balance" in msg.lower():
                msg = ("Je Anthropic-tegoed is op. Vul het aan in de Claude Console "
                       "(platform.claude.com, Billing).")
            self._fail(conv, start, job, "request", msg)
        except anthropic.APIStatusError as exc:
            self._fail(conv, start, job, "api", f"API-fout {exc.status_code}: {exc.message}")
        except anthropic.APIConnectionError:
            self._fail(conv, start, job, "network", "Geen verbinding met de Claude API.")
        except TypeError as exc:  # SDK found no credentials at all
            self._fail(conv, start, job, "auth", "Geen Claude-aanmelding gevonden. Sla een API-key op "
                       f"via het tandwiel of gebruik `ant auth login`. ({exc})")
        finally:
            conv["busy"] = False

    @staticmethod
    def _fail(conv: dict, start: int, job: dict, kind: str, message: str) -> None:
        log.warning("Claude-chat: %s", message)
        # Drop the unanswered turn (it may end in an open tool call) so the
        # user can simply ask again; earlier turns stay untouched.
        del conv["messages"][start:]
        job.update(status="error", error=message, error_kind=kind)
