from chess_insights import report, stats
from chess_insights.fetch import archive_months
from chess_insights.plan import build_plan


def test_archive_months():
    from datetime import datetime
    assert archive_months(datetime(2024, 11, 5), datetime(2025, 2, 1)) == [
        (2024, 11), (2024, 12), (2025, 1), (2025, 2)]


def test_expected_score():
    assert stats.expected_score(2000, 2000) == 0.5
    assert stats.expected_score(None, 2000) is None
    assert stats.expected_score(2400, 2000) > 0.9


def test_build_and_render(scholar_game):
    game, analysis = scholar_game
    s = stats.build([game], {game["id"]: analysis})
    assert s["n_games"] == 1
    assert s["overview"]["loss"] == 1
    assert s["losses"]["how"] == {"mat": 1}
    assert s["motifs"]["total"][0][0] == "mat toegestaan"
    plan = build_plan(s)
    assert plan["focus"] and plan["week"]
    html = report.render_html("testuser", s, {"engine": "16", "nodes": 1000})
    assert html.startswith("<!DOCTYPE html>") and "Persoonlijk trainingsplan" in html
    md = report.render_markdown("testuser", s, {"engine": "16", "nodes": 1000})
    assert "# Schaakanalyse: testuser" in md
    assert '"_rows"' not in report.summary_json(s)
