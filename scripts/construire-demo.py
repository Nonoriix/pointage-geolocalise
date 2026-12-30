#!/usr/bin/env python3
"""Construit la démo sans serveur (docs/demo/) à partir des vraies pages de static/.

    python scripts/construire-demo.py            régénère les fichiers
    python scripts/construire-demo.py --verifier échoue si la démo n'est plus à jour
"""

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
BALISE = '<link rel="stylesheet" href="style.css">'
PAGES = {"index.html": "employe.html", "admin.html": "admin.html"}


def fichiers() -> dict[Path, str]:
    demo = RACINE / "docs" / "demo"
    resultat = {demo / n: (RACINE / "static" / n).read_text(encoding="utf-8") for n in ("style.css", "logo.svg")}
    for source, cible in PAGES.items():
        page = (RACINE / "static" / source).read_text(encoding="utf-8")
        if BALISE not in page:
            sys.exit(f"Balise de style introuvable dans static/{source}")
        page = page.replace(BALISE, BALISE + '\n<script src="api-simulee.js"></script>')
        resultat[demo / cible] = page.replace('<link rel="manifest" href="manifest.webmanifest">\n', "")
    return resultat


def main() -> None:
    perimes = [c for c, texte in fichiers().items() if not c.exists() or c.read_text(encoding="utf-8") != texte]
    if "--verifier" in sys.argv:
        if perimes:
            sys.exit("Démo périmée : lancer python scripts/construire-demo.py")
        print("Démo à jour.")
        return
    for chemin, texte in fichiers().items():
        chemin.write_text(texte, encoding="utf-8", newline="\n")
    print(len(perimes), "fichier(s) mis à jour dans docs/demo/")


if __name__ == "__main__":
    main()
