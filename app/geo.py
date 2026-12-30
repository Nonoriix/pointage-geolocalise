"""Calculs de position : distance au site et statut du pointage."""

import math

RAYON_TERRE_M = 6_371_000

DANS_ZONE = "dans_zone"
HORS_ZONE = "hors_zone"
ABSENTE = "absente"
SITE_SANS_COORDONNEES = "site_sans_coordonnees"


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance en mètres entre deux points GPS (formule de Haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAYON_TERRE_M * math.asin(math.sqrt(a))


def coordonnees_valides(lat: float, lon: float) -> bool:
    return -90 <= lat <= 90 and -180 <= lon <= 180


def statut_position(site: dict | None, lat: float | None, lon: float | None):
    """Renvoie (statut, distance arrondie ou None).

    La position ne bloque jamais le pointage : elle produit un statut que
    l'administration examine. Le GPS est imprécis en intérieur.
    """
    if site is None:
        return SITE_SANS_COORDONNEES, None
    if lat is None or lon is None:
        return ABSENTE, None
    distance = round(distance_m(lat, lon, site["lat"], site["lon"]))
    return (DANS_ZONE if distance <= site["rayon_m"] else HORS_ZONE), distance
