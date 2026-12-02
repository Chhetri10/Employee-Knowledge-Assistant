import hashlib
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

# Set these before importing the model library.
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import LargeBinary, String, create_engine, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .download_model import MODEL_DIR, MODEL_REVISION

ROOT = Path(__file__).resolve().parents[1]
POLICY_FILE = Path(__file__).with_name("policies.json")
RETRIEVAL_MIN = 0.45
RETRIEVAL_MARGIN = 0.05
CACHE_MIN = 0.88
CACHE_LIMIT = 500
logger = logging.getLogger("uvicorn.error")


class Base(DeclarativeBase):
    pass


class CacheEntry(Base):
    __tablename__ = "cache_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[str] = mapped_column(String, index=True)
    policy_id: Mapped[str]
    answer: Mapped[str]
    vector: Mapped[bytes] = mapped_column(LargeBinary)


class QueryEvent(Base):
    __tablename__ = "query_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    outcome: Mapped[str]


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=400)


def load_model():
    if not (MODEL_DIR / "model.safetensors").is_file():
        raise RuntimeError("Download the model first with python -m app.download_model.")
    if os.environ.get("ASSISTANT_EMBEDDINGS") != "numpy":
        try:
            from sentence_transformers import SentenceTransformer

            return SentenceTransformer(str(MODEL_DIR), device="cpu", local_files_only=True)
        except OSError as error:
            if getattr(error, "winerror", None) != 4551:
                raise
            logger.warning("Windows blocked PyTorch.")

    from .numpy_minilm import NumpyMiniLM

    logger.info("Using NumPy for the local MiniLM model.")
    return NumpyMiniLM(MODEL_DIR)


def create_app(model_factory=load_model, database_url=None):
    @asynccontextmanager
    async def lifespan(application):
        data = POLICY_FILE.read_bytes()
        policies = json.loads(data)
        examples = [example for policy in policies for example in policy["examples"]]
        application.state.model = model_factory()
        application.state.index = application.state.model.encode(
            examples, normalize_embeddings=True
        )
        application.state.policies = policies
        application.state.boundaries = np.cumsum(
            [len(policy["examples"]) for policy in policies]
        )[:-1]
        # Keep existing Sentence Transformers cache entries valid.
        encoder_revision = getattr(application.state.model, "cache_revision", b"")
        application.state.version = hashlib.sha256(
            data + MODEL_REVISION.encode() + encoder_revision
        ).hexdigest()
        url = database_url
        if url is None:
            directory = ROOT / "var"
            directory.mkdir(exist_ok=True)
            url = f"sqlite:///{(directory / 'assistant.db').as_posix()}"
        engine = create_engine(url)
        try:
            Base.metadata.create_all(engine)
            application.state.engine = engine
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="Employee Knowledge Assistant", lifespan=lifespan,
        docs_url=None, redoc_url=None,
    )

    @application.post("/api/ask")
    def ask(payload: Question, request: Request):
        question = payload.question.strip()
        if not question:
            raise HTTPException(422, "Enter a question.")
        state = request.app.state
        vector = np.asarray(
            state.model.encode([question], normalize_embeddings=True)[0],
            dtype="<f4",
        )
        similarity = state.index @ vector
        policy_scores = [
            float(group.max()) for group in np.split(similarity, state.boundaries)
        ]
        best, *others = sorted(
            range(len(policy_scores)), key=policy_scores.__getitem__, reverse=True
        )[:2]
        score = policy_scores[best]
        runner_up_score = policy_scores[others[0]] if others else -1.0
        policy = None
        answer = (
            "I couldn't confidently match this question to a company policy. "
            "Try specifying the policy or ask HR for guidance."
        )
        cache_similarity = None
        outcome = "unanswered"
        with Session(state.engine) as session:
            if score >= RETRIEVAL_MIN and score - runner_up_score >= RETRIEVAL_MARGIN:
                policy = state.policies[best]
                answer = policy["answer"]
                entries = session.scalars(
                    select(CacheEntry)
                    .where(CacheEntry.version == state.version, CacheEntry.policy_id == policy["id"])
                    .order_by(CacheEntry.id.desc())
                    .limit(CACHE_LIMIT)
                ).all()
                outcome = "knowledge_base"
                if entries:
                    cached_vectors = np.stack(
                        [np.frombuffer(entry.vector, dtype="<f4") for entry in entries]
                    )
                    similarities = cached_vectors @ vector
                    nearest_index = int(similarities.argmax())
                    nearest = float(similarities[nearest_index])
                    if nearest >= CACHE_MIN:
                        answer = entries[nearest_index].answer
                        cache_similarity = min(1.0, nearest)
                        outcome = "semantic_cache"
                if outcome == "knowledge_base":
                    session.add(CacheEntry(
                        version=state.version, policy_id=policy["id"],
                        answer=answer, vector=vector.tobytes(),
                    ))
            session.add(QueryEvent(outcome=outcome))
            session.commit()
        return {
            "answer": answer,
            "source": {"id": policy["id"], "title": policy["title"]} if policy else None,
            "outcome": outcome,
            "policy_similarity": round(score, 4) if policy else None,
            "cache_similarity": round(cache_similarity, 4) if cache_similarity is not None else None,
        }

    @application.get("/api/policies")
    def policies(request: Request):
        return request.app.state.policies

    @application.get("/api/stats")
    def stats(request: Request):
        state = request.app.state
        with Session(state.engine) as session:
            counts = dict(session.execute(
                select(QueryEvent.outcome, func.count()).group_by(QueryEvent.outcome)
            ).all())
            entries = session.scalar(
                select(func.count()).select_from(CacheEntry).where(CacheEntry.version == state.version)
            )
        total = sum(counts.values())
        hits = counts.get("semantic_cache", 0)
        return {
            "total_questions": total,
            "cache_hits": hits,
            "knowledge_base_answers": counts.get("knowledge_base", 0),
            "unanswered": counts.get("unanswered", 0),
            "cache_entries": entries,
            "cache_hit_rate": hits / total if total else 0.0,
        }

    application.mount("/", StaticFiles(directory=ROOT / "frontend" / "static", html=True))
    return application


app = create_app()

