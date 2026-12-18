import hashlib
import json
import os
from contextlib import asynccontextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from psycopg.types.json import Jsonb

from app.database import connect_db
from app.schemas import ChatInput, QuoteInput, ReviewInput

import logging

from starlette.concurrency import run_in_threadpool

from app.chat_quote_metadata import quotes_for_chat

import os
import httpx

from fastapi import HTTPException
from app.schemas import ChatInput

from app.rag import router as rag_router


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

TOOL_KEY = os.environ["TOOL_API_KEY"]
MANAGER_KEY = os.environ["MANAGER_API_KEY"]
WEBHOOK_KEY = os.environ["WEBHOOK_KEY"]

N8N_URL = os.getenv(
    "N8N_WEBHOOK_URL",
    "http://n8n:5678/webhook/sales-agent",
)

key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
)



def require_tool(key: str | None = Depends(key_header)):
    if key not in {TOOL_KEY, MANAGER_KEY}:
        raise HTTPException(
            status_code=401,
            detail="Thiếu hoặc sai API key.",
        )


def require_manager(key: str | None = Depends(key_header)):
    if key != MANAGER_KEY:
        raise HTTPException(
            status_code=403,
            detail="Chỉ quản lý được phê duyệt.",
        )


app = FastAPI(
    title="Business AI Agent",
    version="0.1.0",
)

app.include_router(
    rag_router,
    dependencies=[Depends(require_tool)],
)


def build_preview(conn, payload: QuoteInput):
    customer = conn.execute(
        "SELECT * FROM customers WHERE id = %s",
        (payload.customer_id,),
    ).fetchone()

    product = conn.execute(
        "SELECT * FROM products WHERE id = %s",
        (payload.product_id,),
    ).fetchone()

    if customer is None:
        raise HTTPException(404, "Không tìm thấy khách hàng.")

    if product is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")

    if payload.quantity > product["stock"]:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Không đủ hàng.",
                "available": product["stock"],
                "requested": payload.quantity,
            },
        )

    subtotal = product["price"] * payload.quantity

    discount_amount = int(
        (
            Decimal(subtotal)
            * payload.discount_percent
            / Decimal("100")
        ).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )

    return {
        "customer_id": customer["id"],
        "customer_name": customer["name"],
        "product_id": product["id"],
        "product_name": product["name"],
        "quantity": payload.quantity,
        "unit_price": product["price"],
        "discount_percent": format(
            payload.discount_percent, ".2f"
        ),
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "total": subtotal - discount_amount,
        "currency": "VND",
        "tax_included": False,
        "stock_reserved": False,
        "approval_required": payload.discount_percent > 5,
    }


def quote_result(row):
    return {
        "id": row["id"],
        **row["snapshot"],
        "status": row["status"],
        "created_at": row["created_at"],
        "reviewed_at": row["reviewed_at"],
        "review_note": row["review_note"],
    }


@app.get("/")
def home():
    return FileResponse(
        ROOT / "app" / "frondend" / "index.html"
    )


@app.get("/health")
def health():
    with connect_db() as conn:
        conn.execute("SELECT 1")

    return {
        "status": "ok",
        "database": "connected",
    }


@app.get(
    "/customers",
    dependencies=[Depends(require_tool)],
)
def customers(q: str = Query(default="", max_length=100)):
    with connect_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM customers
            WHERE name ILIKE %s
            ORDER BY id
            LIMIT 100
            """,
            (f"%{q}%",),
        ).fetchall()

    return {"items": rows}


@app.get(
    "/products",
    dependencies=[Depends(require_tool)],
)
def products(q: str = Query(default="", max_length=100)):
    with connect_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM products
            WHERE name ILIKE %s
            ORDER BY id
            LIMIT 100
            """,
            (f"%{q}%",),
        ).fetchall()

    return {"items": rows}


@app.get(
    "/inventory",
    dependencies=[Depends(require_tool)],
)
def inventory(product_id: int = Query(gt=0)):
    with connect_db() as conn:
        product = conn.execute(
            "SELECT * FROM products WHERE id = %s",
            (product_id,),
        ).fetchone()

    if product is None:
        raise HTTPException(404, "Không tìm thấy sản phẩm.")

    return product


@app.post(
    "/quotes/preview",
    dependencies=[Depends(require_tool)],
)
def preview_quote(payload: QuoteInput):
    with connect_db() as conn:
        return build_preview(conn, payload)


@app.post(
    "/quotes",
    dependencies=[Depends(require_tool)],
)
def create_quote(
    payload: QuoteInput,
    idempotency_key: str = Header(
        min_length=8,
        max_length=128,
    ),
):
    normalized = payload.model_dump(mode="json")
    normalized["discount_percent"] = format(
        payload.discount_percent, ".2f"
    )

    request_hash = hashlib.sha256(
        json.dumps(
            normalized,
            sort_keys=True,
        ).encode()
    ).hexdigest()

    with connect_db() as conn:
        existing = conn.execute(
            "SELECT * FROM quotes WHERE request_key = %s",
            (idempotency_key,),
        ).fetchone()

        if existing:
            if existing["request_hash"] != request_hash:
                raise HTTPException(
                    409,
                    "Khóa yêu cầu đã dùng cho nội dung khác.",
                )

            return quote_result(existing)

        result = build_preview(conn, payload)

        status = (
            "pending_approval"
            if result["approval_required"]
            else "draft"
        )

        row = conn.execute(
            """
            INSERT INTO quotes (
                customer_id,
                product_id,
                request_key,
                request_hash,
                snapshot,
                status
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (request_key) DO NOTHING
            RETURNING *
            """,
            (
                payload.customer_id,
                payload.product_id,
                idempotency_key,
                request_hash,
                Jsonb(result),
                status,
            ),
        ).fetchone()

        # Xử lý trường hợp hai yêu cầu cùng key đến đồng thời.
        if row is None:
            row = conn.execute(
                "SELECT * FROM quotes WHERE request_key = %s",
                (idempotency_key,),
            ).fetchone()

            if row["request_hash"] != request_hash:
                raise HTTPException(
                    409,
                    "Khóa yêu cầu đã dùng cho nội dung khác.",
                )

        return quote_result(row)


@app.get(
    "/quotes/status",
    dependencies=[Depends(require_tool)],
)
def quote_status(quote_id: int = Query(gt=0)):
    with connect_db() as conn:
        row = conn.execute(
            "SELECT * FROM quotes WHERE id = %s",
            (quote_id,),
        ).fetchone()

    if row is None:
        raise HTTPException(404, "Không tìm thấy báo giá.")

    return quote_result(row)


@app.post(
    "/quotes/{quote_id}/review",
    dependencies=[Depends(require_manager)],
)
def review_quote(
    quote_id: int,
    payload: ReviewInput,
):
    target = (
        "approved"
        if payload.decision == "approve"
        else "rejected"
    )

    with connect_db() as conn:
        row = conn.execute(
            """
            SELECT * FROM quotes
            WHERE id = %s
            FOR UPDATE
            """,
            (quote_id,),
        ).fetchone()

        if row is None:
            raise HTTPException(404, "Không tìm thấy báo giá.")

        # Gửi lại cùng quyết định thì trả trạng thái hiện tại.
        if row["status"] == target:
            return quote_result(row)

        if row["status"] != "pending_approval":
            raise HTTPException(
                409,
                "Báo giá không ở trạng thái chờ duyệt.",
            )

        updated = conn.execute(
            """
            UPDATE quotes
            SET status = %s,
                reviewed_at = NOW(),
                review_note = %s
            WHERE id = %s
            RETURNING *
            """,
            (
                target,
                payload.note,
                quote_id,
            ),
        ).fetchone()

        return quote_result(updated)


@app.post("/chat")
async def chat(payload: ChatInput):
    # Đọc thông tin kết nối n8n từ môi trường.
    chat_url = os.getenv("N8N_CHAT_URL", "").strip()
    webhook_key = os.getenv("WEBHOOK_KEY", "").strip()

    if not chat_url or not webhook_key:
        raise HTTPException(
            status_code=503,
            detail="Thiếu N8N_CHAT_URL hoặc WEBHOOK_KEY trong .env.",
        )

    # Chuyển tin nhắn của giao diện sang định dạng Chat Trigger.
    request_body = {
        "action": "sendMessage",
        "sessionId": str(payload.session_id),
        "chatInput": payload.message,
    }

    try:
        async with httpx.AsyncClient(timeout=240.0) as client:
            response = await client.post(
                chat_url,
                auth=httpx.BasicAuth("business-agent", webhook_key),
                json=request_body,
            )

            response.raise_for_status()

    except httpx.TimeoutException as error:
        raise HTTPException(
            status_code=504,
            detail=(
                "n8n phản hồi quá lâu. Kiểm tra Executions "
                "trước khi gửi lại yêu cầu tạo báo giá."
            ),
        ) from error

    except httpx.HTTPStatusError as error:
        raise HTTPException(
            status_code=502,
            detail=(
                f"n8n trả HTTP {error.response.status_code}. "
                "Kiểm tra Chat URL, Publish và Basic Auth."
            ),
        ) from error

    except httpx.RequestError as error:
        raise HTTPException(
            status_code=502,
            detail="Không kết nối được n8n. Kiểm tra n8n đang chạy.",
        ) from error

    if "text/event-stream" in response.headers.get("content-type", ""):
        raise HTTPException(
            status_code=502,
            detail="Đổi Response Mode thành When Last Node Finishes.",
        )

    # n8n có thể trả về chuỗi hoặc đối tượng chứa output/text.
    try:
        result = response.json()
    except ValueError:
        result = response.text

    if isinstance(result, list):
        result = result[0] if result else None

    if isinstance(result, dict):
        answer = result.get("output") or result.get("text")
    elif isinstance(result, str):
        answer = result
    else:
        answer = None

    if not isinstance(answer, str) or not answer.strip():
        raise HTTPException(
            status_code=502,
            detail="n8n chưa trả về câu trả lời hợp lệ.",
        )

    # Giao diện sẽ đọc trường answer để hiển thị.
        quote_metadata_error = None

    try:
        quotes = await run_in_threadpool(
            quotes_for_chat,
            result,
        )

    except Exception:
        logging.getLogger(__name__).exception(
            "Không đọc được metadata báo giá"
        )

    quotes = []
    quote_metadata_error = None

    try:
        quotes = await run_in_threadpool(
            quotes_for_chat,
            result,
        )

    except Exception:
        logging.getLogger(__name__).exception(
            "Không đọc được metadata báo giá"
        )

        quote_metadata_error = (
            "Chưa kiểm tra lại được mã báo giá trong database. "
            "Hãy kiểm tra kết quả lưu trước khi gửi lại yêu cầu tạo."
        )

    return {
        "answer": answer,
        "quotes": quotes,
        "quote_metadata_error": quote_metadata_error,
    }