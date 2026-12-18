import argparse
import json
import os
from pathlib import Path

import httpx

from dotenv import load_dotenv


def main():
    root = Path(__file__).resolve().parents[1]

    load_dotenv(root / ".env")

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "question",
        nargs="?",
        default=(
            "Sản phẩm lỗi được đổi trong bao nhiêu ngày?"
        ),
    )

    args = parser.parse_args()

    key = os.getenv("TOOL_API_KEY", "")

    if not key:
        raise SystemExit(
            "Chưa có TOOL_API_KEY trong .env."
        )

    try:
        response = httpx.get(
            "http://127.0.0.1:8001/knowledge/search",
            headers={
                "X-API-Key": key,
            },
            params={
                "q": args.question,
                "top_k": 4,
            },
            timeout=180,
        )

        print(
            "HTTP",
            response.status_code,
        )

        print(
            json.dumps(
                response.json(),
                ensure_ascii=False,
                indent=2,
            )
        )

    except (
        httpx.RequestError,
        ValueError,
    ) as error:
        raise SystemExit(
            f"Chưa kiểm tra được API RAG: {error}"
        ) from error


if __name__ == "__main__":
    main()