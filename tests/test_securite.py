from app.securite import hacher, verifier


def test_mot_de_passe_correct_accepte():
    assert verifier("un-mot-de-passe", hacher("un-mot-de-passe"))


def test_mot_de_passe_faux_refuse():
    assert not verifier("autre", hacher("un-mot-de-passe"))


def test_sel_different_a_chaque_hachage():
    assert hacher("identique") != hacher("identique")


def test_empreinte_mal_formee_refusee():
    assert not verifier("x", "pas-une-empreinte")
