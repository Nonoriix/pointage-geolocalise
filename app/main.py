"""API FastAPI : authentification, pointage, administration, export."""

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, config, services
from .db import init_db, referentiel
from .services import ErreurMetier


@asynccontextmanager
async def cycle_de_vie(_app):
    init_db()  # crée ou migre la base au démarrage
    yield


app = FastAPI(
    title="Pointage géolocalisé",
    version=__version__,
    lifespan=cycle_de_vie,
    docs_url=None if config.SANS_DOCS else "/docs",
    redoc_url=None if config.SANS_DOCS else "/redoc",
    openapi_url=None if config.SANS_DOCS else "/openapi.json",
)
schema = HTTPBearer()
limiteur = services.Limiteur()


@app.exception_handler(ErreurMetier)
def erreur_metier(_request: Request, exc: ErreurMetier):
    return JSONResponse(status_code=exc.code, content={"detail": exc.detail})


# --- Dépendances d'authentification -----------------------------------------

def utilisateur(identifiants: HTTPAuthorizationCredentials = Depends(schema)) -> dict:
    infos = services.utilisateur_du_jeton(identifiants.credentials)
    infos["token"] = identifiants.credentials
    return infos


def admin(u: dict = Depends(utilisateur)) -> dict:
    if u["role"] != "admin":
        raise HTTPException(status_code=403, detail="Accès réservé à l'administration")
    return u


def ip_client(request: Request) -> str:
    # Derrière Caddy, la vraie adresse est la dernière de X-Forwarded-For.
    entete = request.headers.get("x-forwarded-for")
    if entete:
        return entete.split(",")[-1].strip()
    return request.client.host if request.client else "inconnue"


# --- Modèles -----------------------------------------------------------------

class Connexion(BaseModel):
    nom: str = Field(max_length=80)
    mot_de_passe: str = Field(max_length=200)


class ChangementMotDePasse(BaseModel):
    ancien: str = Field(max_length=200)
    nouveau: str = Field(max_length=200)


class SaisieManuelle(BaseModel):
    employe: str
    site: str
    type: str = Field(pattern="^(arrivee|depart)$")
    heure_locale: str = Field(description="AAAA-MM-JJTHH:MM, heure locale")


# --- Routes publiques --------------------------------------------------------

@app.get("/", include_in_schema=False)
def accueil():
    return RedirectResponse("/app/")


@app.get("/sante")
def sante():
    """Sonde de supervision (healthcheck Docker, monitoring externe)."""
    with services.connexion() as conn:
        conn.execute("SELECT 1")
    return {"statut": "ok", "version": __version__}


@app.post("/connexion")
def connexion(donnees: Connexion, request: Request):
    cle_ip = "ip:" + ip_client(request)
    cle_nom = "nom:" + donnees.nom.strip().lower()
    if limiteur.bloque(cle_ip, config.MAX_ECHECS_IP) or limiteur.bloque(cle_nom, config.MAX_ECHECS_NOM):
        raise HTTPException(status_code=429, detail="Trop de tentatives, réessaie dans 15 minutes")
    try:
        session = services.ouvrir_session(donnees.nom, donnees.mot_de_passe)
    except ErreurMetier:
        limiteur.noter(cle_ip)
        limiteur.noter(cle_nom)
        raise
    limiteur.effacer(cle_ip)
    return session


# --- Routes employé ----------------------------------------------------------

@app.post("/deconnexion")
def deconnexion(u: dict = Depends(utilisateur)):
    services.fermer_session(u["token"])  # le jeton est révoqué côté serveur
    return {"message": "Déconnecté"}


@app.get("/moi")
def moi(u: dict = Depends(utilisateur)):
    return {"nom": u["nom"], "role": u["role"], "sites": referentiel.sites_de(u["nom"])}


@app.get("/moi/sites")
def mes_sites(u: dict = Depends(utilisateur)):
    return referentiel.sites_de(u["nom"])


@app.post("/moi/mot-de-passe")
def changer_mot_de_passe(donnees: ChangementMotDePasse, u: dict = Depends(utilisateur)):
    services.changer_mot_de_passe(u["nom"], donnees.ancien, donnees.nouveau, u["token"])
    return {"message": "Mot de passe modifié"}


def _pointer(type_pointage, site, lat, lon, precision, u):
    return services.enregistrer(u["nom"], site, type_pointage, lat, lon, precision)


@app.post("/pointages/arrivee")
def arrivee(site: str, lat: Optional[float] = None, lon: Optional[float] = None,
            precision: Optional[float] = None, u: dict = Depends(utilisateur)):
    return _pointer("arrivee", site, lat, lon, precision, u)


@app.post("/pointages/depart")
def depart(site: str, lat: Optional[float] = None, lon: Optional[float] = None,
           precision: Optional[float] = None, u: dict = Depends(utilisateur)):
    return _pointer("depart", site, lat, lon, precision, u)


# --- Routes administration ---------------------------------------------------

@app.get("/admin/pointages")
def admin_pointages(_: dict = Depends(admin)):
    return services.lire_pointages()


@app.get("/admin/durees")
def admin_durees(_: dict = Depends(admin)):
    return services.calculer_durees()[0]


@app.get("/admin/en-cours")
def admin_en_cours(_: dict = Depends(admin)):
    return services.calculer_durees()[1]


@app.get("/admin/referentiel")
def admin_referentiel(_: dict = Depends(admin)):
    return referentiel.employes


@app.post("/admin/pointages")
def admin_saisie(donnees: SaisieManuelle, a: dict = Depends(admin)):
    return services.ajouter_manuel(donnees.employe, donnees.site, donnees.type, donnees.heure_locale, a["nom"])


@app.get("/admin/export.csv")
def admin_export(mois: Optional[str] = None, _: dict = Depends(admin)):
    contenu = services.export_csv(mois)
    nom = "heures-" + (mois or "toutes") + ".csv"
    return Response(
        content=contenu,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{nom}"'},
    )


app.mount("/app", StaticFiles(directory="static", html=True), name="static")
