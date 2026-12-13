"""Local web app: ``chess-insights serve`` starts an interactive dashboard on
http://localhost:8765 with filters, progress over time, instructive games and
a training plan, plus an optional built-in scheduler that syncs new games.

Only the standard library is used (``http.server``), so there is nothing extra
to install. The page itself is a single static file (``web/index.html``) that
talks to a small JSON API:

========================  ====================================================
``GET  /api/meta``        user, filter options, sync status
``GET  /api/summary``     statistics, progress series and plan for a filter
``GET  /api/games``       game list for a filter
``GET  /api/sync``        sync status
``POST /api/sync``        start a sync in the background
========================  ====================================================
"""

from __future__ import annotations

import json
import logging
import pickle
import socket
import threading
import time
import webbrowser
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from statistics import mean
from urllib.parse import parse_qs, urlparse

from . import engine, stats
from . import sync as sync_mod
from .plan import build_plan

log = logging.getLogger(__name__)

CACHE_VERSION = 1
FILTER_KEYS = ("period", "tc", "color", "family", "phase", "platform")


# --------------------------------------------------------------------------- data

class Store:
    """Games + analyses turned into report rows, reloaded when the files change."""

    def __init__(self, data: Path):
        self.data = data
        self.rows: list[dict] = []
        self._sig: tuple = ()
        self._lock = threading.Lock()
        self.version = 0

    def _file_sig(self) -> tuple:
        out = []
        for name in ("games.jsonl", "analysis.jsonl"):
            p = self.data / name
            out.append((p.stat().st_mtime_ns, p.stat().st_size) if p.exists() else None)
        return tuple(out)

    def reload(self, force: bool = False) -> bool:
        """(Re)build rows if the data files changed. Only new or re-analysed
        games are evaluated; the rest come from an on-disk pickle cache."""
        with self._lock:
            sig = self._file_sig()
            if sig == self._sig and not force:
                return False
            t0 = time.time()
            games = sync_mod.load_games(self.data)
            analyses = engine.load_cache(self.data / "analysis.jsonl")
            cache_file = self.data / ".rows-cache.pkl"
            cached: dict[str, tuple[int, dict]] = {}
            if self.rows:
                cached = {r["game"]["id"]: (r["_nodes"], r) for r in self.rows}
            elif cache_file.exists():
                try:
                    with cache_file.open("rb") as fh:
                        blob = pickle.load(fh)
                    if blob.get("v") == CACHE_VERSION:
                        cached = blob["rows"]
                except Exception:  # corrupt / incompatible cache: rebuild
                    cached = {}
            rows, fresh = [], 0
            for g in games:
                a = analyses.get(g["id"])
                if not a:
                    continue
                hit = cached.get(g["id"])
                if hit and hit[0] == a["nodes"]:
                    r = hit[1]
                    r["game"] = g
                else:
                    r = stats.game_row(g, a)
                    if r is None:
                        continue
                    r["_nodes"] = a["nodes"]
                    fresh += 1
                rows.append(r)
            if fresh:
                tmp = cache_file.with_suffix(".tmp")
                with tmp.open("wb") as fh:
                    pickle.dump({"v": CACHE_VERSION,
                                 "rows": {r["game"]["id"]: (r["_nodes"], r) for r in rows}},
                                fh, protocol=pickle.HIGHEST_PROTOCOL)
                tmp.replace(cache_file)
            self.rows = rows
            self._sig = sig
            self.version += 1
            _cached_summary.cache_clear()
            log.info("%d partijen geladen (%d nieuw geëvalueerd) in %.1fs",
                     len(rows), fresh, time.time() - t0)
            return True


def _period_start(period: str, today: date) -> str | None:
    days = {"30d": 30, "90d": 90, "6m": 183, "1y": 365}.get(period)
    return (today - timedelta(days=days)).isoformat() if days else None


def filter_rows(rows: list[dict], f: dict, today: date | None = None) -> list[dict]:
    start = _period_start(f.get("period", ""), today or date.today())
    tcs = set(filter(None, f.get("tc", "").split(",")))
    out = []
    for r in rows:
        g = r["game"]
        if start and g["date"] < start:
            continue
        if tcs and g["time_class"] not in tcs:
            continue
        if f.get("color") and g["color"] != f["color"]:
            continue
        if f.get("family") and g["family"] != f["family"]:
            continue
        if f.get("platform") and g["platform"] != f["platform"]:
            continue
        out.append(r)
    return out


def _bucket(d: str, weekly: bool) -> str:
    if not weekly:
        return d[:7]
    day = date.fromisoformat(d)
    return (day - timedelta(days=day.weekday())).isoformat()


def progress(rows: list[dict], phase: str | None) -> dict:
    """Per-month (or per-week for short periods) series for the progress chart."""
    if not rows:
        return {"unit": "month", "points": [], "rating": {}}
    dates = sorted(r["game"]["date"] for r in rows)
    weekly = (date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days <= 120
    groups = defaultdict(list)
    for r in rows:
        groups[_bucket(r["game"]["date"], weekly)].append(r)
    points = []
    for k in sorted(groups):
        rs = groups[k]
        ms = [m for r in rs for m in r["moves"] if not phase or m.phase == phase]
        errs = Counter(m.cls for m in ms)
        exp = [(r["score"], r["expected"]) for r in rs if r["expected"] is not None]
        points.append({
            "period": k, "games": len(rs),
            "score": round(100 * mean(r["score"] for r in rs), 1),
            "vs_expected": round(sum(s - e for s, e in exp) / len(exp), 3) if exp else 0,
            "accuracy": round(mean(m.accuracy for m in ms), 1) if ms else None,
            "blunders": round(100 * errs["blunder"] / len(ms), 2) if ms else None,
            "errors": round(100 * (errs["blunder"] + errs["mistake"]) / len(ms), 2) if ms else None,
        })
    rating = defaultdict(dict)
    for r in sorted(rows, key=lambda r: r["game"]["date"]):
        g = r["game"]
        if g["platform"] == "chesscom" and g["my_rating"] and g["time_class"] != "daily":
            rating[g["time_class"]][_bucket(g["date"], weekly)] = g["my_rating"]
    return {"unit": "week" if weekly else "month", "points": points,
            "rating": {k: sorted(v.items()) for k, v in rating.items()}}


def _phase_errors(rows: list[dict], phase: str | None) -> dict:
    ms = [m for r in rows for m in r["moves"] if not phase or m.phase == phase]
    c = Counter(m.cls for m in ms)
    n = len(ms)
    rate = lambda x: round(100 * x / n, 2) if n else 0  # noqa: E731
    return {"moves": n, "blunders": rate(c["blunder"]),
            "errors": rate(c["blunder"] + c["mistake"]),
            "accuracy": round(mean(m.accuracy for m in ms), 1) if n else 0}


def _motifs(rows: list[dict], phase: str | None) -> list:
    c = Counter(t for r in rows for m in r["moves"]
                if m.cls in ("mistake", "blunder") and (not phase or m.phase == phase)
                for t in m.motifs)
    return c.most_common()


def summary(rows: list[dict], f: dict) -> dict:
    phase = f.get("phase") or None
    if not rows:
        return {"n_games": 0}
    s = stats.aggregate(rows)
    s.pop("_rows", None)
    # Smaller selections still get an opening table (the report uses >= 12 games).
    s["openings"] = stats._openings(rows, min_games=max(3, min(12, len(rows) // 150)))
    plan = build_plan(s)
    lessons = stats._lessons(rows, n=200)
    if phase:
        lessons = [x for x in lessons if x["phase"] == phase]
    for x in lessons:
        x["id"] = next((r["game"]["id"] for r in rows if r["game"]["url"] == x["url"]), x["url"])
    s.update(plan=plan, lessons=lessons[:30], progress=progress(rows, phase),
             selected=_phase_errors(rows, phase), motifs_selected=_motifs(rows, phase))
    return s


@lru_cache(maxsize=64)
def _cached_summary(store_id: int, version: int, key: tuple) -> str:
    store = _STORES[store_id]
    f = dict(key)
    return json.dumps(summary(filter_rows(store.rows, f), f), ensure_ascii=False, default=str)


_STORES: dict[int, Store] = {}


def game_list(rows: list[dict], phase: str | None, limit: int = 200) -> list[dict]:
    out = []
    for r in sorted(rows, key=lambda r: (r["game"]["date"], r["game"]["id"]), reverse=True)[:limit]:
        g = r["game"]
        ms = [m for m in r["moves"] if not phase or m.phase == phase]
        c = Counter(m.cls for m in ms)
        worst = max(ms, key=lambda m: m.drop) if ms else None
        out.append({
            "id": g["id"], "url": g["url"], "date": g["date"], "time_class": g["time_class"],
            "color": g["color"], "opponent": g["opponent"], "my_rating": g["my_rating"],
            "opp_rating": g["opp_rating"], "result": g["result"], "opening": g["opening"],
            "family": g["family"], "accuracy": round(r["accuracy"], 1),
            "acpl": round(r["acpl"]), "blunders": c["blunder"], "mistakes": c["mistake"],
            "moves": len(g["moves"]) // 2 + len(g["moves"]) % 2,
            "worst": None if not worst or worst.drop < 10 else {
                "move_no": worst.ply // 2 + 1, "san": worst.san, "best": worst.best_san,
                "drop": round(worst.drop), "phase": worst.phase},
        })
    return out


# ---------------------------------------------------------------------- scheduler

class Syncer:
    """Runs :func:`sync.sync` in a background thread, now or every N hours."""

    def __init__(self, store: Store, user: str, every_h: float, **sync_kwargs):
        self.store, self.user, self.every_h = store, user, every_h
        self.kwargs = sync_kwargs
        self.thread: threading.Thread | None = None
        self.next_run: datetime | None = None
        self._stop = threading.Event()

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start_now(self) -> bool:
        if self.running:
            return False
        self.thread = threading.Thread(target=self._run, daemon=True, name="sync")
        self.thread.start()
        return True

    def _run(self) -> None:
        try:
            sync_mod.sync(self.user, self.store.data, **self.kwargs)
        except sync_mod.SyncLocked:
            log.info("Sync overgeslagen: er loopt al een andere sync.")
        except Exception:
            log.exception("Sync mislukt")
        self.store.reload()

    def schedule(self) -> None:
        if self.every_h <= 0:
            return
        threading.Thread(target=self._loop, daemon=True, name="scheduler").start()

    def _loop(self) -> None:
        last = sync_mod.load_state(self.store.data).get("last_sync")
        interval = timedelta(hours=self.every_h)
        due = (datetime.fromisoformat(last) + interval) if last else datetime.now(timezone.utc)
        while not self._stop.is_set():
            now = datetime.now(timezone.utc)
            self.next_run = max(due, now)
            if now >= due:
                self.start_now()
                if self.thread:
                    self.thread.join()
                due = datetime.now(timezone.utc) + interval
                continue
            self._stop.wait(min(60.0, (due - now).total_seconds()))

    def status(self) -> dict:
        st = sync_mod.load_state(self.store.data)
        st["running"] = self.running or bool(st.get("running") and
                                             (self.store.data / ".sync.lock").exists())
        st["every_h"] = self.every_h
        st["next_run"] = self.next_run.isoformat(timespec="seconds") if self.next_run else None
        return st


# --------------------------------------------------------------------------- http

def _index_html() -> bytes:
    return resources.files("chess_insights").joinpath("web/index.html").read_bytes()


def _icon_png() -> bytes:
    return resources.files("chess_insights").joinpath("web/icon.png").read_bytes()


def _claude_status(store: Store) -> dict:
    from . import assistant
    return {"sdk": assistant.sdk_available(), "source": assistant.credential_source(store.data),
            "model": assistant.MODEL}


def make_handler(store: Store, syncer: Syncer, user: str, chat=None):
    _STORES[id(store)] = store
    if chat is None:
        from .assistant import Chat
        chat = Chat(store, user)

    class Handler(BaseHTTPRequestHandler):
        server_version = "chess-insights"

        def log_message(self, fmt, *args):  # quiet: only log errors
            if args and str(args[1]).startswith(("4", "5")):
                log.warning("%s %s", self.path, args[1])

        def _send(self, body: bytes | str, ctype: str = "application/json", code: int = 200):
            if isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200):
            self._send(json.dumps(obj, ensure_ascii=False, default=str), code=code)

        def do_GET(self):  # noqa: N802
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            f = tuple(sorted((k, q[k]) for k in FILTER_KEYS if q.get(k)))
            if url.path in ("/", "/index.html"):
                return self._send(_index_html(), "text/html")
            if url.path in ("/favicon.ico", "/icon.png"):
                return self._send(_icon_png(), "image/png")
            store.reload()
            if url.path == "/api/meta":
                fams = Counter(r["game"]["family"] for r in store.rows)
                dates = [r["game"]["date"] for r in store.rows]
                return self._json({
                    "user": user, "n_games": len(store.rows),
                    "first": min(dates, default=""), "last": max(dates, default=""),
                    "families": [{"name": k, "games": v} for k, v in fams.most_common()
                                 if k != "Unknown"],
                    "time_classes": [k for k, _ in Counter(
                        r["game"]["time_class"] for r in store.rows).most_common()],
                    "platforms": sorted({r["game"]["platform"] for r in store.rows}),
                    "sync": syncer.status()})
            if url.path == "/api/summary":
                return self._send(_cached_summary(id(store), store.version, f))
            if url.path == "/api/games":
                rows = filter_rows(store.rows, dict(f))
                return self._json(game_list(rows, q.get("phase"), int(q.get("limit", 200))))
            if url.path == "/api/sync":
                return self._json(syncer.status())
            if url.path == "/api/claude/status":
                return self._json(_claude_status(store))
            if url.path.startswith("/api/chat/"):
                job = chat.job(url.path.rsplit("/", 1)[-1])
                return self._json(job) if job else self._json({"error": "onbekend"}, 404)
            self._json({"error": "not found"}, 404)

        def _same_origin(self) -> bool:
            """Block cross-site requests: another web page must not be able to
            start syncs or spend Claude credits through this local server."""
            if self.headers.get("X-Schaaktool") != "1":
                return False
            origin = self.headers.get("Origin")
            if not origin:
                return True
            host = urlparse(origin).hostname
            return host in ("localhost", "127.0.0.1") and \
                urlparse(origin).port == self.server.server_address[1]

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 100_000:
                raise ValueError("te groot")
            data = json.loads(self.rfile.read(n) or b"{}") if n else {}
            if not isinstance(data, dict):
                raise ValueError("verwacht een JSON-object")
            return data

        def do_POST(self):  # noqa: N802
            from . import assistant
            if not self._same_origin():
                return self._json({"error": "forbidden"}, 403)
            path = urlparse(self.path).path
            try:
                body = self._body()
            except (ValueError, json.JSONDecodeError) as exc:
                return self._json({"error": str(exc)}, 400)
            if path == "/api/sync":
                started = syncer.start_now()
                return self._json({"started": started, **syncer.status()})
            if path == "/api/claude/key":
                key = str(body.get("key") or "").strip()
                if key and not key.startswith("sk-ant-"):
                    return self._json({"error": "Dit lijkt geen Anthropic API-key (sk-ant-...)."}, 400)
                assistant.save_key(store.data, key or None)
                return self._json(_claude_status(store))
            if path == "/api/chat":
                store.reload()
                try:
                    job = chat.ask(body.get("conversation_id"), str(body.get("question") or ""),
                                   body.get("filters") if isinstance(body.get("filters"), dict) else None)
                except (ValueError, RuntimeError) as exc:
                    return self._json({"error": str(exc)}, 409)
                return self._json(job)
            self._json({"error": "not found"}, 404)

    return Handler


def _port_in_use(host: str, port: int) -> bool:
    # Explicit check: on Windows SO_REUSEADDR would let a second server bind silently.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1" if host == "0.0.0.0" else host, port)) == 0


def serve(user: str, data: Path, host: str = "127.0.0.1", port: int = 8765,
          every_h: float = 6.0, open_browser: bool = True, **sync_kwargs) -> None:
    url = f"http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}/"
    store = Store(data)
    try:
        if _port_in_use(host, port):
            raise OSError("port in use")
        httpd = ThreadingHTTPServer((host, port), None)  # type: ignore[arg-type]
        httpd.daemon_threads = True
    except OSError:
        # Port in use: most likely the app is already running, so just open it.
        print(f"Poort {port} is al in gebruik; de app draait waarschijnlijk al: {url}")
        if open_browser:
            webbrowser.open(url)
        return
    print("Partijen laden...")
    store.reload()
    syncer = Syncer(store, user, every_h, **sync_kwargs)
    httpd.RequestHandlerClass = make_handler(store, syncer, user)
    syncer.schedule()
    sched = f"elke {every_h:g} uur" if every_h > 0 else "uit"
    print(f"\n  Schaaktool draait op {url}  ({len(store.rows)} partijen, auto-sync: {sched})"
          f"\n  Stoppen: Ctrl+C\n")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nGestopt.")
    finally:
        httpd.server_close()
