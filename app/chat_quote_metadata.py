import json

from app.database import connect_db


STATUSES = {
    "draft",
    "pending_approval",
    "approved",
    "rejected",
}

QUOTE_FIELDS = {
    "id",
    "status",
    "customer_id",
    "product_id",
    "quantity",
    "total",
}


def _tool_quote_objects(value, depth=0):
    if depth > 10:
        return

    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, TypeError):
            return

    if isinstance(value, list):
        for item in value:
            yield from _tool_quote_objects(item, depth + 1)

    elif isinstance(value, dict):
        quote_id = value.get("id")

        if (
            QUOTE_FIELDS.issubset(value)
            and type(quote_id) is int
            and 0 < quote_id <= 9007199254740991
            and isinstance(value.get("status"), str)
            and value["status"] in STATUSES
        ):
            yield value

        for item in value.values():
            if isinstance(item, (dict, list, str)):
                yield from _tool_quote_objects(item, depth + 1)


def quotes_for_chat(result):
    """Lấy thông tin báo giá và đối chiếu với database."""

    if isinstance(result, list):
        result = result[0] if result else {}

    if not isinstance(result, dict):
        return []

    candidates = {}

    steps = result.get("intermediateSteps", [])

    if not isinstance(steps, list):
        return []

    for step in steps:
        if not isinstance(step, dict):
            continue

        action = step.get("action") or {}

        if isinstance(action, dict) and (
            action.get("hitlDenied") or action.get("errored")
        ):
            continue

        # Chỉ đọc kết quả công cụ.
        # Không lấy mã từ câu trả lời tự do của Agent.
        for candidate in _tool_quote_objects(
            step.get("observation")
        ):
            candidates[candidate["id"]] = candidate

    if not candidates:
        return []

    verified = []

    with connect_db() as conn:
        with conn.cursor() as cur:
            for quote_id, candidate in candidates.items():
                cur.execute(
                    """
                    SELECT
                        id,
                        snapshot,
                        status,
                        reviewed_at,
                        review_note
                    FROM quotes
                    WHERE id = %s
                    """,
                    (quote_id,),
                )

                row = cur.fetchone()

                if not row:
                    continue

                snapshot = row["snapshot"]

                if not isinstance(snapshot, dict):
                    continue

                # Đối chiếu đúng khách hàng, sản phẩm và số lượng.
                if any(
                    str(snapshot.get(field))
                    != str(candidate.get(field))
                    for field in (
                        "customer_id",
                        "product_id",
                        "quantity",
                    )
                ):
                    continue

                verified.append({
                    "id": row["id"],
                    "status": row["status"],
                    "customer_name": snapshot.get("customer_name"),
                    "product_name": snapshot.get("product_name"),
                    "quantity": snapshot.get("quantity"),
                    "total": snapshot.get("total"),
                    "currency": snapshot.get("currency", "VND"),
                    "reviewed_at": row["reviewed_at"],
                    "review_note": row["review_note"],
                })

    return verified