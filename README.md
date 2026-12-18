# Business AI Agent

Trợ lý bán hàng với giao diện chat tiếng Việt, backend FastAPI, PostgreSQL và workflow AI trên n8n. Ứng dụng hỗ trợ tra cứu khách hàng, sản phẩm, tồn kho, lập báo giá và phê duyệt chiết khấu.

Phần RAG cho phép tìm kiếm thông tin trong tài liệu nội bộ bằng Ollama và pgvector. Tài liệu DemoTech đi kèm là dữ liệu giả lập phục vụ học tập và thử nghiệm.

## Chạy nhanh

Áp dụng khi đã có `.venv`, `.env`, database cùng các bảng cần thiết và workflow n8n đã được cấu hình. Xem **Cài đặt lần đầu** nếu chưa chuẩn bị các thành phần này.

Mở Docker Desktop và khởi động PostgreSQL trên máy, sau đó chạy:

```bash
cd /Users/admin/Documents/Workspace/Bussiness-agent
docker compose -f compose.n8n.yaml up -d
source .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

| Địa chỉ                   | Chức năng                        |
| ---------------------------- | ---------------------------------- |
| http://localhost:8001        | Giao diện chat                    |
| http://localhost:8001/docs   | Tài liệu và giao diện thử API |
| http://localhost:8001/health | Kiểm tra kết nối PostgreSQL     |
| http://localhost:5678        | Giao diện quản trị n8n          |

Hướng dẫn sử dụng backend trên máy, PostgreSQL trên máy và n8n trong Docker. Cổng **8001** khớp với `scripts/check_rag.py`; backend lắng nghe trên `0.0.0.0` để n8n trong Docker có thể gọi lại API.

## Chức năng và quy tắc nghiệp vụ

- Tra cứu khách hàng, sản phẩm và tồn kho qua API.
- Xem trước báo giá, lưu báo giá và kiểm tra trạng thái.
- Chiết khấu từ 0% đến 5% tạo báo giá `draft`; trên 5% chuyển thành `pending_approval`. Mức chiết khấu tối đa là 20%.
- Quản lý duyệt hoặc từ chối báo giá đang chờ bằng API riêng.
- Dùng header `Idempotency-Key` khi tạo báo giá để gửi lại cùng yêu cầu mà không lưu trùng.
- Tìm kiếm tài liệu `.md` và `.txt`, trả về nội dung, nguồn trích dẫn và điểm tương đồng.

Báo giá chưa giữ hàng và chưa bao gồm thuế. Giá, tồn kho và trạng thái báo giá phải được lấy từ API nghiệp vụ. Tài liệu RAG cung cấp thông tin giới thiệu và chính sách; workflow n8n cần được cấu hình sử dụng đúng nguồn dữ liệu.

## Cấu trúc dự án

```text
app/
  main.py                   API nghiệp vụ, chat và phục vụ giao diện
  database.py               Kết nối PostgreSQL qua các biến DB_*
  schemas.py                Schema dữ liệu đầu vào
  chat_quote_metadata.py    Đối chiếu báo giá từ công cụ với database
  rag.py                    Nạp và tìm kiếm tài liệu
  frondend/index.html       Giao diện chat, đúng tên thư mục hiện tại
data/knowledge/             Tài liệu demo
scripts/
  setup_pgvector.py         Cài/bật pgvector cho PostgreSQL trên macOS
  index_knowledge.py        Nạp tài liệu vào database
  check_rag.py              Gọi thử API RAG ở cổng 8001
compose.n8n.yaml            Chạy riêng n8n
compose.yaml               Cấu hình Docker gồm db, backend và n8n
Dockerfile                 Image backend dùng Python 3.12
requirements.txt           Thư viện Python
```

Luồng chat: **Trình duyệt → FastAPI `/chat` → n8n Chat Trigger → AI Agent**. Agent gọi các API FastAPI để tra cứu nghiệp vụ hoặc tài liệu. Repository hiện chưa có file export workflow n8n.

## Cài đặt lần đầu

### 1. Chuẩn bị môi trường Python

Dockerfile sử dụng Python 3.12. Cần Docker Desktop để chạy n8n và PostgreSQL để lưu dữ liệu. Khi dùng RAG, cần thêm Ollama và pgvector; script cài pgvector đi kèm hỗ trợ PostgreSQL 15 trở lên trên macOS.

Tại thư mục gốc dự án, tạo môi trường ảo nếu chưa có:

```bash
python3 -m venv .venv
```

Kích hoạt và cài thư viện:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. Cấu hình `.env`

Tạo `.env` tại thư mục gốc với các biến dưới đây. Nếu đã có file, giữ các khóa và thông tin kết nối đang dùng. Những giá trị mật khẩu/khóa trong mẫu đều là giá trị thay thế.

```dotenv
DB_HOST=::1
DB_PORT=5433
DB_NAME=agentdb
DB_USER=postgres
DB_PASSWORD=replace_with_database_password

TOOL_API_KEY=replace_with_tool_key
MANAGER_API_KEY=replace_with_manager_key
WEBHOOK_KEY=replace_with_n8n_basic_auth_password
N8N_CHAT_URL=http://localhost:5678/webhook/<workflow-id>/chat

RAG_OLLAMA_BASE_URL=http://127.0.0.1:11434
RAG_EMBED_MODEL=bge-m3
RAG_MIN_SCORE=0.5
```

`::1:5433` là địa chỉ PostgreSQL trong cấu hình hiện tại. Thay `DB_*` theo database thực tế của bạn. Backend đọc các biến này; `DATABASE_URL` không thay thế chúng.

| Biến                                                               | Công dụng                                                                 |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Kết nối PostgreSQL                                                        |
| `TOOL_API_KEY`                                                    | Gọi API nghiệp vụ và RAG qua header `X-API-Key`                       |
| `MANAGER_API_KEY`                                                 | Gọi API nghiệp vụ, RAG và duyệt báo giá                              |
| `WEBHOOK_KEY`                                                     | Mật khẩu Basic Auth khi backend gọi n8n                                  |
| `N8N_CHAT_URL`                                                    | Production Chat URL của workflow n8n                                       |
| `RAG_OLLAMA_BASE_URL`                                             | Địa chỉ Ollama, mặc định `http://127.0.0.1:11434`                   |
| `RAG_EMBED_MODEL`                                                 | Model embedding, mặc định `bge-m3`; code yêu cầu vector 1024 chiều  |
| `RAG_MIN_SCORE`                                                   | Ngưỡng điểm tìm kiếm, mặc định `0.5`, chấp nhận từ -1 đến 1 |

Có thể tạo khóa riêng bằng lệnh sau, chạy lại cho từng khóa cần tạo:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Khởi động lại backend sau khi sửa `.env`. Biến đã được export trong terminal có thể được ưu tiên hơn giá trị trong file do cách code sử dụng `load_dotenv()`.

### 3. Chuẩn bị database

Khởi động PostgreSQL bằng công cụ đã dùng để cài trên máy. Kiểm tra kết nối với cấu hình mẫu:

```bash
psql -h ::1 -p 5433 -U postgres -d agentdb -c 'SELECT 1;'
```

Nếu chưa có database, tạo một lần bằng tài khoản có quyền phù hợp:

```bash
psql -h ::1 -p 5433 -U postgres -d postgres -c 'CREATE DATABASE agentdb;'
```

API bán hàng cần các bảng `customers`, `products`, `quotes`. RAG cần thêm extension `vector` và bảng `rag_chunks`. Repository chưa có migration; phần **Schema tham khảo** bên dưới cung cấp cấu trúc tối thiểu cho database demo mới.

`/health` chỉ chạy `SELECT 1` để kiểm tra kết nối, không xác nhận đủ bảng hoặc kiểm tra n8n/Ollama.

### 4. Cấu hình workflow n8n

Chạy n8n bằng `docker compose -f compose.n8n.yaml up -d`, mở http://localhost:5678 và tạo hoặc mở workflow chat. Dữ liệu n8n được lưu trong volume `n8n_data`.

Thiết lập theo [tài liệu Chat Trigger của n8n](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-langchain.chattrigger/), đồng thời khớp với cách backend hiện tại gửi và nhận dữ liệu:

1. Thêm **Chat Trigger**, cho phép truy cập chat và chọn **Embedded Chat**.
2. Chọn **Basic Auth** với username `business-agent` và password trùng `WEBHOOK_KEY` trong `.env`. Username này đang được cố định trong backend.
3. Chọn **Response Mode → When Last Node Finishes**.
4. Kết nối với AI Agent hoặc Chain, cấu hình model chat và credentials. Model `bge-m3` của RAG dùng cho embeddings, không thay thế model chat.
5. Đảm bảo node cuối trả trường `output` hoặc `text` chứa câu trả lời dạng chuỗi.
6. Publish/Activate workflow, lấy **Production Chat URL** đưa vào `N8N_CHAT_URL`, rồi khởi động lại backend.

Backend gửi `action=sendMessage`, `sessionId` và `chatInput` tới Chat URL. Workflow cần cấu hình bộ nhớ nếu muốn sử dụng lịch sử hội thoại theo session.

Khi công cụ HTTP của Agent gọi API trên máy Mac, dùng base URL **`http://host.docker.internal:8001`** và header `X-API-Key` bằng `TOOL_API_KEY`. Trong container n8n, `localhost` là chính container.

Để dùng RAG, thêm công cụ gọi `GET /knowledge/search` với query `q`. Để hiện thẻ báo giá trong giao diện, kết quả workflow cần chứa `intermediateSteps` với kết quả công cụ trong `observation`; backend đối chiếu các báo giá này với database trước khi hiển thị.

### 5. Khởi động backend

```bash
source .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

Mở http://localhost:8001 để chat hoặc http://localhost:8001/docs để thử API. Nếu cần dùng cổng 8000, đổi `--port` và URL công cụ n8n tương ứng; `scripts/check_rag.py` hiện gọi cố định cổng 8001.

## Thiết lập RAG

### 1. Chạy Ollama và tải model

Mở ứng dụng Ollama. Nếu dịch vụ chưa chạy, dùng terminal riêng:

```bash
ollama serve
```

Tải và kiểm tra model theo [hướng dẫn CLI Ollama](https://docs.ollama.com/cli):

```bash
ollama pull bge-m3
ollama ls
```

### 2. Bật pgvector và tạo bảng

Với PostgreSQL trên cùng máy Mac, chạy:

```bash
python -m scripts.setup_pgvector
```

Script đọc `.env`, kiểm tra PostgreSQL 15+ và cài pgvector khi cần. Bước cài đặt có thể tải mã nguồn, dùng Command Line Tools, `git`, `make` và hỏi mật khẩu `sudo` để ghi vào thư mục PostgreSQL. Script bật extension nhưng chưa tạo bảng `rag_chunks`.

Nếu cài bằng phương thức khác, xem [hướng dẫn pgvector](https://github.com/pgvector/pgvector#installation). Trong SQL editor hoặc `psql` đã kết nối vào `agentdb`, chạy schema RAG ở cuối tài liệu.

### 3. Nạp và kiểm tra tài liệu

Đặt file `.md` hoặc `.txt` mã hóa UTF-8 trong `data/knowledge/`, tối đa 2 MB mỗi file. Tại thư mục gốc, trong môi trường Python đã kích hoạt:

```bash
python -m scripts.index_knowledge
```

File không đổi được bỏ qua. Dùng `--force` để tạo lại embeddings; `--prune` để xóa các đoạn trong chỉ mục thuộc những file đã bỏ khỏi thư mục nguồn.

Khi backend đang chạy ở cổng 8001:

```bash
python -m scripts.check_rag
python -m scripts.check_rag "Sản phẩm lỗi được đổi trong bao nhiêu ngày?"
```

Script tự đọc `TOOL_API_KEY`. Kết quả tìm kiếm có trạng thái `ok`, `empty_index` (chưa nạp tài liệu cho model hiện tại) hoặc `no_evidence` (không có đoạn đạt ngưỡng điểm). Việc nạp tài liệu chưa tự kết nối RAG vào Agent; cần cấu hình công cụ n8n như hướng dẫn phía trên.

## API chính

| Phương thức | Endpoint                            | Quyền và mục đích                                                               |
| -------------- | ----------------------------------- | ------------------------------------------------------------------------------------ |
| GET            | `/`                               | Giao diện chat, không cần API key                                                 |
| GET            | `/health`                         | Kiểm tra database, không cần API key                                              |
| POST           | `/chat`                           | Nhận `message`, `session_id`, `request_id`; endpoint không yêu cầu API key |
| GET            | `/customers?q=...`                | Tool hoặc quản lý; tìm khách hàng theo tên                                    |
| GET            | `/products?q=...`                 | Tool hoặc quản lý; tìm sản phẩm theo tên                                      |
| GET            | `/inventory?product_id=1`         | Tool hoặc quản lý; xem tồn kho                                                   |
| POST           | `/quotes/preview`                 | Tool hoặc quản lý; tính báo giá, chưa lưu                                    |
| POST           | `/quotes`                         | Tool hoặc quản lý; lưu báo giá, cần `Idempotency-Key`                       |
| GET            | `/quotes/status?quote_id=1`       | Tool hoặc quản lý; xem trạng thái                                               |
| POST           | `/quotes/{quote_id}/review`       | Chỉ quản lý; duyệt hoặc từ chối                                               |
| GET            | `/knowledge/health`               | Tool hoặc quản lý; đếm tài liệu và đoạn đã nạp                          |
| GET            | `/knowledge/search?q=...&top_k=4` | Tool hoặc quản lý; tìm tài liệu, `top_k` từ 1 đến 5                       |

Tại `/docs`, chọn **Authorize** và nhập khóa tương ứng. Lấy ID khách hàng và sản phẩm thực tế từ API tra cứu trước khi tạo báo giá. Ví dụ body của `/quotes/preview` và `/quotes`:

```json
{
  "customer_id": 1,
  "product_id": 1,
  "quantity": 2,
  "discount_percent": "6.00"
}
```

Khi gọi `/quotes`, thêm header `Idempotency-Key`, ví dụ `demo-quote-0001` (8–128 ký tự). Giữ cùng khóa khi gửi lại cùng nội dung; dùng khóa mới cho yêu cầu mới. Dùng lại khóa với nội dung khác trả HTTP 409. Trường `request_id` của `/chat` hiện không được chuyển sang n8n và không thay thế header này.

Để duyệt một báo giá `pending_approval`, dùng `MANAGER_API_KEY` và gửi `{"decision":"approve","note":"Đồng ý chiết khấu"}` tới endpoint review. Dùng `reject` để từ chối.

## Xử lý lỗi

| Lỗi                                                            | Cách kiểm tra                                                                                                          |
| --------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Không kết nối được Docker daemon / thiếu `docker.sock` | Mở Docker Desktop và chờ khởi động xong.                                                                           |
| Không kết nối được n8n                                    | Chạy `docker compose -f compose.n8n.yaml ps`, mở http://localhost:5678 và kiểm tra `N8N_CHAT_URL`.               |
| n8n HTTP 401/403                                                | Kiểm tra Basic Auth: username `business-agent`, password trùng `WEBHOOK_KEY`.                                      |
| n8n HTTP 404                                                    | Kiểm tra Production Chat URL và trạng thái Publish/Activate.                                                         |
| n8n phản hồi quá lâu                                        | Backend chờ tối đa 240 giây. Kiểm tra Executions và kết quả lưu báo giá trước khi gửi lại yêu cầu tạo. |
| Phản hồi chat không hợp lệ                                 | Chọn `When Last Node Finishes`; node cuối trả `output` hoặc `text` có nội dung, không trả stream.          |
| `KeyError` khi chạy backend                                  | Kiểm tra `.env`, đặc biệt các khóa `TOOL_API_KEY`, `MANAGER_API_KEY`, `WEBHOOK_KEY`.                       |
| Không kết nối được database                               | Kiểm tra PostgreSQL đang chạy và các biến `DB_*`; mẫu hiện dùng cổng 5433.                                   |
| `relation ... does not exist`                                 | Kiểm tra các bảng nghiệp vụ và `rag_chunks`; xem schema bên dưới.                                             |
| Không lấy được embeddings                                  | Kiểm tra Ollama, `RAG_OLLAMA_BASE_URL`, model `bge-m3` và vector 1024 chiều.                                      |
| RAG trả `empty_index`                                        | Tạo bảng, kiểm tra model và chạy lại `python -m scripts.index_knowledge`.                                        |
| RAG trả `no_evidence`                                        | Kiểm tra tài liệu có nội dung cần hỏi và đã được nạp sau khi sửa.                                         |
| Cổng đã được sử dụng                                    | Dùng backend đang chạy hoặc đổi cổng và cập nhật URL công cụ n8n.                                            |

Các lệnh kiểm tra tại thư mục gốc:

```bash
docker compose -f compose.n8n.yaml ps
docker compose -f compose.n8n.yaml logs --tail=100 n8n
curl http://localhost:8001/health
```

Khi database kết nối được, `/health` trả `{"status":"ok","database":"connected"}`.

## Schema tham khảo

Các schema dưới đây được suy ra từ truy vấn trong code, dành cho database demo mới; đây chưa phải hệ thống migration. Chạy trong SQL editor hoặc `psql` đã kết nối vào `agentdb`. `IF NOT EXISTS` không thay đổi cấu trúc bảng đã tồn tại.

### Bảng nghiệp vụ

```sql
CREATE TABLE IF NOT EXISTS customers (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    price BIGINT NOT NULL CHECK (price >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0)
);

CREATE TABLE IF NOT EXISTS quotes (
    id BIGSERIAL PRIMARY KEY,
    customer_id BIGINT NOT NULL REFERENCES customers(id),
    product_id BIGINT NOT NULL REFERENCES products(id),
    request_key VARCHAR(128) NOT NULL UNIQUE,
    request_hash TEXT NOT NULL,
    snapshot JSONB NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('draft', 'pending_approval', 'approved', 'rejected')
    ),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at TIMESTAMPTZ,
    review_note TEXT
);
```

Dữ liệu minh họa cho database mới; mỗi lần chạy sẽ thêm bản ghi:

```sql
INSERT INTO customers (name)
VALUES ('Khách hàng demo') RETURNING id;

INSERT INTO products (name, price, stock)
VALUES ('Chuột văn phòng demo', 150000, 100) RETURNING id;
```

Dùng ID thực tế trả về để thử API.

### Bảng RAG

Extension pgvector cần được cài trên PostgreSQL trước khi chạy:

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS rag_chunks (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    section TEXT NOT NULL,
    chunk_no INTEGER NOT NULL,
    content TEXT NOT NULL,
    document_hash TEXT NOT NULL,
    embedding_model TEXT NOT NULL,
    chunker_version TEXT NOT NULL,
    embedding VECTOR(1024) NOT NULL,
    indexed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source, chunk_no)
);
```

## Lưu ý về Docker toàn bộ

`compose.yaml` hiện cần đồng bộ thêm với code trước khi dùng để chạy toàn hệ thống:

- Compose yêu cầu `POSTGRES_PASSWORD`; `.env` hiện có `DB_PASSWORD` nhưng chưa có biến này.
- Backend đọc `DB_*`, trong khi Compose đang thiết lập `DATABASE_URL`. `DB_HOST=::1` trong container backend không trỏ tới service `db`.
- `/chat` đọc `N8N_CHAT_URL`, còn Compose thiết lập `N8N_WEBHOOK_URL`. Khi backend cùng mạng Compose với n8n, địa chỉ cần dùng hostname `n8n` thay cho `localhost`.
- Database chưa có bước khởi tạo các bảng và cài extension vector.
- Dockerfile chỉ sao chép `app/`, chưa có `scripts/` và `data/knowledge/` phục vụ nạp tài liệu trong image.
- Backend trong Docker dùng cổng 8000, khác cổng 8001 của hướng dẫn chạy trên máy.

Vì các điểm trên, lệnh chạy nhanh sử dụng riêng `compose.n8n.yaml` cho n8n và chạy backend bằng Python trên máy.
