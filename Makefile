.PHONY: help install dev test buckets smoke deploy logs down guides

help:
	@echo "Usage targets:"
	@echo "  make install   - install Python deps into the active venv"
	@echo "  make dev       - run the app locally in OFFLINE_MODE (no creds, port 8000)"
	@echo "  make test      - run the offline end-to-end test suite"
	@echo "  make buckets   - create the 4 private Supabase Storage buckets (needs .env)"
	@echo "  make deploy    - docker compose up -d --build (on the VPS)"
	@echo "  make guides    - rebuild the Word copies of the guides"
	@echo "  make smoke URL=https://usage.90ten.life - post-deploy health check"
	@echo "  make logs      - tail the container logs"
	@echo "  make down      - stop the stack"

install:
	pip install -r requirements.txt

dev:
	OFFLINE_MODE=true uvicorn app.main:app --reload --port 8000

test:
	OFFLINE_MODE=true python -m pytest tests/ -q

buckets:
	python scripts/bootstrap_supabase.py

deploy:
	docker compose up -d --build

logs:
	docker compose logs -f labels-api

down:
	docker compose down

# Rebuild the Word copies of the guides from their markdown sources. The .docx
# files are committed because people outside the repo need them, but markdown
# is the source — regenerate after editing a guide, or the two drift apart.
guides:
	python scripts/md_to_docx.py docs/CONTROLLER_TRIAGE.md \
	  "docs/Usage - Controller Triage Guide.docx" "First-line triage" \
	  "When somebody says \"the system is down\" — Usage ticket tool, usage.90ten.life"
	python scripts/md_to_docx.py docs/USER_GUIDE.md \
	  "docs/Usage - User Guide.docx" "Using the ticket tool" \
	  "Day-to-day guide — usage.90ten.life"

smoke:
	./scripts/smoke.sh $(URL)
