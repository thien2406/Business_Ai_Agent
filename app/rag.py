import hashlib
import json
import math
import os
from pathlib import Path
import re

import httpx

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Query


ROOT = Path(__file__).resolve().parents[1]

load_dotenv(ROOT / ".env")

from app.database import connect_db


KNOWLEDGE_DIR = ROOT / "data" / "knowledge"

EMBED_MODEL = os.getenv(
    "RAG_EMBED_MODEL",
    "bge-m3",
)

OLLAMA_URL = os.getenv(
    "RAG_OLLAMA_BASE_URL",
    "http://127.0.0.1:11434",
).rstrip("/")

MIN_SCORE_SETTING = os.getenv(
    "RAG_MIN_SCORE",
    "0.5",
)

DIMENSION = 1024

CHUNK_SIZE = 1000
OVERLAP = 150

CHUNKER_VERSION = "markdown-v1-1000-150"

router = APIRouter(
    prefix="/knowledge",
    tags=["RAG"],
)


class RagError(RuntimeError):
    pass


def split_document(text, fallback_title):
    """Chia tài liệu theo tiêu đề và thành các đoạn nhỏ."""

    text = (
        text
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .strip()
    )

    if not text:
        return []

    title_match = re.search(
        r"^#\s+(.+)$",
        text,
        re.MULTILINE,
    )

    title = (
        title_match.group(1).strip()
        if title_match
        else fallback_title
    )

    sections = []

    heading = title
    lines = []

    for line in text.splitlines():
        match = re.match(
            r"^#{1,6}\s+(.+)$",
            line,
        )

        if match:
            content = "\n".join(lines).strip()

            if content:
                sections.append(
                    (heading, content)
                )

            heading = match.group(1).strip()
            lines = []

        else:
            lines.append(line)

    content = "\n".join(lines).strip()

    if content:
        sections.append(
            (heading, content)
        )

    chunks = []

    for section, content in sections:
        start = 0

        while start < len(content):
            end = min(
                start + CHUNK_SIZE,
                len(content),
            )

            body = content[start:end].strip()

            if body:
                chunks.append({
                    "title": title,
                    "section": section,
                    "content": body,
                })

            if end == len(content):
                break

            start = end - OVERLAP

    return chunks


def embed_texts(texts):
    """Chuyển văn bản thành vector bằng Ollama."""

    try:
        response = httpx.post(
            f"{OLLAMA_URL}/api/embed",
            json={
                "model": EMBED_MODEL,
                "input": texts,
                "truncate": False,
                "keep_alive": "1m",
            },
            timeout=180,
        )

        response.raise_for_status()

        vectors = response.json().get(
            "embeddings"
        )

    except httpx.HTTPStatusError as error:
        raise RagError(
            f"Ollama trả HTTP {error.response.status_code}. "
            f"Kiểm tra ollama list; cần model {EMBED_MODEL}."
        ) from error

    except (
        httpx.RequestError,
        ValueError,
        AttributeError,
    ) as error:
        raise RagError(
            "Không lấy được embeddings từ Ollama. "
            "Kiểm tra Ollama đang chạy."
        ) from error

    if (
        not isinstance(vectors, list)
        or len(vectors) != len(texts)
    ):
        raise RagError(
            "Số vector trả về không khớp số đoạn văn bản."
        )

    clean = []

    for vector in vectors:
        if (
            not isinstance(vector, list)
            or len(vector) != DIMENSION
        ):
            raise RagError(
                f"Cần vector {DIMENSION} chiều. "
                "Giữ model bge-m3 cho schema hiện tại."
            )

        invalid = any(
            type(value) not in (int, float)
            or not math.isfinite(value)
            for value in vector
        )

        if invalid:
            raise RagError(
                "Vector có giá trị không hợp lệ."
            )

        if not any(value != 0 for value in vector):
            raise RagError(
                "Không thể tìm theo cosine với vector toàn số 0."
            )

        clean.append(vector)

    return clean


def index_documents(force=False, prune=False):
    """Nạp tài liệu; file không đổi sẽ được bỏ qua."""

    KNOWLEDGE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    files = sorted(
        path
        for path in KNOWLEDGE_DIR.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".md", ".txt"}
        and path.resolve().is_relative_to(
            KNOWLEDGE_DIR.resolve()
        )
    )

    if not files:
        raise RagError(
            f"Chưa có file .md hoặc .txt trong "
            f"{KNOWLEDGE_DIR}."
        )

    report = {
        "indexed": [],
        "unchanged": [],
        "missing_sources": [],
        "removed": [],
    }

    live_sources = set()

    for path in files:
        source = path.relative_to(
            KNOWLEDGE_DIR
        ).as_posix()

        live_sources.add(source)

        raw = path.read_bytes()

        if len(raw) > 2_000_000:
            raise RagError(
                f"File {source} lớn hơn 2 MB. "
                "Hãy chia thành tài liệu nhỏ hơn."
            )

        text = raw.decode("utf-8-sig")

        chunks = split_document(
            text,
            path.stem,
        )

        if not chunks:
            raise RagError(
                f"File {source} không có nội dung. "
                "Chưa thay chỉ mục cũ của file này."
            )

        digest = hashlib.sha256(raw).hexdigest()

        with connect_db() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    document_hash,
                    embedding_model,
                    chunker_version
                FROM rag_chunks
                WHERE source = %s
                LIMIT 1
                """,
                (source,),
            )

            previous = cur.fetchone()

        unchanged = (
            previous
            and previous["document_hash"] == digest
            and previous["embedding_model"] == EMBED_MODEL
            and previous["chunker_version"] == CHUNKER_VERSION
        )

        if not force and unchanged:
            report["unchanged"].append(source)
            continue

        vectors = []

        # Tạo embeddings theo từng nhóm tối đa 8 đoạn.
        for offset in range(0, len(chunks), 8):
            batch = chunks[offset:offset + 8]

            texts = [
                (
                    f"{chunk['title']}\n"
                    f"{chunk['section']}\n"
                    f"{chunk['content']}"
                )
                for chunk in batch
            ]

            vectors.extend(
                embed_texts(texts)
            )

        # Chỉ thay dữ liệu cũ khi đã tạo đủ embeddings.
        with connect_db() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT pg_advisory_xact_lock(
                    hashtextextended(%s, 0)
                )
                """,
                (source,),
            )

            cur.execute(
                """
                DELETE FROM rag_chunks
                WHERE source = %s
                """,
                (source,),
            )

            for number, (chunk, vector) in enumerate(
                zip(chunks, vectors),
                1,
            ):
                cur.execute(
                    """
                    INSERT INTO rag_chunks (
                        source,
                        title,
                        section,
                        chunk_no,
                        content,
                        document_hash,
                        embedding_model,
                        chunker_version,
                        embedding
                    )
                    VALUES (
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s,
                        %s::vector
                    )
                    """,
                    (
                        source,
                        chunk["title"],
                        chunk["section"],
                        number,
                        chunk["content"],
                        digest,
                        EMBED_MODEL,
                        CHUNKER_VERSION,
                        json.dumps(
                            vector,
                            allow_nan=False,
                        ),
                    ),
                )

        report["indexed"].append({
            "source": source,
            "chunks": len(chunks),
        })

    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT DISTINCT source FROM rag_chunks"
        )

        missing = sorted(
            row["source"]
            for row in cur.fetchall()
            if row["source"] not in live_sources
        )

        report["missing_sources"] = missing

        if prune:
            for source in missing:
                cur.execute(
                    """
                    DELETE FROM rag_chunks
                    WHERE source = %s
                    """,
                    (source,),
                )

            report["removed"] = missing

    return report


def search_knowledge(question, top_k=4):
    """Tìm những đoạn tài liệu gần nghĩa với câu hỏi."""

    question = question.strip()

    if not 3 <= len(question) <= 1000:
        raise RagError(
            "Câu hỏi cần từ 3 đến 1000 ký tự."
        )

    if not 1 <= top_k <= 5:
        raise RagError(
            "top_k cần từ 1 đến 5."
        )

    try:
        min_score = float(
            MIN_SCORE_SETTING
        )

    except ValueError as error:
        raise RagError(
            "RAG_MIN_SCORE cần là một số."
        ) from error

    if (
        not math.isfinite(min_score)
        or not -1 <= min_score <= 1
    ):
        raise RagError(
            "RAG_MIN_SCORE cần nằm trong khoảng -1 đến 1."
        )

    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT COUNT(*) AS count
            FROM rag_chunks
            WHERE embedding_model = %s
            """,
            (EMBED_MODEL,),
        )

        if cur.fetchone()["count"] == 0:
            return {
                "status": "empty_index",
                "query": question,
                "items": [],
                "message": (
                    "Chưa nạp tài liệu cho model này."
                ),
            }

    query_vector = embed_texts(
        [question]
    )[0]

    vector = json.dumps(
        query_vector,
        allow_nan=False,
    )

    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                source,
                title,
                section,
                chunk_no,
                content,
                indexed_at,
                1 - (
                    embedding <=> %s::vector
                ) AS score
            FROM rag_chunks
            WHERE embedding_model = %s
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (
                vector,
                EMBED_MODEL,
                vector,
                top_k,
            ),
        )

        rows = cur.fetchall()

    items = []

    for row in rows:
        if (
            row["score"] is None
            or row["score"] < min_score
        ):
            continue

        items.append({
            "source": row["source"],
            "title": row["title"],
            "section": row["section"],
            "chunk_no": row["chunk_no"],
            "content": row["content"],
            "citation": (
                f"[{row['source']}"
                f"#đoạn-{row['chunk_no']}]"
            ),
            "score": round(
                float(row["score"]),
                4,
            ),
            "indexed_at": row["indexed_at"],
        })

    return {
        "status": "ok" if items else "no_evidence",
        "query": question,
        "items": items,
    }


@router.get("/search")
def knowledge_search(
    q: str = Query(
        min_length=3,
        max_length=1000,
    ),
    top_k: int = Query(
        default=4,
        ge=1,
        le=5,
    ),
):
    if len(q.strip()) < 3:
        raise HTTPException(
            status_code=422,
            detail=(
                "Câu hỏi cần ít nhất 3 ký tự có nội dung."
            ),
        )

    try:
        return search_knowledge(
            q,
            top_k,
        )

    except RagError as error:
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error


@router.get("/health")
def knowledge_health():
    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT
                COUNT(*) AS chunks,
                COUNT(DISTINCT source) AS documents
            FROM rag_chunks
            WHERE embedding_model = %s
            """,
            (EMBED_MODEL,),
        )

        counts = cur.fetchone()

    return {
        "embedding_model": EMBED_MODEL,
        "dimension": DIMENSION,
        **counts,
    }