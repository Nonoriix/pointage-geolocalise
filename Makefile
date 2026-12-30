.PHONY: install demo dev test lint verifier docker logs sauvegarde

install:            ## Environnement de développement
	python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt

demo:               ## Données fictives dans data/ (n'écrase rien)
	mkdir -p data && cp -n data.example/*.json data/ || true

dev: demo           ## Serveur local avec rechargement
	.venv/bin/uvicorn app.main:app --reload

test:               ## Tests automatisés
	.venv/bin/pytest -q

lint:               ## Analyse statique
	.venv/bin/ruff check .

verifier:           ## Contrôle anti-fuite de données personnelles
	./scripts/verifier-donnees.sh

docker:             ## Pile complète (appli + Caddy)
	docker compose up -d --build && docker compose ps

logs:
	docker compose logs -f --tail 50

sauvegarde:
	docker compose exec pointage python -m app.cli sauvegarde
