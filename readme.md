# Business AI Agent

Ứng dụng trợ lý bán hàng với giao diện chat tiếng Việt, API FastAPI, cơ sở dữ liệu PostgreSQL và workflow AI trên n8n. Dự án hỗ trợ tra cứu khách hàng, sản phẩm, tồn kho, lập báo giá và phê duyệt chiết khấu. Phần RAG cung cấp API tìm kiếm trong tài liệu nội bộ bằng Ollama và pgvector.

Các tài liệu DemoTech trong `data/knowledge/` là dữ liệu giả lập để học và thử nghiệm.

## Chức năng

- Tra cứu khách hàng, sản phẩm và tồn kho từ database.
- Xem trước, tạo và kiểm tra trạng thái báo giá.
- Chiết khấu trên 5% chuyển sang `pending_approval`; từ 0% đến 5% tạo báo giá `draft`. API cho phép chiết khấu tối đa 20%.
- Quản lý duyệt hoặc từ chối báo giá đang chờ qua API riêng.
- Tạo báo giá có `Idempotency-Key` để tránh lưu trùng khi gửi lại cùng yêu cầu.
- Chat qua n8n; hiển thị thông tin báo giá khi kết quả công cụ được đối chiếu thành công với database.
- Tìm kiếm tài liệu `.md` và `.txt`, trả về nội dung, nguồn và điểm tương đồng.

Báo giá chưa giữ hàng và chưa bao gồm thuế. Giá, tồn kho và trạng thái báo giá được lấy qua API nghiệp vụ; tài liệu demo chỉ cung cấp thông tin giới thiệu và chính sách.

## Thành phần và luồng xử lý

```text
Trình duyệt → FastAPI /chat → n8n Chat Trigger → AI Agent
                                                  │
                                      Công cụ gọi API FastAPI
                                                  │
                                      PostgreSQL / API RAG
                                                         │
                                                Ollama embeddings
```

FastAPI chuyển tin nhắn sang n8n. Để chatbot sử dụng dữ liệu nghiệp vụ hoặc RAG, workflow n8n cần được cấu hình gọi các API tương ứng. Repository hiện chưa có file export workflow n8n.

```text
app/
  main.py                  API nghiệp vụ, chat và phục vụ giao diện
  database.py              Kết nối PostgreSQL bằng các biến DB_*
  schemas.py               Kiểm tra dữ liệu đầu vào
  chat_quote_metadata.py   Đối chiếu kết quả báo giá với database
  rag.py                   Chia tài liệu, embeddings và tìm kiếm RAG
  frondend/index.html      Giao diện chat; tên thư mục đúng như repository
data/knowledge/            Tài liệu demo cho RAG
scripts/
  setup_pgvector.py        Cài/bật pgvector cho PostgreSQL trên macOS
  index_knowledge.py       Nạp tài liệu vào database
  check_rag.py             Gọi thử API RAG tại cổng 8001
compose.n8n.yaml           Chạy riêng n8n bằng Docker
compose.yaml              Cấu hình Docker cho db, backend và n8n
Dockerfile                Image backend Python 3.12
requirements.txt          Thư viện Python
```

## Chạy lại khi đã cấu hình xong

Hướng dẫn này dùng **FastAPI trên máy + PostgreSQL trên máy + n8n trong Docker**. Cổng backend là **8001**, khớp với `scripts/check_rag.py`. PostgreSQL, các bảng dữ liệu và workflow n8n cần được chuẩn bị theo các mục bên dưới.

Mở Docker Desktop, chờ Docker khởi động xong, rồi chạy trong thư mục dự án:

```bash
cd /Users/admin/Documents/Workspace/Bussiness-agent
docker compose -f compose.n8n.yaml up -d
source .venv/bin/activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

Backend lắng nghe trên `0.0.0.0` để workflow n8n trong Docker có thể gọi lại API trên máy.

| Địa chỉ                   | Mục đích                         |
| ---------------------------- | ----------------------------------- |
| http://localhost:8001        | Giao diện chat                     |
| http://localhost:8001/docs   | Swagger UI, thử và xem schema API |
| http://localhost:8001/health | Kiểm tra kết nối PostgreSQL      |
| http://localhost:5678        | Giao diện quản trị n8n           |

Nếu đã có backend ở cổng 8000, có thể dùng `--port 8000` và thay các URL backend tương ứng. Riêng `scripts/check_rag.py` hiện gọi cố định cổng 8001.

## Chuẩn bị lần đầu

### 1. Yêu cầu môi trường

- Python 3.12 là phiên bản được khai báo trong Dockerfile.
- Docker Desktop và Docker Compose để chạy n8n.
- PostgreSQL đang chạy, có database và tài khoản truy cập. Script cài pgvector đi kèm yêu cầu PostgreSQL 15 trở lên trên macOS.
- Khi dùng RAG: Ollama đang chạy, model `bge-m3` và extension pgvector.
- Workflow n8n có Chat Trigger, Agent/Chain, model chat và credentials tương ứng. Model embedding của RAG không thay thế model chat của workflow.

### 2. Cài thư viện Python

Chạy tại thư mục gốc dự án. Nếu chưa có môi trường ảo:

```bash
python3 -m venv .venv
```

Kích hoạt và cài thư viện:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 3. Cấu hình `.env`

Nếu đã có `.env`, giữ các thông tin kết nối và khóa đang sử dụng. Với môi trường mới, tạo `.env` ở thư mục gốc theo mẫu sau và thay toàn bộ giá trị minh họa:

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

`::1:5433` là cấu hình database được ghi nhận trong môi trường hiện tại. Hãy thay host, cổng, tên database và tài khoản cho đúng PostgreSQL của bạn; code không tự tạo database.

| Biến                                                               | Ý nghĩa                                                                           |
| ------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Thông tin PostgreSQL mà backend thực sự sử dụng                               |
| `TOOL_API_KEY`                                                    | Khóa gọi API nghiệp vụ và RAG, truyền qua header `X-API-Key`                |
| `MANAGER_API_KEY`                                                 | Khóa quản lý; có quyền gọi API nghiệp vụ, RAG và duyệt báo giá          |
| `WEBHOOK_KEY`                                                     | Mật khẩu Basic Auth khi backend gọi Chat Trigger n8n                             |
| `N8N_CHAT_URL`                                                    | Production Chat URL lấy từ workflow n8n                                           |
| `RAG_OLLAMA_BASE_URL`                                             | Địa chỉ Ollama; mặc định `http://127.0.0.1:11434`                           |
| `RAG_EMBED_MODEL`                                                 | Model embedding; mặc định `bge-m3`, code yêu cầu vector 1024 chiều          |
| `RAG_MIN_SCORE`                                                   | Ngưỡng điểm lọc kết quả RAG; mặc định `0.5`, chấp nhận từ -1 đến 1 |

Có thể tạo giá trị khóa riêng bằng `python -c 'import secrets; print(secrets.token_urlsafe(32))'`. Các khóa thực tế không được đưa vào README. `.env` đã nằm trong `.gitignore`.

Khởi động lại backend sau khi sửa `.env`. Các biến đã được export trong terminal có thể ưu tiên hơn giá trị trong `.env` vì code gọi `load_dotenv()` với thiết lập mặc định.

### 4. Chuẩn bị PostgreSQL

Khởi động PostgreSQL bằng công cụ đã dùng để cài đặt trên máy. Ví dụ kiểm tra kết nối với cấu hình trên:

```bash
psql -h ::1 -p 5433 -U postgres -d agentdb -c 'SELECT 1;'
```

Nếu chưa có database, kết nối vào database `postgres` để tạo `agentdb` trước:

```bash
psql -h ::1 -p 5433 -U postgres -d postgres -c 'CREATE DATABASE agentdb;'
```

Repository chưa có migration hoặc script khởi tạo các bảng nghiệp vụ. Với database demo mới, dùng [schema tham khảo ở cuối tài liệu](#schema-tham-khảo-cho-database-demo-mới). Nếu đã có database, kiểm tra các bảng hiện có thay vì tạo lại:

```bash
psql -h ::1 -p 5433 -U postgres -d agentdb -c '\dt'
```

Các API bán hàng cần `customers`, `products`, `quotes`. RAG cần thêm `rag_chunks` và extension `vector`. Endpoint `/health` chỉ kiểm tra kết nối bằng `SELECT 1`, không xác nhận đầy đủ schema hoặc tình trạng n8n/Ollama.

### 5. Cấu hình n8n

Khởi động n8n bằng `docker compose -f compose.n8n.yaml up -d`, rồi mở http://localhost:5678. Dữ liệu n8n được lưu trong volume `n8n_data`.

Theo [tài liệu Chat Trigger của n8n](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-langchain.chattrigger/), cấu hình workflow để giao diện riêng gọi Chat URL:

1. Thêm **Chat Trigger**, cho phép truy cập chat và chọn **Embedded Chat**.
2. Chọn **Basic Auth**. Username phải là `business-agent`, password phải trùng `WEBHOOK_KEY` trong `.env`; username này đang được cố định trong backend.
3. Chọn **Response Mode → When Last Node Finishes** để khớp cách backend đọc phản hồi.
4. Nối Chat Trigger với AI Agent hoặc Chain, cấu hình model chat và credentials cần thiết.
5. Đảm bảo kết quả cuối có trường `output` hoặc `text` chứa câu trả lời dạng chuỗi.
6. Publish/Activate workflow, sao chép **Production Chat URL** vào `N8N_CHAT_URL`, rồi khởi động lại backend.

Backend gửi dữ liệu cho n8n theo dạng:

```json
{
  "action": "sendMessage",
  "sessionId": "<session UUID do giao diện tạo>",
  "chatInput": "Nội dung người dùng"
}
```

Khi cấu hình công cụ HTTP trong workflow, dùng địa chỉ backend trên máy Mac là `http://host.docker.internal:8001`, kèm header `X-API-Key` bằng `TOOL_API_KEY`. Trong container n8n, `localhost` trỏ tới chính container.

Để dùng chính sách và tài liệu nội bộ, thêm công cụ gọi `GET /knowledge/search` với query `q`. Việc thêm tài liệu vào thư mục chưa tự nối RAG vào Agent. Để giao diện hiện thẻ báo giá, phản hồi workflow cần chứa `intermediateSteps` với kết quả công cụ trong `observation`; backend sẽ kiểm tra lại báo giá trong database.

## Bật RAG và nạp tài liệu

Phần này dùng khi cần tra cứu tài liệu. API nghiệp vụ vẫn có thể dùng riêng nếu database bán hàng đã sẵn sàng.

### 1. Chuẩn bị Ollama

Mở ứng dụng Ollama; nếu chưa có dịch vụ chạy, khởi động ở terminal riêng:

```bash
ollama serve
```

Tải model và kiểm tra danh sách theo [hướng dẫn CLI Ollama](https://docs.ollama.com/cli):

```bash
ollama pull bge-m3
ollama ls
```

Giữ `RAG_EMBED_MODEL=bge-m3` cho schema 1024 chiều hiện tại.

### 2. Chuẩn bị pgvector và bảng RAG

Với PostgreSQL trên cùng máy Mac, script đi kèm có thể cài và bật pgvector:

```bash
python -m scripts.setup_pgvector
```

Script đọc kết nối từ `.env`, kiểm tra PostgreSQL 15+, dùng `pg_config` đúng phiên bản và tải pgvector tag `v1.0.0` khi cần. Bước biên dịch yêu cầu Command Line Tools, `git`, `make` và có thể hỏi mật khẩu `sudo` để ghi vào thư mục PostgreSQL. Script này bật extension nhưng **không tạo bảng `rag_chunks`**.

Nếu cài bằng phương thức khác, xem [hướng dẫn pgvector](https://github.com/pgvector/pgvector#installation). Sau khi extension đã được cài trên server, mở SQL editor/psql trong database `agentdb` và chạy:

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

Đây là schema tham khảo theo các truy vấn trong `app/rag.py`; `CREATE TABLE IF NOT EXISTS` không cập nhật cấu trúc bảng đã tồn tại.

### 3. Nạp và kiểm tra tài liệu

Đặt file `.md` hoặc `.txt` mã hóa UTF-8 trong `data/knowledge/`, mỗi file tối đa 2 MB, rồi chạy:

```bash
python -m scripts.index_knowledge
```

File không thay đổi sẽ được bỏ qua. Dùng `python -m scripts.index_knowledge --force` để tạo lại embeddings. Tùy chọn `--prune` xóa các đoạn đã lập chỉ mục của những tài liệu không còn trong thư mục nguồn.

Khi backend đang chạy ở cổng 8001, kiểm tra:

```bash
python -m scripts.check_rag
python -m scripts.check_rag "Phí vận chuyển được tính thế nào?"
```

Script tự đọc `TOOL_API_KEY` từ `.env`. Kết quả tìm kiếm có thể là `ok`, `empty_index` hoặc `no_evidence`; hai trạng thái sau lần lượt cho biết chưa nạp tài liệu cho model hiện tại hoặc không có đoạn đạt ngưỡng điểm.

## API chính và thử nghiệm

| Phương thức | Endpoint                            | Quyền / chức năng                                                                         |
| -------------- | ----------------------------------- | -------------------------------------------------------------------------------------------- |
| GET            | `/`                               | Giao diện chat, không yêu cầu API key                                                    |
| GET            | `/health`                         | Kiểm tra kết nối database, không yêu cầu API key                                       |
| POST           | `/chat`                           | Nhận `message`, `session_id`, `request_id`; không yêu cầu API key ở endpoint này |
| GET            | `/customers?q=...`                | Tool hoặc quản lý; tìm khách hàng theo tên                                            |
| GET            | `/products?q=...`                 | Tool hoặc quản lý; tìm sản phẩm theo tên                                              |
| GET            | `/inventory?product_id=1`         | Tool hoặc quản lý; thông tin sản phẩm và tồn kho                                     |
| POST           | `/quotes/preview`                 | Tool hoặc quản lý; tính báo giá, chưa lưu                                            |
| POST           | `/quotes`                         | Tool hoặc quản lý; lưu báo giá, cần header `Idempotency-Key`                        |
| GET            | `/quotes/status?quote_id=1`       | Tool hoặc quản lý; xem trạng thái báo giá                                             |
| POST           | `/quotes/{quote_id}/review`       | Chỉ quản lý; duyệt hoặc từ chối                                                       |
| GET            | `/knowledge/health`               | Tool hoặc quản lý; đếm tài liệu và đoạn đã nạp                                  |
| GET            | `/knowledge/search?q=...&top_k=4` | Tool hoặc quản lý; tìm kiếm, `top_k` từ 1 đến 5                                    |

Mở http://localhost:8001/docs, chọn **Authorize** và nhập khóa phù hợp để thử các API được bảo vệ. Chọn ID khách hàng và sản phẩm thực tế từ API tra cứu. Body xem trước/tạo báo giá:

```json
{
  "customer_id": 1,
  "product_id": 1,
  "quantity": 2,
  "discount_percent": "6.00"
}
```

Khi tạo báo giá, thêm header `Idempotency-Key`, ví dụ `demo-quote-0001` (8–128 ký tự). Giữ cùng khóa khi gửi lại cùng nội dung; dùng khóa mới cho yêu cầu mới. Dùng lại khóa với nội dung khác trả HTTP 409. `request_id` của `/chat` hiện không được chuyển sang n8n và không thay thế header này.

Để duyệt báo giá `pending_approval`, dùng `MANAGER_API_KEY` và gửi `{"decision":"approve","note":"Đồng ý chiết khấu"}` tới endpoint review. Giá trị từ chối là `reject`.
