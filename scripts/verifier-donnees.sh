#!/usr/bin/env bash
# Contrôle anti-fuite avant chaque commit et en CI :
# aucune donnée personnelle, adresse IP, e-mail, clé ou fichier de données dans le dépôt.
#
# Une liste noire locale (noms réels, adresses...) peut être ajoutée hors du dépôt :
#   LISTE_NOIRE=~/liste-noire.txt ./scripts/verifier-donnees.sh
set -uo pipefail
cd "$(dirname "$0")/.."

FICHIERS=$(git ls-files 2>/dev/null || find . -type f -not -path './.git/*')
FICHIERS=$(echo "$FICHIERS" | grep -v -E '^(\./)?scripts/verifier-donnees\.sh$')
ECHEC=0

signaler() { echo "✗ $1"; ECHEC=1; }

echo "1/4 Fichiers de données interdits"
echo "$FICHIERS" | grep -E '(^|/)(data|backups)/|\.db$|(^|/)\.env$' && signaler "fichier privé versionné"

echo "2/4 Adresses IP publiques"
echo "$FICHIERS" | xargs -r grep -nE '\b([0-9]{1,3}\.){3}[0-9]{1,3}\b' 2>/dev/null \
  | grep -vE '127\.0\.0\.1|0\.0\.0\.0|203\.0\.113\.[0-9]+|192\.0\.2\.|198\.51\.100\.|172\.18\.0\.' \
  && signaler "adresse IP"

echo "3/4 E-mails, clés et secrets"
echo "$FICHIERS" | xargs -r grep -nEi '[a-z0-9._%+-]+@[a-z0-9-]+\.[a-z]{2,}|ssh-(ed25519|rsa) AAAA|BEGIN [A-Z ]*PRIVATE KEY|[0-9]+-[0-9]+-[0-9]+-[0-9]+\.sslip\.io' 2>/dev/null \
  | grep -vE 'exemple\.(org|fr)|example\.(org|com)|noreply\.github' \
  && signaler "e-mail, clé ou secret"

echo "4/4 Liste noire locale"
if [ -n "${LISTE_NOIRE:-}" ] && [ -f "$LISTE_NOIRE" ]; then
  MOTIFS=$(mktemp)
  grep -v '^[[:space:]]*$' "$LISTE_NOIRE" > "$MOTIFS"
  echo "$FICHIERS" | xargs -r grep -nEi -f "$MOTIFS" 2>/dev/null && signaler "nom de la liste noire"
  rm -f "$MOTIFS"
else
  echo "  (aucune liste noire fournie, contrôle ignoré)"
fi

if [ "$ECHEC" -ne 0 ]; then
  echo "ÉCHEC : retire les éléments ci-dessus avant de publier."
  exit 1
fi
echo "✓ Aucune donnée personnelle détectée."
