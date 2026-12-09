"""Headless tests of the Streamlit app (streamlit.testing AppTest).
File uploads cannot be simulated by AppTest: those paths are covered by
tests/test_demo_scenarios.py and the manual guide demo/SCENARIOS.md."""
import shutil
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from vericlaim import config

APP = Path(__file__).resolve().parents[1] / "app"
TIMEOUT = 120


@pytest.fixture(autouse=True)
def clean_portal():
    """Remove what the client page writes (portal uploads, CLM-PORTAL-* results)."""
    before = set(config.PORTAL_DIR.glob("CLM-PORTAL-*")) | set(config.RESULTS_DIR.glob("CLM-PORTAL-*"))
    yield
    after = set(config.PORTAL_DIR.glob("CLM-PORTAL-*")) | set(config.RESULTS_DIR.glob("CLM-PORTAL-*"))
    for path in after - before:
        shutil.rmtree(path, ignore_errors=True)


def page(name: str) -> AppTest:
    at = AppTest.from_file(str(APP / name), default_timeout=TIMEOUT)
    at.run()
    assert not at.exception, at.exception
    return at


def html(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


@pytest.mark.parametrize("name", ["Accueil.py", "pages/1_Client.py", "pages/2_Gestionnaire.py",
                                  "pages/3_Evaluation.py"])
def test_page_loads(name):
    page(name)


def test_home_processes_reference_claims():
    at = page("Accueil.py")
    at.button[0].click().run()
    assert not at.exception
    assert "CLM-SYN-001" in html(at)


def button(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def client(description: str, event: str = "collision") -> AppTest:
    at = page("pages/1_Client.py")
    at.selectbox(key="event").set_value(event)
    at.text_area(key="description").input(description).run()
    assert not at.exception
    return at


def test_client_asks_for_zone():
    at = client("Un choc sur la voiture en me garant, je ne sais pas trop ou.")
    assert "Précisez la zone" in html(at)


def test_client_flags_type_contradiction():
    at = client("Sur l'autoroute le moteur a fait un bruit metallique puis la voiture a perdu toute "
                "puissance. Le garagiste dit que la boite de vitesses est cassee.")
    assert "évoque plutôt : panne mécanique" in html(at)


def test_client_clean_description_understood():
    at = client("En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture.")
    text = html(at)
    assert "Compris : collision, zone côté gauche" in text
    assert "Ajoutez le devis du garagiste" in text


def test_client_incomplete_submission_goes_to_a_handler():
    at = client("En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture.")
    button(at, "Envoyer ma déclaration").click().run()
    assert not at.exception
    text = html(at)
    assert "transmis à un gestionnaire" in text
    assert "Risque" not in text  # the customer never sees fraud scores


def test_client_demo_scenario_end_to_end():
    """Sidebar demo mode: load S01 (files attached from demo/files), send, get the payout."""
    at = page("pages/1_Client.py")
    at.selectbox(key="demo_choice").set_value("S01")
    button(at, "Charger le scénario").click().run()
    assert "Fichiers de démonstration joints" in at.info[0].value
    assert "Devis lu : 1850 €" in html(at)
    button(at, "Envoyer ma déclaration").click().run()
    assert not at.exception
    text = html(at)
    assert "Votre sinistre est pris en charge" in text
    assert "1 550 €" in text
    button(at, "Nouvelle déclaration").click().run()
    assert "Déclarer un sinistre" in html(at)


def test_client_fraud_review_is_worded_neutrally():
    at = page("pages/1_Client.py")
    at.selectbox(key="demo_choice").set_value("S02")
    button(at, "Charger le scénario").click().run()
    button(at, "Envoyer ma déclaration").click().run()
    text = html(at)
    assert "examen complémentaire" in text
    assert "fraude" not in text.lower()
