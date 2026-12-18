import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]

load_dotenv(ROOT / ".env")

from app.database import connect_db


def run(command, **kwargs):
    command = list(command)

    is_make = (
        command[0] == "make"
        or command[:2] == ["sudo", "make"]
    )

    if is_make:
        result = subprocess.run(
            [
                "xcrun",
                "--sdk",
                "macosx",
                "--show-sdk-path",
            ],
            check=True,
            capture_output=True,
            text=True,
        )

        sdk = Path(
            result.stdout.strip()
        ).resolve()

        header = sdk / "usr/include/inttypes.h"

        if not sdk.is_dir() or not header.is_file():
            raise SystemExit(
                f"SDK chưa hợp lệ hoặc thiếu inttypes.h: {sdk}. "
                "Kiểm tra cập nhật Command Line Tools "
                "trong Software Update."
            )

        command.append(
            f"PG_SYSROOT={sdk}"
        )

        print(
            f"Dùng macOS SDK: {sdk}",
            flush=True,
        )

    return subprocess.run(
        command,
        check=True,
        **kwargs,
    )


def main():
    if platform.system() != "Darwin":
        raise SystemExit(
            "Script cài đặt này chỉ dành cho macOS."
        )

    local_hosts = {
        "localhost",
        "127.0.0.1",
        "::1",
    }

    if os.getenv("DB_HOST", "localhost") not in local_hosts:
        raise SystemExit(
            "Script chỉ cài cho PostgreSQL trên cùng máy Mac. "
            "DB_HOST hiện không phải localhost."
        )

    with connect_db() as conn, conn.cursor() as cur:
        cur.execute("SHOW server_version_num")

        version_row = cur.fetchone()

        server_version_num = int(
            next(iter(version_row.values()))
        )

        major = server_version_num // 10000

        cur.execute(
            """
            SELECT name
            FROM pg_available_extensions
            WHERE name = 'vector'
            """
        )

        available = cur.fetchone() is not None

        cur.execute(
            """
            SELECT setting
            FROM pg_config
            WHERE name = 'BINDIR'
            """
        )

        config_row = cur.fetchone()

    if major < 15:
        raise SystemExit(
            "Bản cài đặt này cần PostgreSQL 15 trở lên."
        )

    if not available:
        if not config_row:
            raise SystemExit(
                "Không xác định được BINDIR. "
                "Kiểm tra quyền đọc view pg_config."
            )

        pg_config = (
            Path(config_row["setting"]) / "pg_config"
        )

        if not pg_config.is_file():
            raise SystemExit(
                f"Không tìm thấy {pg_config}. "
                f"Cần pg_config của PostgreSQL {major}."
            )

        version = run(
            [str(pg_config), "--version"],
            capture_output=True,
            text=True,
        ).stdout.strip()

        match = re.search(
            r"PostgreSQL\s+(\d+)",
            version,
        )

        if not match or int(match.group(1)) != major:
            raise SystemExit(
                f"Phiên bản không khớp: "
                f"server {major}, pg_config báo {version}."
            )

        check = subprocess.run(
            ["xcode-select", "-p"],
            capture_output=True,
            text=True,
        )

        if check.returncode:
            raise SystemExit(
                "Cần Command Line Tools. "
                "Chạy xcode-select --install, "
                "hoàn tất cài đặt rồi chạy lại."
            )

        for tool in ("git", "make"):
            if not shutil.which(tool):
                raise SystemExit(
                    f"Chưa tìm thấy {tool} trong Terminal."
                )

        print(
            f"Cài pgvector v1.0.0 cho {version} "
            f"bằng {pg_config}",
            flush=True,
        )

        with tempfile.TemporaryDirectory(
            prefix="business-agent-pgvector-"
        ) as directory:
            source = Path(directory) / "pgvector"

            run([
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                "v1.0.0",
                "https://github.com/pgvector/pgvector.git",
                str(source),
            ])

            run(
                ["make", f"PG_CONFIG={pg_config}"],
                cwd=source,
            )

            shared = Path(
                run(
                    [str(pg_config), "--sharedir"],
                    capture_output=True,
                    text=True,
                ).stdout.strip()
            )

            library = Path(
                run(
                    [str(pg_config), "--pkglibdir"],
                    capture_output=True,
                    text=True,
                ).stdout.strip()
            )

            command = [
                "make",
                f"PG_CONFIG={pg_config}",
                "install",
            ]

            can_write = (
                os.access(shared, os.W_OK)
                and os.access(library, os.W_OK)
            )

            if not can_write:
                print(
                    "Bước cài cần quyền ghi thư mục PostgreSQL. "
                    "sudo sẽ hỏi mật khẩu máy Mac trong Terminal.",
                    flush=True,
                )

                command.insert(0, "sudo")

            run(command, cwd=source)

    with connect_db() as conn, conn.cursor() as cur:
        cur.execute(
            "CREATE EXTENSION IF NOT EXISTS vector"
        )

        cur.execute(
            """
            SELECT extversion
            FROM pg_extension
            WHERE extname = 'vector'
            """
        )

        print(
            "Đã bật pgvector:",
            cur.fetchone()["extversion"],
        )


if __name__ == "__main__":
    try:
        main()

    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"Lệnh cài đặt dừng với mã {error.returncode}. "
            "Xem thông báo lỗi phía trên."
        ) from error