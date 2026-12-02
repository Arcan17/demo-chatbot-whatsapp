# Demo chatbot de WhatsApp para clínica dental o inmobiliaria

> **DATOS FICTICIOS.** "Clínica Dental Sonrisa Ejemplo" e "Inmobiliaria Costa Ejemplo" no existen. Direcciones, teléfonos, precios, comisiones y listados son inventados. Agendar es una *solicitud*, nunca una reserva confirmada.

## Qué demuestra

- Un solo motor de conversación para web y WhatsApp: saludo, FAQ con RAG (TF-IDF, sin API key), solicitud de hora/visita por pasos, cancelación y derivación a un humano.
- Simulador web con look de WhatsApp (`/`), para mostrar sin cuenta de Meta.
- Webhook `GET/POST /webhook/whatsapp` compatible con Cloud API. Sin credenciales responde 200 y deja la respuesta en el log.
- Bandeja `/inbox` (con contraseña) con solicitudes y derivaciones.
- Todo el conocimiento vive en un Markdown editable (`data/*.md`).

## Requisitos

Python 3.12+ (el Dockerfile usa 3.13-slim) o Docker.

## Arranque local

Primera vez:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Siguientes veces (un comando):

```bash
uvicorn app.main:app --reload --port 8000
```

Abre http://127.0.0.1:8000. La bandeja está en `/inbox`; **la contraseña por defecto `demo-inbox` es solo para demo local**: cámbiala con `INBOX_PASSWORD` (si la dejas vacía, la bandeja queda bloqueada).

## Docker Compose (app + Postgres 16)

```bash
docker compose up --build
DEMO_DATASET=inmobiliaria docker compose up --build
```

## Cambiar de clínica a inmobiliaria

`DEMO_DATASET=inmobiliaria uvicorn app.main:app --port 8000`. Cambian nombre, FAQ y etiquetas del agendamiento («visita» en vez de «hora»). Alias: `costa`, `realestate`; para la clínica `dental`, `clinica_dental`, `sonrisa`.

## Usar las FAQ de un cliente

Copia `data/clinica_dental.md`, edítalo (título `# Negocio`, aviso `>`, sección `## Agendamiento`, y cada pregunta como `### pregunta` + párrafo) y apunta `FAQ_PATH=/ruta/mi_cliente.md`. No inventes precios: usa solo los que el cliente entregue.

## Endpoints

| Método | Ruta | Uso |
| --- | --- | --- |
| GET | `/` | Simulador de chat |
| GET | `/health` | Estado (`ok, business, dataset, faq_count, llm_enabled`) |
| GET | `/api/info` | Datos del negocio y opciones de agenda |
| POST | `/chat` | `{message, session_id?}` |
| GET/POST | `/webhook/whatsapp` | Verificación y mensajes entrantes (Cloud API) |
| GET | `/inbox` | Bandeja (contraseña) |
| POST | `/inbox/handoffs/{id}/status` | `taken` / `closed` |
| GET | `/api/appointments` | Solicitudes (header `X-Inbox-Password`) |

## WhatsApp Cloud API (opcional)

Define `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` y `WHATSAPP_VERIFY_TOKEN`, y configura en Meta el webhook `https://tu-host/webhook/whatsapp`. Las conversaciones las cobra Meta a la cuenta Business **del cliente**; la verificación de Meta puede tardar días o semanas y no es parte de esta demo.

## LLM opcional

Con `OPENAI_API_KEY` (modelo `OPENAI_MODEL`), LangChain redacta la respuesta usando **solo** los fragmentos recuperados; si falla, se usa el texto de la FAQ. Sin clave, todo funciona igual.

## Base de datos

SQLite en `data/app.db` por defecto; `DATABASE_URL=postgresql://...` para Postgres (se normaliza a `postgresql+psycopg://`). Tablas: `appointments`, `conversation_states`, `handoffs`, `messages`.

## Tests

```bash
pytest -q
```

No requieren red, API keys ni Docker (SQLite). Para correrlos contra Postgres, exporta `DATABASE_URL` antes (el fixture de tests lo sobrescribe con SQLite; ajústalo si quieres esa variante).

## Despliegue

Railway, Render o Fly.io (plan gratuito): crea un proyecto desde este repo de GitHub, el Dockerfile se detecta solo, fija las variables de `.env.example` (no hace falta OpenAI ni WhatsApp para la demo pública) y despliega. Con SQLite el disco puede ser efímero (Render): las solicitudes de la demo pública pueden no persistir; con Postgres administrado sí. Costo de mostrarla: USD 0–5/mes.

## Limitaciones

- El agendamiento es una solicitud; no hay calendario, pagos ni integración con fichas.
- Sin deduplicación de reintentos de Meta. La firma del webhook (`X-Hub-Signature-256`) se valida si defines `WHATSAPP_APP_SECRET`: **defínelo antes de conectar un número real**.
- Límites en memoria (por proceso): `/chat` 60 req/min por IP; la bandeja bloquea la IP 5 min tras 5 intentos fallidos; la sesión de la bandeja es un token aleatorio de 8 h (cookie `Secure` bajo HTTPS). Para varias instancias usa un almacén compartido.
- Bandeja con contraseña única, sin usuarios.
- No es un asistente sobre documentos largos (eso lo cubre DocuSeguro).

## Estructura

`app/` (main, engine, rag, whatsapp, db, models, data_loader) · `data/` (Markdown) · `templates/` · `static/` · `tests/`.

## Guion de demo de 2 minutos

1. **0:00–0:15** Abre `/`. Señala el aviso de datos ficticios y el nombre *Clínica Dental Sonrisa Ejemplo*. «Esto es lo que vería un paciente en WhatsApp; hoy lo mostramos en el computador para no depender de Meta.»
2. **0:15–0:45** Escribe «Hola», «¿Cuál es el horario?» y «¿Trabajan con Fonasa?». Las respuestas salen del archivo de FAQ, no de un modelo que inventa.
3. **0:45–1:20** «quiero una hora» → nombre, «limpieza», «tarde». Es una *solicitud* que la recepción confirmaría.
4. **1:20–1:40** «quiero hablar con una persona». Abre `/inbox` y muestra la solicitud y la derivación.
5. **1:40–2:00** «Si fueras inmobiliaria, se cambia el archivo de textos y el mismo bot agenda visitas» (`DEMO_DATASET=inmobiliaria`). Cierra con el precio de un proyecto real (USD 500–1.200) y que WhatsApp Business y el modelo los paga el cliente.

## Precio de referencia

USD 500–1.200 según alcance (CLP 950 = USD 1, referencial); mantención opcional USD 80–200/mes. API de Meta, LLM y hosting van por cuenta del cliente.

## Cliente nuevo (solo cambia el contenido)

El motor no se toca. Para un negocio nuevo:

1. Copia `data/_template_client.md` a `data/minegocio.md` y reemplaza nombre, horarios, FAQ, tipos de servicio y franjas.
2. Arranca con `DEMO_DATASET=minegocio` (o `FAQ_PATH=/ruta/al/archivo.md`).
3. Prueba en el simulador web y revisa `/inbox`.

`tests/test_new_client.py` comprueba que un `.md` nuevo funciona sin editar `app/`.
