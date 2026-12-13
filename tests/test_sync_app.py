import json
import threading
import urllib.error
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
        req = urllib.request.Request(base + "/api/sync", method="POST", headers={"X-Schaaktool": "1"})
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


# ----------------------------------------------------------------- Claude chat

class _Block:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _FakeClient:
    """Stands in for anthropic.Anthropic: first asks for a tool, then answers."""

    def __init__(self, calls):
        self.calls = calls
        self.beta = self
        self.messages = self

    def create(self, **kw):
        self.calls.append(dict(kw, messages=list(kw["messages"])))
        if len(self.calls) == 1:
            return _Block(stop_reason="tool_use", content=[
                _Block(type="tool_use", id="tu1", name="list_games",
                       input={"filters": {"tc": "blitz"}, "result": "loss"})])
        return _Block(stop_reason="end_turn", content=[_Block(type="text", text="Je verloor op zet 4.")])


def test_assistant_tools(store):
    from chess_insights.assistant import Tools
    t = Tools(store)
    games = json.loads(t.run("list_games", {"filters": {"tc": "blitz"}, "result": "loss"}))
    assert games["total"] == 1
    gid = games["games"][0]["id"]
    game = json.loads(t.run("get_game", {"game_id": gid}))
    assert [m["san"] for m in game["moves"]][:2] == ["e4", "e5"]
    assert any(m.get("cls") == "blunder" and m["san"] == "Nf6" for m in game["moves"])
    assert json.loads(t.run("get_overview", {}))["n_games"] == 1
    assert json.loads(t.run("get_training_plan", {"filters": {"color": "black"}}))["focus"]
    json.loads(t.run("get_instructive_games", {"limit": 3}))
    json.loads(t.run("get_openings", {}))
    with pytest.raises(ValueError):
        t.run("get_game", {"game_id": "nope"})
    with pytest.raises(ValueError):
        t.run("delete_everything", {})


def test_chat_tool_loop(store, monkeypatch):
    from chess_insights.assistant import Chat
    calls = []
    chat = Chat(store, "testuser")
    monkeypatch.setattr(chat, "_client", lambda: _FakeClient(calls))
    job = chat.ask(None, "Waarom verlies ik in blitz?", {"tc": "blitz"})
    for _ in range(50):
        if chat.job(job["id"])["status"] != "running":
            break
        import time
        time.sleep(0.05)
    job = chat.job(job["id"])
    assert job["status"] == "done" and job["reply"] == "Je verloor op zet 4."
    assert job["steps"][0]["tool"] == "list_games"
    second = calls[1]
    assert second["model"] == "claude-opus-5-5" and "fallbacks" in second
    result = second["messages"][-1]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "tu1" and not result["is_error"]
    assert "blitz" in second["messages"][0]["content"]  # dashboard filters passed along
    conv = chat.conversations[job["conversation_id"]]
    assert [m["role"] for m in conv["messages"]] == ["user", "assistant", "user", "assistant"]


def test_chat_key_and_origin(store):
    from chess_insights import assistant
    syncer = app.Syncer(store, "testuser", every_h=0, fetchers={}, analyse=False, platforms=())
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), app.make_handler(store, syncer, "testuser"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"

    def post(path, body, headers):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **headers})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        ok = {"X-Schaaktool": "1"}
        assert post("/api/claude/key", {"key": "x"}, {}) == 403  # no custom header
        assert post("/api/claude/key", {"key": "sk-ant-x"},
                    {**ok, "Origin": "https://evil.example"}) == 403
        assert post("/api/claude/key", {"key": "not-a-key"}, ok) == 400
        assert post("/api/claude/key", {"key": "sk-ant-test"},
                    {**ok, "Origin": f"http://localhost:{port}"}) == 200
        assert assistant.saved_key(store.data) == "sk-ant-test"
        status = json.loads(urllib.request.urlopen(base + "/api/claude/status").read())
        assert status["source"] == "key" and "sk-ant" not in json.dumps(status)
        assert post("/api/claude/key", {"key": ""}, ok) == 200
        assert assistant.saved_key(store.data) is None
        assert post("/api/chat", {"question": ""}, ok) == 409
    finally:
        httpd.shutdown()


def test_mcp_install_merges_config(tmp_path):
    from chess_insights import mcp_server
    cfg = tmp_path / "Claude" / "claude_desktop_config.json"
    cfg.parent.mkdir()
    cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}))
    msg = mcp_server.install(tmp_path / "data", paths=[cfg])
    data = json.loads(cfg.read_text())
    assert data["theme"] == "dark" and "other" in data["mcpServers"]
    entry = data["mcpServers"]["schaaktool"]
    assert entry["args"][:3] == ["-m", "chess_insights", "mcp"] and entry["args"][-1].endswith("data")
    assert cfg.with_suffix(".json.bak").exists() and "claude mcp add schaaktool" in msg


def test_mcp_server_tools(store):
    import asyncio

    from chess_insights import mcp_server
    server = mcp_server.build_server(store.data)
    tools = asyncio.run(server.list_tools())
    assert {t.name for t in tools} == {"get_overview", "list_games", "get_game", "get_openings",
                                       "get_instructive_games", "get_training_plan"}


def test_mcp_install_writes_primary_and_store_paths(tmp_path):
    from chess_insights import mcp_server
    primary = tmp_path / "Roaming" / "Claude" / "claude_desktop_config.json"  # dir missing
    store = (tmp_path / "Packages" / "Claude_x" / "LocalCache" / "Roaming" / "Claude"
             / "claude_desktop_config.json")
    store.parent.mkdir(parents=True)
    absent = tmp_path / "Packages" / "Claude_y" / "Claude" / "claude_desktop_config.json"
    mcp_server.install(tmp_path / "data", paths=[primary, store, absent])
    for p in (primary, store):
        assert "schaaktool" in json.loads(p.read_text())["mcpServers"]
    assert not absent.exists()
