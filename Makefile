# Shortcuts. `make run` does the same as ./start.sh
.PHONY: run sync schedule unschedule test lint

run:
	./start.sh

sync:
	.venv/bin/chess-insights sync

schedule:          # sync every 6 hours via cron (Linux) or launchd (macOS)
	.venv/bin/chess-insights schedule install --every 6

unschedule:
	.venv/bin/chess-insights schedule remove

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests
