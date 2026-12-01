import pytest

from app import config
from app.data_loader import load_business, parse_business


@pytest.mark.parametrize("fname,name", [
    ("clinica_dental.md", "Clínica Dental Sonrisa Ejemplo"),
    ("inmobiliaria.md", "Inmobiliaria Costa Ejemplo"),
])
def test_datasets_load(fname, name):
    b = load_business(config.data_dir() / fname)
    assert b.name == name
    assert len(b.faqs) >= 8
    assert b.booking.enabled
    assert len(b.booking.type_options) >= 3 and len(b.booking.slots) == 3
    assert "FICTICIOS" in b.notice
    assert b.short_notice and b.city == "Viña del Mar"


def test_labels_differ():
    c = load_business(config.data_dir() / "clinica_dental.md").booking
    i = load_business(config.data_dir() / "inmobiliaria.md").booking
    assert c.request_kind == "hora" and i.request_kind == "visita"
    assert i.type_label == "tipo de visita"


def test_minimal_markdown():
    b = parse_business("# Mi Negocio\n\n> aviso\n\nCiudad: X\n\n## Preguntas frecuentes\n\n### ¿Hola?\nChao.\n")
    assert b.name == "Mi Negocio" and b.city == "X"
    assert [f.question for f in b.faqs] == ["¿Hola?"] and not b.booking.enabled


def test_missing_title():
    with pytest.raises(ValueError):
        parse_business("sin titulo")


def test_dataset_aliases_and_db_url(monkeypatch):
    monkeypatch.setenv("DEMO_DATASET", "costa")
    assert config.dataset_name() == "inmobiliaria"
    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@h/db")
    assert config.database_url() == "postgresql+psycopg://u:p@h/db"
    monkeypatch.setenv("FAQ_PATH", "/tmp/x.md")
    assert str(config.faq_path()) == "/tmp/x.md"
