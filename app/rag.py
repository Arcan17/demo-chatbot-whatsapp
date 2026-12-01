"""Retriever TF-IDF sobre las FAQ + redaccion opcional con LLM."""
from __future__ import annotations

import logging
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from . import config
from .data_loader import Faq
from .textutil import stem_text

log = logging.getLogger(__name__)

STOPWORDS = [
    "de", "la", "el", "los", "las", "un", "una", "unos", "unas", "y", "o", "a", "en", "con",
    "por", "para", "que", "es", "son", "se", "su", "sus", "al", "del", "lo", "me", "mi", "tu",
    "te", "si", "no", "como", "cual", "cuales", "hay", "ustedes", "tienen", "tiene",
]


@dataclass
class Match:
    faq: Faq
    score: float


class TfidfRetriever:
    def __init__(self, faqs: list[Faq], threshold: float | None = None):
        self.faqs = faqs
        self.threshold = config.rag_threshold() if threshold is None else threshold
        qdocs = [stem_text(f.question) for f in faqs]
        docs = [stem_text(f"{f.question} {f.answer}") for f in faqs]
        self.vectorizer = TfidfVectorizer(
            preprocessor=lambda s: s,
            stop_words=STOPWORDS,
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self.matrix = self.vectorizer.fit_transform(docs) if docs else None
        # Las preguntas pesan mas que las respuestas (consultas de una palabra como "horario").
        self.qmatrix = self.vectorizer.transform(qdocs) if docs else None

    def search(self, query: str, k: int = 3) -> list[Match]:
        if self.matrix is None:
            return []
        qv = self.vectorizer.transform([stem_text(query)])
        if qv.nnz == 0:
            return []
        scores = 0.65 * cosine_similarity(qv, self.qmatrix)[0] + 0.35 * cosine_similarity(qv, self.matrix)[0]
        order = scores.argsort()[::-1][:k]
        return [Match(self.faqs[i], float(scores[i])) for i in order if scores[i] > 0]

    def best(self, query: str) -> Match | None:
        res = self.search(query, k=1)
        if res and res[0].score >= self.threshold:
            return res[0]
        return None


def format_faq_answer(match: Match) -> str:
    return f"{match.faq.answer}\n\n¿Te ayudo con algo más?"


def generate_with_llm(question: str, matches: list[Match], business_name: str) -> str | None:
    """Redacta con LangChain SOLO a partir de los fragmentos recuperados. None si falla."""
    key = config.openai_api_key()
    if not key or not matches:
        return None
    try:
        from langchain_core.output_parsers import StrOutputParser
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_openai import ChatOpenAI

        context = "\n\n".join(f"P: {m.faq.question}\nR: {m.faq.answer}" for m in matches)
        prompt = ChatPromptTemplate.from_messages([
            ("system",
             "Eres el asistente de {business}, un negocio FICTICIO de demostracion. Responde en "
             "espanol de Chile, breve y amable, usando SOLO los fragmentos entregados. Si no "
             "alcanzan, di que no tienes ese dato. No inventes precios, horarios ni indicaciones clinicas."),
            ("human", "Fragmentos:\n{context}\n\nPregunta: {question}"),
        ])
        chain = prompt | ChatOpenAI(model=config.openai_model(), api_key=key, temperature=0) | StrOutputParser()
        out = chain.invoke({"business": business_name, "context": context, "question": question})
        return out.strip() or None
    except Exception:  # noqa: BLE001
        log.warning("LLM fallo; se usa el texto de la FAQ", exc_info=True)
        return None
