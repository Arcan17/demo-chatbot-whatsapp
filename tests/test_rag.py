import pytest

from app import config
from app.data_loader import load_business
from app.db import session_scope
from app.models import Appointment
from app.rag import TfidfRetriever


@pytest.mark.parametrize("fname", ["clinica_dental.md", "inmobiliaria.md"])
def test_horario_en_ambos(fname):
    b = load_business(config.data_dir() / fname)
    m = TfidfRetriever(b.faqs).best("¿Cuál es el horario de atención?")
    assert m and "horario" in m.faq.question.lower()


def test_clinica_preguntas():
    r = TfidfRetriever(load_business(config.data_dir() / "clinica_dental.md").faqs)
    assert "Fonasa" in r.best("¿Trabajan con Fonasa?").faq.question
    assert "limpieza" in r.best("cuanto sale una limpieza").faq.question.lower()
    assert "llevar" in r.best("que llevo a la primera visita").faq.question.lower()


def test_absurda_bajo_umbral():
    r = TfidfRetriever(load_business(config.data_dir() / "clinica_dental.md").faqs)
    assert r.best("¿venden tokens de Bitcoin?") is None


def test_db_roundtrip():
    with session_scope() as s:
        s.add(Appointment(source="web", session_key="k", customer_name="Ana", booking_type="Limpieza", preferred_slot="Tarde"))
    with session_scope() as s:
        a = s.query(Appointment).one()
        assert a.status == "solicitada" and a.customer_name == "Ana"
