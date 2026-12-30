"""Hachage des mots de passe (bibliothèque standard uniquement).

PBKDF2-HMAC-SHA256, 600 000 itérations, sel aléatoire de 16 octets.
Format stocké : "sel_hex:empreinte_hex".
"""

import hashlib
import hmac
import os

ITERATIONS = 600_000
LONGUEUR_MIN = 8


def hacher(mot_de_passe: str) -> str:
    sel = os.urandom(16)
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, ITERATIONS)
    return sel.hex() + ":" + empreinte.hex()


def verifier(mot_de_passe: str, stocke: str) -> bool:
    try:
        sel_hex, empreinte_hex = stocke.split(":")
        sel = bytes.fromhex(sel_hex)
    except ValueError:
        return False
    empreinte = hashlib.pbkdf2_hmac("sha256", mot_de_passe.encode(), sel, ITERATIONS)
    # Comparaison à temps constant : ne révèle rien par la durée de réponse.
    return hmac.compare_digest(empreinte.hex(), empreinte_hex)
