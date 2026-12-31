# Hướng dẫn sử dụng ứng dụng Web (Streamlit) của bcflow

Ứng dụng Web của **bcflow** là giao diện đồ họa cục bộ (*local-first*) xây dựng trên Streamlit, nằm tại thư mục [`app/`](../../app/README.md) ngang hàng với `src/bcflow/`. Ứng dụng giúp bạn mở và chỉnh sửa cấu hình, kiểm tra hợp lệ, chạy hiệu chỉnh ở tiến trình nền, theo dõi tiến độ trực tiếp và xem bảng/biểu đồ đánh giá mà không cần gõ lệnh CLI.

> **Tài liệu liên quan:** [Cổng tài liệu người dùng](README.md) | [Quick-Start](../../HUONG_DAN_SU_DUNG.md) | [Hướng dẫn CLI](cli.md) | [Python API](python-api.md) | [Kiến trúc & kiểm thử App (English)](../../app/README.md)

## 1. Cài đặt và Khởi chạy

### Yêu cầu và cài đặt

Ứng dụng yêu cầu **Python 3.14+** và phụ thuộc tùy chọn `web` (`streamlit>=1.67,<2`). Từ thư mục gốc của kho mã nguồn, chạy:

```sh
uv sync --extra web
```

> **Lưu ý trên Windows bản địa:** Sử dụng PowerShell và tạo môi trường Python Windows riêng, **không** dùng lại thư mục `.venv` Linux chép từ WSL:
>
> ```powershell
> $env:UV_PROJECT_ENVIRONMENT = '.venv-windows'
> uv sync --extra web
> ```

### Khởi chạy ứng dụng

Cách khuyến nghị là chạy qua launcher [`app/launch.py`](../../app/launch.py). Launcher này sử dụng đường dẫn tuyệt đối tới [`app/Home.py`](../../app/Home.py) và **giữ nguyên thư mục làm việc (`cwd`)** là thư mục dự án hiện tại để các đường dẫn tương đối hoạt động đúng:

```sh
uv run --extra web python -m app.launch
```

Launcher tự động truyền các cờ:

- `--server.address=127.0.0.1`
- `--server.headless=true` (không tự mở trình duyệt)
- `--browser.gatherUsageStats=false`

Sau khi khởi chạy, mở trình duyệt tại địa chỉ **`http://127.0.0.1:8501`** (hoặc `http://localhost:8501`).

Để đổi cổng (ví dụ `8502`), truyền thêm đối số của Streamlit:

```sh
uv run --extra web python -m app.launch --server.port=8502
```

Bạn cũng có thể khởi chạy trực tiếp bằng lệnh `streamlit`:

```sh
uv run --extra web streamlit run app/Home.py --server.address=127.0.0.1
```

> **Lưu ý đóng gói:** Giao diện Streamlit hiện chỉ chạy từ bản checkout mã nguồn (`app/` không được đóng gói trong wheel `bcflow`). Backend CLI và Python API vẫn hoạt động bình thường mà không cần cài `streamlit`.

## 2. Mô hình hoạt động và các giới hạn quan trọng

Trước khi sử dụng với dữ liệu thật, hãy nắm rõ 4 nguyên tắc thiết kế của ứng dụng:

1. **Ứng dụng localhost cá nhân, không tải dữ liệu lên trình duyệt:**
   - Ứng dụng **không** có tính năng upload tệp dữ liệu khoa học (`.nc`, `.zarr`, `.csv`) qua trình duyệt. Mọi đường dẫn bạn nhập vào đều trỏ trực tiếp tới hệ thống tệp trên máy đang chạy server Streamlit.
   - Ứng dụng không có lớp xác thực, phân quyền hay cô lập nhiều người dùng. **Không** bind ra mạng công cộng (`0.0.0.0`) hoặc mở cho người dùng/cấu hình không tin cậy.
2. **Khóa 1 tác vụ toàn ứng dụng (`JobManager`):**
   - Tất cả các tab trình duyệt và phiên kết nối tới cùng server Streamlit dùng chung một đối tượng `JobManager` duy nhất (lưu trong `@st.cache_resource(max_entries=1)`).
   - Tại một thời điểm chỉ cho phép **1 tác vụ backend hoạt động** (`validate`, `inspect` hoặc `run`). Mọi tác vụ đều chạy trong tiến trình con (`python -u -m bcflow <kind> <target> --json`) tách biệt khỏi luồng UI.
3. **Hành vi khi F5 / làm mới trình duyệt:**
   - Làm mới trình duyệt **không** dừng hoặc khởi động lại tác vụ backend đang chạy; bạn vẫn có thể mở trang **Run & monitor** để tiếp tục theo dõi.
   - Tuy nhiên, bản nháp cấu hình chưa lưu (`Configuration draft`) chỉ nằm trong `st.session_state` của phiên trình duyệt hiện tại và có thể bị mất khi tải lại trang.
4. **Hành vi khi tắt hoặc khởi động lại server Streamlit:**
   - Các tác vụ đang chạy sẽ **không** được nối lại (*reattach*) sau khi khởi động lại server, và lịch sử job trong bộ nhớ sẽ trống trở lại (các lượt chạy đã lưu trên đĩa vẫn mở lại được trong trang **Results**).
   - Khi server tắt, `JobManager.close()` gửi yêu cầu hủy hợp tác và chờ tối đa **2 giây** (`_CANCEL_GRACE = 2.0`), sau đó buộc dừng (`kill`) tiến trình con và các tiến trình cháu thuộc sở hữu của nó. Nếu kết quả đang chạy quan trọng, hãy chờ hoàn tất bình thường trước khi tắt server.

## 3. Trang 1 — Configure

Trang **Configure** ([`app/ui/configure.py`](../../app/ui/configure.py), [`app/services/config.py`](../../app/services/config.py)) là điểm bắt đầu để mở, chỉnh sửa, xác thực cấu hình và khởi chạy hiệu chỉnh.

### Mở cấu hình và bảo vệ bản nháp chưa lưu

- **Example configuration**: danh sách tự động các tệp `.yaml`, `.yml`, `.json` có sẵn trong thư mục `configs/` (cache 5 giây). Chọn một mẫu sẽ tự điền vào ô **Configuration path**.
- **Configuration path**: chấp nhận bất kỳ đường dẫn cục bộ nào (tương đối theo thư mục chạy server hoặc tuyệt đối) tới tệp UTF-8 định dạng `.yaml`, `.yml`, `.json` có dung lượng tối đa **2 MiB**.
- Nhấn **Open config** để nạp nội dung vào khung soạn thảo **Configuration draft** (tự chuẩn hóa ký tự xuống dòng sang LF).
- **Bảo vệ bản nháp chưa lưu**: nếu bạn đã sửa nội dung trong **Configuration draft** khác với bản vừa mở, nút **Open config** sẽ bị khóa để tránh mất công việc. Muốn mở tệp khác, hãy đánh dấu hộp kiểm **Discard my unsaved draft when opening another file**.
- **Phân giải đường dẫn**: mọi đường dẫn tương đối trong bản nháp luôn được phân giải theo `base_dir` — tức **thư mục chứa tệp cấu hình gốc vừa mở**, không theo thư mục `app/` hay thư mục tạm của job.

### Cơ chế Validation Gating theo SHA-256 JSON digest

Để đảm bảo bản cấu hình thực sự chạy khớp tuyệt đối với bản đã vượt qua kiểm tra backend, ứng dụng áp dụng cơ chế khóa theo băm SHA-256:

1. Mỗi lần bản nháp thay đổi, ứng dụng phân tích cú pháp YAML/JSON, phân giải đường dẫn theo `base_dir`, chuẩn hóa các đối tượng ngày YAML sang chuỗi ISO và tuần tự hóa thành JSON chuẩn tắc (sắp xếp khóa, không khoảng trắng thừa, từ chối `NaN`/`Infinity`) để tính **SHA-256 digest**.
2. Nhấn **Validate config** để chạy tác vụ `validate` ở tiến trình nền (ứng dụng tự chuyển sang trang **Run & monitor** để xem kết quả).
3. Quay lại **Configure**: nút **Run correction** chỉ được bật khi:
   - Có một tác vụ `validate` đã hoàn tất thành công (`status == "ok"` và `summary["valid"] == True`) với `config_digest` **trùng khớp chính xác** với bản nháp hiện tại, và
   - Không có tác vụ nền nào khác đang chạy.
4. Mọi chỉnh sửa làm thay đổi cấu trúc/giá trị trong bản nháp sẽ đổi SHA-256 digest và lập tức vô hiệu hóa trạng thái xác thực trước đó.

Khi bạn nhấn **Run correction**, bản cấu hình đã phân giải được chụp thành tệp `config.json` bất biến cho riêng job đó; các chỉnh sửa sau này trong trình soạn thảo không ảnh hưởng tới lượt chạy đang diễn ra.

### Resolved paths and save a copy

Mở mục **Resolved paths and save a copy** để kiểm tra toàn bộ cấu hình sau khi phân giải sang đường dẫn tuyệt đối:

- **Download resolved JSON**: tải về tệp `bcflow-config.json` (giới hạn kích thước tải xuống **8 MiB**).
- **Save copy**: lưu bản sao ra đĩa (mặc định `outputs/web-config.json`, hỗ trợ `.json`, `.yaml`, `.yml`) bằng cơ chế ghi nguyên tử:
  - **Không bao giờ tự động lưu đè** tệp gốc đang mở; nếu đường dẫn đích trùng với tệp nguồn sẽ bị từ chối.
  - Mặc định không ghi đè tệp đích đã tồn tại trừ khi bạn đánh dấu **Replace an existing copy**.
  - Tự động tạo thư mục cha nếu chưa tồn tại.
  - **Không giữ lại comment YAML**: bản sao luôn ở dạng chuẩn hóa (đường dẫn tuyệt đối, sắp xếp khóa, ngày ở dạng chuỗi ISO).

### Inspect an input dataset

Mở mục **Inspect an input dataset**, nhập đường dẫn tới tệp `.nc`, `.zarr`, `.csv` hoặc thư mục chứa các tệp `.csv` trạm (đường dẫn tương đối tính theo thư mục của tệp cấu hình đang mở), rồi nhấn **Inspect dataset**.

Lệnh kiểm tra chạy như một job nền (`inspect`) và chuyển sang **Run & monitor** để hiển thị JSON mô tả biến, kích thước, tọa độ và khoảng thời gian. Các lệnh không phải `run` (`validate` và `inspect`) có giới hạn thời gian chạy **120 giây** (`command_timeout = 120`).

### Available correction methods

Mở mục **Available correction methods** để tra cứu nhanh bảng **14 phương pháp** hiệu chỉnh đã đăng ký (đọc trực tiếp từ `bcflow.discovery.list_methods()`), gồm các cột:

- `Method`: tên khóa dùng trong `method:` của cấu hình.
- `Family`: `train + adjust`, `adjust only`, hoặc `post-step only (post:)`.
- `Variables`: `1 (univariate)` hoặc `2+ (targets:)`.
- `Projection`: `Yes` hoặc `In-sample only` (ví dụ `otc`).
- `Extra`: `Built-in` hoặc `Requires POT` (`pip install POT`).
- `Summary`: mô tả ngắn của thuật toán.

## 4. Trang 2 — Run & Monitor

Trang **Run & monitor** ([`app/ui/monitor.py`](../../app/ui/monitor.py), [`app/services/runner.py`](../../app/services/runner.py)) theo dõi tác vụ đang chạy và lịch sử các tác vụ gần đây.

### Polling trực tiếp và lịch sử tác vụ

- Khi có tác vụ đang hoạt động, giao diện tự động cập nhật mỗi **1 giây** thông qua fragment `@st.fragment(run_every=1)` mà không tải lại toàn bộ trang. Khi tác vụ kết thúc, trang tự làm mới một lần để hiển thị đầy đủ tóm tắt kết quả.
- Bộ nhớ tạm giữ tối đa **50 tác vụ** gần nhất (`_HISTORY_LIMIT = 50`); bạn có thể chuyển đổi qua lại bằng danh sách chọn **Job**.

### Thông tin hiển thị khi chạy

- **Chỉ số tổng quan**: `Elapsed` (thời gian chạy tính bằng giây) và `Exit code` — là **mã thoát thực tế của tiến trình con** (phân biệt với trạng thái job web như `error` khi giải mã JSON nghiêm ngặt thất bại): `—` khi đang chạy; `0` tiến trình con hoàn tất bình thường, `1` thất bại/không hợp lệ, `2` lỗi cấu hình/khởi chạy, lỗi `inspect` hoặc lỗi lưu trữ cấp lượt chạy; `130` cho cả hủy hợp tác lẫn hủy cưỡng bức của CLI đối với tác vụ `run` (còn tác vụ `validate`/`inspect` khi bị hủy sẽ hiển thị mã thoát thực tế của tiến trình con).
- **Trạng thái giai đoạn (`stage`)**: hiển thị biến đang xử lý và bước hiện tại.
- **Tài nguyên tính toán** (khi chạy lưới có thông tin worker): hiển thị số `Workers`, `CPU limit`, `RAM limit` và bộ nhớ ước tính mỗi tác vụ (`estimated task` tính bằng GiB).
- **Thanh tiến độ (`progress bar`)**:
  - Với dữ liệu lưới theo khối: hiển thị `completed_cells/total_cells` và `block_index/total_blocks`. Lưu ý đây là tỷ lệ hoàn tất số ô lưới, không phải ước lượng phần trăm tổng thời gian chạy; các batch song song cập nhật sau khi mỗi batch hoàn tất.
  - Với các bước có `total`/`completed`/`unit` khác: hiển thị tiến độ tương ứng.

### Hủy hợp tác (Request cancellation)

- Khi tác vụ đang chạy, nhấn **Request cancellation**:
  - Với tác vụ **`run`**: manager tạo tệp `cancel.request` trong thư mục job và chuyển trạng thái UI sang `cancelling`. Tiến trình backend kiểm tra tệp này ở ranh giới các giai đoạn/khối, giữ lại các biến đã hoàn tất, loại bỏ biến đang dở và trả về trạng thái `cancelled` (mã thoát `130`).
  - Với tác vụ **`validate` / `inspect`**: manager gửi tín hiệu dừng mềm (`terminate`) rồi buộc dừng (`kill`) sau 0,5 giây nếu chưa thoát; giao diện hiển thị mã thoát thực tế của tiến trình con thay vì `130`.
- Một tác vụ không bao giờ bị đánh dấu thành công chỉ vì tiến trình đã thoát: `JobManager` luôn đối chiếu bản tóm tắt JSON cuối cùng với mã thoát (`returncode`) tương ứng.
- **Chuẩn hóa JSON nghiêm ngặt (RFC 8259):** `JobManager` phân tích `stdout` của `bcflow run --json` bằng bộ giải mã JSON nghiêm ngặt (`allow_nan=False`). Đồng bộ với yêu cầu này, backend `bcflow` dùng `sanitize_json()` để chuyển mọi số thực không hữu hạn (`NaN`, `±Inf`) trong sự kiện `qa` và bản tổng kết `run_finished` thành JSON `null`, nên các lượt chạy có chỉ số `NaN` (ví dụ `annual_cycle_rmse` trên chuỗi ngắn hơn 1 năm) vẫn hoàn tất bình thường trên web app mà không bị đánh dấu nhầm là `error`.

### Log chẩn đoán, sự kiện và thư mục artifact của job

- **Diagnostic log** (expander, tự động mở khi có lỗi): hiển thị đầu ra `stderr` được giữ trong bộ đệm vòng tối đa **128 KiB** (`_LOG_LIMIT`).
- **Recent structured events** (expander): hiển thị **20 sự kiện JSON gần nhất** trích từ bộ đệm tối đa **500 sự kiện** (`_EVENT_LIMIT`). Mỗi dòng sự kiện JSON trên `stdout` bị giới hạn tối đa **8 MiB**.
- **Thư mục lưu vết job**: mỗi lần chạy tạo một thư mục riêng tại:

```text
<workspace>/outputs/.web-jobs/<job-id>/
  config.json       # Bản chụp cấu hình bất biến đã phân giải (cho validate/run)
  status.json       # Metadata trạng thái job (không chứa nội dung config hay log)
  stdout.log        # Luồng JSON/JSONL từ backend (giới hạn lưu đĩa 64 MiB)
  stderr.log        # Luồng log chẩn đoán (giới hạn lưu đĩa 64 MiB)
  cancel.request    # Chỉ xuất hiện khi người dùng yêu cầu hủy tác vụ run
```

> **Lưu ý quản lý dung lượng:** Thư mục `outputs/.web-jobs/` chứa đường dẫn cục bộ và log chẩn đoán trên máy của bạn; hãy dọn dẹp thủ công khi không còn cần thiết.

## 5. Trang 3 — Results

Trang **Results** ([`app/ui/results.py`](../../app/ui/results.py), [`app/services/results.py`](../../app/services/results.py)) là giao diện chỉ đọc để xem lại trạng thái, QA và đánh giá của mọi lượt chạy đã lưu trên đĩa.

### Duyệt thư mục kết quả và làm mới

- **Output folder**: mặc định lấy từ `output.path` của cấu hình đang mở trong trình soạn thảo (hoặc `<cwd>/outputs` nếu chưa mở cấu hình).
- Danh sách **Saved run** tự động liệt kê tối đa **30 tệp `manifest.json` mới nhất** phát hiện trong thư mục đó (chỉ quét 1 cấp: `manifest.json` và `run_*/manifest.json`, bỏ qua symlink và tệp hỏng), **cộng thêm** lượt chạy hoàn tất gần nhất từ lịch sử `JobManager` dùng chung nếu nó nằm ngoài danh sách quét được (tối đa **31 mục** hiển thị, trong đó `Latest completed run` được đưa lên đầu).
- Nếu muốn mở một lượt chạy ở vị trí khác, chọn **Enter a manifest path** và nhập đường dẫn tới tệp `manifest.json`.
- Nhấn **Refresh runs** để xóa toàn bộ cache danh sách lượt chạy, QA và bảng đánh giá (ngoài ra danh sách manifest cũng tự làm mới sau 5 giây; QA và evaluation tự vô hiệu hóa cache khi kích thước hoặc `mtime` của tệp thay đổi).

### Trạng thái lượt chạy và tải xuống JSON

- **Run status**: hiển thị trạng thái tổng thể (`ok`, `failed`, `cancelled`, `error`), thời điểm tạo (`created`), cảnh báo rõ ràng nếu lượt chạy bị hủy hoặc có lỗi, và bảng trạng thái từng biến (`ok`, `failed`, `cancelled`, `skipped`).
- **Download manifest JSON**: tải tệp `manifest.json` (giới hạn 8 MiB).

### Bảng Quality checks

Hiển thị trong một fragment độc lập (thao tác lọc không tải lại toàn trang). Khi `manifest.json` có `"qa": null` và `"qa"` không nằm trong `manifest["artifacts"]` (mặc định của `bcflow 0.6.0`), trang hiện thông báo `st.info` (`QA output was not requested for this run (output.artifacts).`) thay vì render bảng `Total checks: 0`:

- Các ô số liệu: `Total checks`, `Passed`, `Warnings`, `Failed`.
- Bộ lọc **QA status** (chọn nhiều trạng thái) và **QA variable** (lọc theo từng biến hoặc `All variables`).
- Bảng chi tiết gồm cột `Status`, `Variable`, `Check`, `Message`, `Context` và nút **Download QA JSON** (giới hạn 8 MiB).

### Bảng và biểu đồ Evaluation

Hiển thị trong một fragment độc lập khi lượt chạy có khai báo tệp `evaluation.csv` (nếu `"evaluation"` không nằm trong `manifest["artifacts"]`, trang hiện thông báo `Evaluation was not requested for this run (output.artifacts).`):

- Chọn lần lượt **Evaluation variable**, **Evaluation period** (nếu có cột `period`) và **Evaluation metric**.
- **Giới hạn 50.000 dòng CSV**: ứng dụng đọc tối đa **50.000 dòng** đầu tiên từ `evaluation.csv`. Nếu tệp lớn hơn, một cảnh báo màu vàng sẽ xuất hiện và các bộ lọc chỉ áp dụng trên 50.000 dòng này.
- **Xử lý giá trị không hữu hạn (`Inf`)**: các giá trị `+Inf`/`-Inf` được chuyển thành `NaN` (hiển thị là thiếu dữ liệu) trước khi vẽ bảng và biểu đồ.
- **Biểu đồ cột `Raw` vs `Corrected`**: vẽ tối đa **100 vị trí phân biệt (distinct) đầu tiên** (`station` hoặc cặp `lat, lon`) cho 1 giai đoạn và 1 chỉ số đang chọn; nếu một vị trí lặp lại, chỉ lấy dòng đầu tiên.

### Bảng và biểu đồ Change signal

Hiển thị trong một fragment độc lập khi `manifest.json` khai báo `change_signal` (tự động ẩn với các lượt chạy cũ không có trường này):

- Chọn **Change signal variable**, làm sạch `±Inf` qua `finite_values()` và xem bảng (`station`/`lat, lon`, `kind` cộng `+` hoặc nhân `*`, `raw`, `corrected`, `difference`), giới hạn tối đa **50.000 dòng**.
- Hiển thị biểu đồ cột `Raw` vs `Corrected` cho tối đa **100 vị trí** đầu tiên.

### Artifact paths an toàn

Mở mục **Artifact paths** để xem danh sách đường dẫn tuyệt đối trên máy cục bộ của mọi tệp đầu ra (`qa`, `config`, `scen`, `adj`, `evaluation`, `change_signal`, `hist_eval`). Mọi đường dẫn đều đi qua `bcflow.results.artifact_path()` nhằm chặn lỗ hổng path traversal (`..`) và symlink trỏ ra ngoài thư mục lượt chạy. Ứng dụng không mở trực tiếp hoặc cho tải các khối dữ liệu NetCDF lớn qua trình duyệt.

## 6. Xử lý sự cố thường gặp trên Web App

| Hiện tượng / Thông báo | Nguyên nhân thường gặp | Cách xử lý |
| :--- | :--- | :--- |
| `Install the web extra first: uv sync --extra web` | Chưa cài phụ thuộc tùy chọn `streamlit` trong môi trường hiện tại. | Chạy `uv sync --extra web` (trên Windows đặt `$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'` trước). |
| Nút **Run correction** bị mờ (không bấm được) | Bản nháp chưa qua **Validate config**, vừa chỉnh sửa sau khi validate (đổi SHA-256 digest), có lỗi cú pháp YAML/JSON, hoặc một job khác đang chạy. | Sửa lỗi cú pháp nếu có, nhấn **Validate config** lại, chờ hoàn tất thành công rồi quay lại **Configure**. |
| `A job is already active` | Một tab trình duyệt khác (hoặc chính tab hiện tại) đang chạy tác vụ `validate`, `inspect` hoặc `run`. | Mở trang **Run & monitor** để chờ tác vụ đó xong hoặc nhấn **Request cancellation**. |
| `Command timed out` ở `validate` hoặc `inspect` | Tác vụ kiểm tra vượt quá giới hạn **120 giây** (ví dụ thư mục trạm quá lớn hoặc ổ mạng chậm). | Kiểm tra tốc độ đĩa/mạng hoặc chạy trực tiếp `bcflow validate` / `bcflow inspect` qua CLI không giới hạn timeout. |
| `Choose a different destination; the source config is protected.` | Đường dẫn trong **Copy destination** trùng với tệp cấu hình nguồn đang mở. | Đổi sang đường dẫn khác (ví dụ `outputs/my-config.yaml`). |
| Không thấy lượt chạy mới trong trang **Results** | Thư mục `Output folder` trỏ sai nơi, cache 5 giây chưa hết, hoặc thư mục con không đặt tên dạng `run_*`. | Nhấn **Refresh runs**, kiểm tra lại `Output folder`, hoặc chọn **Enter a manifest path** để nhập trực tiếp đường dẫn tới `manifest.json`. |
| `Evaluation preview is limited to the first 50,000 rows.` | Tệp `evaluation.csv` của bài toán lưới có nhiều hơn 50.000 dòng. | Đây là giới hạn bảo vệ trình duyệt; để phân tích toàn bộ bảng, hãy đọc trực tiếp tệp CSV bằng `pandas` hoặc `bcflow.results.read_evaluation(..., max_rows=...)`. |
| Cảnh báo `... download exceeds the 8 MiB limit.` | Tệp JSON (`config`, `manifest` hoặc `qa`) vượt quá giới hạn tải xuống 8 MiB của UI. | Mở trực tiếp tệp trên máy cục bộ theo đường dẫn hiển thị ở mục **Artifact paths** hoặc **Job artifacts**. |
