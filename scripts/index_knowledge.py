import argparse
import json

from app.rag import index_documents


def main():
    parser = argparse.ArgumentParser(
        description="Nạp tài liệu vào chỉ mục RAG"
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Tạo lại embeddings kể cả file không đổi",
    )

    parser.add_argument(
        "--prune",
        action="store_true",
        help=(
            "Xóa chỉ mục của tài liệu không còn "
            "trong thư mục knowledge"
        ),
    )

    args = parser.parse_args()

    try:
        report = index_documents(
            force=args.force,
            prune=args.prune,
        )

    except Exception as error:
        raise SystemExit(
            f"Nạp tài liệu chưa thành công: {error}"
        ) from error

    print(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )
    )

    if (
        report["missing_sources"]
        and not args.prune
    ):
        print(
            "Có tài liệu đã bỏ khỏi thư mục "
            "nhưng còn trong chỉ mục. "
            "Dùng --prune nếu muốn xóa chỉ mục các file đó."
        )


if __name__ == "__main__":
    main()