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


def client(description: str, event: str = "collision") -> AppTest:
    at = page("pages/1_Client.py")
    at.selectbox[1].set_value(event)
    at.text_area[0].input(description).run()
    assert not at.exception
    return at


def test_client_asks_for_zone():
    at = client("Un choc sur la voiture en me garant, je ne sais pas trop ou.")
    assert "Precisez la zone" in html(at)


def test_client_flags_type_contradiction():
    at = client("Sur l'autoroute le moteur a fait un bruit metallique puis la voiture a perdu toute "
                "puissance. Le garagiste dit que la boite de vitesses est cassee.")
    assert "Votre recit evoque plutot" in html(at)


def test_client_clean_description_understood():
    at = client("En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture.")
    text = html(at)
    assert "Compris : collision, zone cote gauche" in text
    assert "Ajoutez le devis du garagiste" in text


def test_client_incomplete_submission_goes_to_human_review():
    at = client("En me garant sur le parking, j'ai heurte un poteau avec le cote gauche de la voiture.")
    at.button[0].click().run()
    assert not at.exception
    assert "Revue humaine" in html(at)
