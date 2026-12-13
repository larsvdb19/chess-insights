import json
import threading
import urllib.request
from datetime import date, datetime, timezone
from http.server import ThreadingHTTPServer

import pytest

from chess_insights import app, schedule
from chess_insights import sync as sync_mod

NOW = datetime(2025, 3, 10, tzinfo=timezone.utc)


def _fetchers(pgn, calls):
    def chesscom(user, since, until):
        calls.append(("chesscom", since))
        return pgn

    def lichess(user, since, until):
        calls.append(("lichess", since))
        return ""
    return {"chesscom": chesscom, "lichess": lichess}


def test_sync_is_incremental_and_dedupes(tmp_path, sample_pgn):
    calls = []
    kw = {"fetchers": _fetchers(sample_pgn, calls), "analyse": False}
    st = sync_mod.sync("testuser", tmp_path, **kw)
    assert st["new_games"] == 2 and st["total_games"] == 2 and st["error"] is None
    # Second run: same games come back from the API, nothing is added twice.
    st = sync_mod.sync("testuser", tmp_path, **kw)
    assert st["new_games"] == 0 and st["total_games"] == 2
    assert len(sync_mod.load_games(tmp_path)) == 2
    # ...and the fetch window now starts just before the newest known game.
    since = dict(calls[-2:])["chesscom"]
    assert since.date().isoformat() == "2025-03-01"
    assert (tmp_path / "sync.log").read_text().count("\n") == 2
    assert not (tmp_path / ".sync.lock").exists()


def test_since_window_defaults_to_years():
    since = sync_mod._since_per_platform([], NOW, years=1)
    assert since["lichess"].year == 2024 and since["chesscom"].month == 3


def test_sync_lock(tmp_path):
    (tmp_path / ".sync.lock").write_text("1")
    with pytest.raises(sync_mod.SyncLocked):
        sync_mod.sync("testuser", tmp_path, fetchers={}, analyse=False)


def test_sync_records_errors(tmp_path):
    def boom(*a):
        raise RuntimeError("offline")
    st = sync_mod.sync("u", tmp_path, platforms=("chesscom",), fetchers={"chesscom": boom},
                       analyse=False)
    assert "offline" in st["error"] and st["running"] is False


@pytest.fixture
def store(tmp_path, scholar_game):
    game, analysis = scholar_game
    (tmp_path / "games.jsonl").write_text(json.dumps(game) + "\n")
    (tmp_path / "analysis.jsonl").write_text(json.dumps(analysis) + "\n")
    s = app.Store(tmp_path)
    assert s.reload()
    return s


def test_store_filters_and_summary(store):
    assert len(store.rows) == 1
    assert (store.data / ".rows-cache.pkl").exists()
    assert not store.reload()  # unchanged files: no work
    f = {"tc": "blitz", "color": "black"}
    rows = app.filter_rows(store.rows, f, today=date(2025, 3, 5))
    assert len(rows) == 1
    assert app.filter_rows(store.rows, {"color": "white"}) == []
    assert app.filter_rows(store.rows, {"period": "30d"}, today=date(2026, 1, 1)) == []
    s = app.summary(rows, {"phase": "opening"})
    assert s["n_games"] == 1 and s["plan"]["focus"]
    assert s["progress"]["points"][0]["games"] == 1
    assert s["selected"]["moves"] > 0
    json.dumps(s, default=str)
    games = app.game_list(rows, None)
    assert games[0]["result"] == "loss" and games[0]["worst"]["san"] == "Nf6"


def test_http_api(store):
    syncer = app.Syncer(store, "testuser", every_h=0, fetchers={}, analyse=False,
                        platforms=())
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(store, syncer, "testuser"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        get = lambda p: json.loads(urllib.request.urlopen(base + p).read())  # noqa: E731
        assert "<html" in urllib.request.urlopen(base + "/").read().decode()
        meta = get("/api/meta")
        assert meta["user"] == "testuser" and meta["n_games"] == 1
        assert get("/api/summary?tc=blitz")["n_games"] == 1
        assert get("/api/summary?tc=rapid")["n_games"] == 0
        assert len(get("/api/games")) == 1
        req = urllib.request.Request(base + "/api/sync", method="POST")
        assert json.loads(urllib.request.urlopen(req).read())["started"] is True
        syncer.thread.join(5)
        assert get("/api/sync")["running"] is False
    finally:
        httpd.shutdown()


def test_schedule_entries(tmp_path):
    line = schedule.cron_line("larsvdb16", tmp_path, 6)
    assert line.startswith("17 */6 * * * ") and "sync larsvdb16" in line
    assert line.endswith(schedule.TAG)
    plist = schedule.launchd_plist("larsvdb16", tmp_path, 4)
    assert b"<integer>14400</integer>" in plist
    args = schedule.schtasks_args("larsvdb16", tmp_path, 3)
    assert args[:2] == ["schtasks", "/Create"] and "/MO" in args and "3" in args
    with pytest.raises(ValueError):
        schedule.install("x", tmp_path, 0)


def test_cli_remembers_user(tmp_path):
    from chess_insights.cli import _user, build_parser
    args = build_parser().parse_args(["sync", "larsvdb16", "--data", str(tmp_path)])
    assert _user(args) == "larsvdb16"
    args = build_parser().parse_args(["sync", "--data", str(tmp_path)])
    assert _user(args) == "larsvdb16"


def test_shortcut_desktop_entry(tmp_path):
    from chess_insights import shortcut
    entry = shortcut.desktop_entry(tmp_path)
    assert f"Exec={tmp_path / 'start.sh'}" in entry and "icon.png" in entry
    assert shortcut.repo_root().joinpath("assets", "icon.ico").exists()
