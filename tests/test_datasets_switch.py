from .test_chat import chat


def test_switch_dataset(make_client):
    c = make_client("inmobiliaria")
    h = c.get("/health").json()
    assert h["business"] == "Inmobiliaria Costa Ejemplo" and h["dataset"] == "inmobiliaria"
    assert "Costa" in c.get("/").text
    assert "DEMO-101" in chat(c, "¿qué propiedades tienen disponibles?")["reply"]


def test_llm_fallback(client, monkeypatch):
    from app import rag
    monkeypatch.setenv("OPENAI_API_KEY", "sk-fake")
    monkeypatch.setattr(rag, "generate_with_llm", lambda *a, **k: None)
    assert "lunes a viernes" in chat(client, "horario")["reply"]
    monkeypatch.setattr(rag, "generate_with_llm", lambda *a, **k: "Respuesta redactada")
    assert chat(client, "horario")["reply"] == "Respuesta redactada"
