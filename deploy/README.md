# Scripts triển khai và makefile NexusRAG

Thư mục này chứa các cấu hình triển khai và script điều phối cho ứng dụng NexusRAG sử dụng Helm và Kubernetes.

Điểm truy cập chính để quản lý việc triển khai là tệp `Makefile`.

## Trước khi sử dụng

- **Docker:** Để build các container images và chạy các dịch vụ database cục bộ (PostgreSQL, ChromaDB).
- **Helm:** Để đóng gói và triển khai các tài nguyên Kubernetes.
- **Kubectl:** Đã được cấu hình để giao tiếp với cụm Kubernetes mục tiêu của bạn.
- **Containerd:** Nếu triển khai lên cluster Kubernetes local, images sẽ được import trực tiếp vào containerd.

## Triết lý cấu hình

- **Docker Compose** dùng cho môi trường **thử nghiệm / development** trên máy cá nhân (cấu hình nhẹ).
- **Kubernetes (Helm)** dùng cho môi trường **server thực tế** — `values.yaml` chính là cấu hình production với HPA và nhiều replicas cho tất cả các services.
- Không có tệp values tách riêng cho production. Mọi thay đổi cấu hình đều sửa trực tiếp trong `values.yaml`.

## Các biến cấu hình

Bạn có thể ghi đè các biến này khi chạy lệnh `make`. Ví dụ: `make deploy HOST_IP=192.168.1.100`

| Biến | Giá trị mặc định | Mô tả |
|---|---|---|
| `CHART_DIR` | `charts/nexusrag-stack` | Đường dẫn đến Helm chart. |
| `RELEASE` | `nexusrag` | Tên của bản phát hành (release) Helm. |
| `NAMESPACE` | `nexusrag-system` | Kubernetes namespace sẽ được triển khai vào. |
| `VALUES` | `$(CHART_DIR)/values.yaml` | Tệp values của Helm. |
| `ENV_FILE` | `../.env` | Đường dẫn đến tệp `.env` chứa các secret của ứng dụng. |
| `HOST_IP` | `10.170.100.221` | Địa chỉ IP của máy host (dùng để kết nối từ bên ngoài). |
| `REGISTRY` | *(Trống)* | URL của Container registry (chỉ bắt buộc cho lệnh `push-all`). |

---

## Các lệnh make

### Build & quản lý image

| Target | Mô tả |
|---|---|
| `build-backend` | Build Docker image cho backend API. |
| `build-frontend` | Build Docker image cho frontend UI. |
| `build-mcp` | Build Docker image cho MCP server. |
| `build-all` | Chạy toàn bộ các lệnh build một cách tuần tự. |
| `push-all` | Tag và push các images tới `REGISTRY` đã chỉ định. (Yêu cầu biến `REGISTRY`). |

### Tích hợp Kubernetes local (containerd)

Các lệnh này được thiết kế cho các cụm Kubernetes local, nơi bạn cần nạp các image vừa build trên máy trực tiếp vào container runtime thay vì phải qua bước push lên registry.

| Target | Mô tả |
|---|---|
| `import-backend` | Lưu backend image và import vào namespace `k8s.io` của containerd. |
| `import-frontend` | Lưu frontend image và import vào namespace `k8s.io` của containerd. |
| `import-mcp` | Lưu MCP server image và import vào namespace `k8s.io` của containerd. |
| `import-all` | Import toàn bộ 3 image đã build vào containerd. |

### Chuẩn bị Kubernetes

| Target | Mô tả |
|---|---|
| `namespace` | Tạo Kubernetes namespace mục tiêu (`nexusrag-system`). |
| `secrets` | Tạo Kubernetes secret trực tiếp từ biến môi trường `GOOGLE_AI_API_KEY`. |
| `secrets-from-env`| Tạo Kubernetes secret từ tệp `.env` cục bộ và tạo namespace. |

### Quản lý database (Docker Compose)

Database (Postgres, ChromaDB) chạy thông qua Docker Compose trực tiếp trên máy host.

| Target | Mô tả |
|---|---|
| `db-up` | Khởi động Postgres và ChromaDB chạy ngầm qua `docker-compose.services.yml`. |
| `db-down` | Dừng và xóa các dịch vụ database. |
| `db-status` | Hiển thị trạng thái các container database. |

### Lệnh Helm

| Target | Mô tả |
|---|---|
| `template` | Render các tệp template Helm ở local mà không áp dụng (apply) chúng. |
| `lint` | Chạy kiểm tra lỗi (linting) trên Helm chart. |
| `install` | Cài đặt Helm chart. |
| `upgrade` | Cập nhật (upgrade) bản phát hành Helm hiện tại. |
| `uninstall` | Gỡ cài đặt bản phát hành Helm `nexusrag`. |
| `status` | Kiểm tra trạng thái bản phát hành Helm. |

### Tiện ích

| Target | Mô tả |
|---|---|
| `pods` | Xem danh sách tất cả các pod trong namespace `nexusrag-system`. |
| `logs-backend` | Theo dõi (tail) logs 100 dòng mới nhất của pod backend. |
| `logs-frontend` | Theo dõi (tail) logs 100 dòng mới nhất của pod frontend. |

### Triển khai

| Target | Mô tả |
|---|---|
| `deploy` | Load secret từ `.env` và cài đặt qua Helm chart. Giả định image đã được build, import và DB đã bật. |
| `deploy-full` | **Triển khai toàn trình:** Build image → Import vào containerd → Bật DB → Deploy Helm. |
