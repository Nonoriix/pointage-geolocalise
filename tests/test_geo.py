import pytest

from app import geo

SITE = {"lat": 48.856614, "lon": 2.352222, "rayon_m": 100}


def test_distance_nulle():
    assert geo.distance_m(48.0, 2.0, 48.0, 2.0) == 0


def test_distance_connue():
    # Hôtel de Ville -> place de la Concorde : environ 2,5 km
    assert geo.distance_m(48.856614, 2.352222, 48.865633, 2.321236) == pytest.approx(2470, rel=0.03)


@pytest.mark.parametrize(
    ("lat", "lon", "attendu"),
    [
        (48.856614, 2.352222, geo.DANS_ZONE),
        (48.8572, 2.3530, geo.DANS_ZONE),   # ~85 m
        (48.8600, 2.3600, geo.HORS_ZONE),   # ~690 m
        (None, None, geo.ABSENTE),
    ],
)
def test_statut(lat, lon, attendu):
    assert geo.statut_position(SITE, lat, lon)[0] == attendu


def test_site_sans_coordonnees():
    assert geo.statut_position(None, 48.0, 2.0) == (geo.SITE_SANS_COORDONNEES, None)


def test_coordonnees_invalides():
    assert not geo.coordonnees_valides(91, 0)
    assert not geo.coordonnees_valides(0, 181)
