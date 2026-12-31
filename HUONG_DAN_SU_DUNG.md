# Hướng dẫn sử dụng nhanh dự án bias-correction / bcflow

Tài liệu **Quick-Start Cookbook** cho `bcflow 0.6.0` (xem thay đổi chi tiết tại [CHANGELOG.md](CHANGELOG.md)). Các lệnh bên dưới chạy tại thư mục gốc `D:\Project\bias-correction` trên PowerShell; để tra cứu đặc tả đầy đủ từng phần, xem [cổng tài liệu người dùng](docs/user-guide/README.md).

## 1. Dự án gồm những gì?

`bcflow` là pipeline Python hiệu chỉnh sai số dữ liệu khí hậu/thủy văn dựa trên `xsdba` và 3 phương pháp native trong `bcflow.native` (tổng cộng **14 phương pháp**). Bạn khai báo dữ liệu, biến, phương pháp và thời kỳ bằng YAML hoặc JSON, rồi chạy qua CLI, Python API hoặc giao diện web Streamlit.

| Thành phần | Vị trí | Vai trò |
| --- | --- | --- |
| Lõi khoa học, Python API và CLI | `src/bcflow/` | Gói `bcflow` (lệnh CLI `bcflow`, `bcflow.service`, `bcflow.results`, `bcflow.evaluate`, `bcflow.native`) |
| Giao diện web Streamlit | `app/` | Ứng dụng cục bộ mở/sửa cấu hình, kiểm tra, chạy nền và xem QA/đánh giá ([app/README.md](app/README.md)) |
| Cấu hình mẫu | `configs/` | 6 tệp mẫu cho trạm, lưới, đa biến, hậu xử lý cực trị và CNRM + OBS.Vietnam |
| Bộ tài liệu người dùng | `docs/user-guide/` | Đặc tả chi tiết dữ liệu, CLI/NDJSON, Python API và ứng dụng web |
| Script tiện ích | `scripts/` | Sinh dữ liệu thử (`make_toy_data.py`), benchmark worker (`bench_workers.py`), lint tài liệu (`lint_harness.py`) |
| Kiểm thử | `tests/` | Bộ kiểm thử `pytest` cho backend, CLI, đọc kết quả và web app |
| Quy tắc đóng góp | [AGENTS.md](AGENTS.md), `docs/` | Quy tắc code và tài liệu điều phối AI harness cho nhà phát triển |

## 2. Cài đặt

Yêu cầu **Python >= 3.14** và **uv** có sẵn trong `PATH` ([pyproject.toml](pyproject.toml)).

```powershell
Set-Location D:\Project\bias-correction

# Trên Windows, dùng virtualenv riêng để không xung đột với .venv của WSL
$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'

# Cài lõi CLI + thư viện khoa học:
uv sync

# Hoặc cài kèm giao diện web Streamlit:
uv sync --extra web

# Tùy chọn: chỉ cần thêm nếu dùng phương pháp otc / dotc:
uv pip install POT
```

Biến `$env:UV_PROJECT_ENVIRONMENT` chỉ có hiệu lực trong phiên PowerShell hiện tại; hãy đặt lại khi mở cửa sổ PowerShell mới nếu muốn tiếp tục dùng `.venv-windows`. Kiểm tra nhanh sau cài đặt:

```powershell
uv run bcflow --version   # bcflow 0.6.0
uv run bcflow methods     # Liệt kê 14 phương pháp hiệu chỉnh
```

## 3. Chạy thử trong 5 phút với dữ liệu mẫu

Sinh bộ dữ liệu giả lập (trạm CSV + mô hình/lưới NetCDF) vào `data/toy/` trước khi chạy các cấu hình mẫu:

```powershell
# 1. Sinh dữ liệu toy vào data/toy/
uv run python scripts/make_toy_data.py

# 2. Chạy hiệu chỉnh theo trạm (YAML hoặc JSON)
uv run bcflow validate configs/example_toy.yaml
uv run bcflow run configs/example_toy.yaml
uv run bcflow run configs/example_toy.json

# 3. Chạy hiệu chỉnh theo lưới quan trắc (0,5 độ)
uv run bcflow validate configs/example_grid.yaml
uv run bcflow run configs/example_grid.yaml

# 4. Thử thêm cấu hình đa biến hoặc hậu xử lý cực trị
uv run bcflow run configs/example_multivariate_stations.yaml
uv run bcflow run configs/example_post_extreme_values.yaml
```

Cảnh báo `coverage:*:short_period` là bình thường vì bộ dữ liệu toy chỉ dài 21 năm (dưới chuẩn 30 năm của WMO). Từ `0.6.0`, mặc định `bcflow` ghi phẳng trực tiếp vào `outputs/` (`manifest.json`, `<biến>/<short_name>.csv` cho trạm hoặc `.nc` cho lưới, và `evaluation.csv`); đặt `output.layout: run_dir` nếu muốn tách từng lượt chạy vào `run_YYYYmmdd_HHMMSS/`.

## 4. Sử dụng giao diện web Streamlit

```powershell
uv sync --extra web
uv run --extra web python -m app.launch
```

Mở trình duyệt tại **http://localhost:8501** (đổi cổng bằng `--server.port=8502`). Launcher chạy headless và giữ nguyên thư mục làm việc ở gốc repo.

1. **Configure:** chọn mẫu hoặc nhập đường dẫn tệp YAML/JSON và bấm **Open config**. Chỉnh sửa trực tiếp trong bản nháp (không tự ghi đè file gốc).
2. **Validate config:** bấm kiểm tra; hệ thống mở **Run & monitor** để hiển thị lỗi/cảnh báo.
3. **Run correction:** chỉ bật khi SHA-256 JSON digest của bản nháp hiện tại khớp đúng lần validate đạt gần nhất.
4. **Run & monitor:** theo dõi tiến độ từng biến, block/cell, worker, QA, log và bấm **Request cancellation** nếu cần dừng an toàn.
5. **Results:** mở thư mục kết quả hoặc `manifest.json` để xem trạng thái biến, lọc QA, xem trước bảng đánh giá (tối đa 50.000 dòng) và biểu đồ (tối đa 100 điểm).

Đây là công cụ cá nhân chạy trên máy cục bộ (không upload dữ liệu qua trình duyệt, chỉ chạy 1 tác vụ nền tại một thời điểm trên toàn app). Xem hướng dẫn đầy đủ tại [docs/user-guide/web-app.md](docs/user-guide/web-app.md).

## 5. Chuẩn bị dữ liệu và cấu hình của bạn

Mỗi file cấu hình chọn **đúng một** nguồn tham chiếu (`stations:` **hoặc** `grid:`), kết hợp với `model.hist` (huấn luyện/đánh giá) và `model.sim` (chuỗi cần hiệu chỉnh).

- **Dữ liệu trạm (`stations:`):** theo bố cục `swat-preprocessing`:
  - `weather_stations.csv` gồm các cột `id,name,lat,lon` (tùy chọn `elev`).
  - `weather/<id>.csv` gồm cột `date` và các cột biến ở đơn vị chuẩn (`precip`: mm/ngày, `tmax`/`tmin`: °C, `wind`: m/s, `solar`: MJ/m²/ngày, `humidity`: `0–1`).
- **Dữ liệu lưới/mô hình (`grid:`, `model:`):** hỗ trợ NetCDF (`.nc`, `.nc4`, `.netcdf`) và Zarr (`.zarr`); hỗ trợ placeholder `{var}` trong `model.hist`/`model.sim` để mở bố cục mỗi biến một tệp kiểu CMIP6.

Kiểm tra nhanh tên biến, chiều, đơn vị và khoảng thời gian của file trước khi viết cấu hình:

```powershell
uv run bcflow inspect data/toy/model_hist_pr.nc
uv run bcflow inspect data/toy/obs_grid.nc
```

Ví dụ cấu hình trạm đặt trong `configs/my_stations.yaml`:

```yaml
stations:
  metadata: ../data/my_stations/weather_stations.csv
  data_dir: ../data/my_stations/weather
  file_pattern: "{id}.csv"

variables: [precip, tmax, tmin]

model:
  hist: ../data/my_model/historical_{var}.nc
  sim: ../data/my_model/ssp245_{var}.nc
  var_map: { precip: pr, tmax: tasmax, tmin: tasmin }

periods:
  calibration: ["1980", "2004"]   # không trùng với validation
  validation: ["2005", "2010"]
  min_coverage: 0.8

correction:
  tmax:
    method: quantile_delta_mapping
    group: month

output:
  path: ../outputs/my_stations
  # layout: flat                # mặc định (ghi đè tại chỗ); đặt run_dir để tạo run_YYYYmmdd_HHMMSS/
  # formats: [csv]              # bỏ trống: tự chọn [csv] cho trạm, [netcdf] cho lưới
  # artifacts: [evaluation]     # mặc định; dùng all, [], hoặc danh sách con trong 6 artifact phụ
```

**Lưu ý quan trọng:** mọi đường dẫn tương đối (`path`, `metadata`, `data_dir`, `hist`, `sim`) được phân giải theo **thư mục chứa tệp cấu hình**, không theo thư mục hiện hành khi gõ lệnh. Xem toàn bộ quy ước nâng cao (`custom_variables`, `targets:`, `post:`, `regrid`, lịch `noleap`/`360_day`, mã QA) tại [docs/user-guide/input-data-and-conventions.md](docs/user-guide/input-data-and-conventions.md).

## 6. Chạy dữ liệu thực tế CNRM + OBS.Vietnam

Cấu hình mẫu: [configs/cnrm_obs_vietnam.yaml](configs/cnrm_obs_vietnam.yaml). Kiểm tra sự có mặt của bộ dữ liệu thật trong `data/` trước khi chạy:

```text
data/
  OBS.Vietnam.1980-2014.nc
  GCMs/
    CNRM-ESM2-1_historical_r1i1p1f2_{pr,tasmax,tasmin}_gr.nc
    CNRM-ESM2-1_ssp245_r1i1p1f2_{pr,tasmax,tasmin}_gr.nc
```

Chạy kiểm tra và thực thi:

```powershell
uv run bcflow inspect data/OBS.Vietnam.1980-2014.nc
uv run bcflow validate configs/cnrm_obs_vietnam.yaml
uv run bcflow run configs/cnrm_obs_vietnam.yaml
```

Để thử nhanh một vùng nhỏ hoặc giới hạn bộ nhớ/CPU trên lưới lớn, chỉnh trong phần `grid:` của bản sao cấu hình:

```yaml
grid:
  region: { lat: [20.0, 21.5], lon: [105.0, 107.0] }
  block_size: 250       # mặc định 500; giảm nếu thiếu RAM
  workers: auto         # auto hoặc số nguyên >= 1 (1 = chạy tuần tự)
  memory_fraction: 0.6  # phần RAM khả dụng dùng ước lượng worker
```

Có thể đo tốc độ `workers: 1` so với `workers: auto` bằng `uv run python scripts/bench_workers.py configs/cnrm_obs_vietnam.yaml --variable tmax`.

## 7. Đọc kết quả, theo dõi/hủy và chế độ `--json`

Từ `0.6.0`, mặc định (`layout: flat`, `formats: null`, `artifacts: [evaluation]`) ghi gọn trực tiếp vào `output.path`:

```text
outputs/
  manifest.json        # schema_version: 1, artifacts, trạng thái & method từng biến
  <biến>/
    qdm.csv            # dữ liệu đã hiệu chỉnh (tên theo short_name; lưới dùng .nc; post: nối _)
    evaluation.csv     # 11 chỉ số (hoặc 16 chỉ số khi có wet_thresh như precip)
```

Khi cần đủ bộ chẩn đoán như `0.5.0`, đặt `layout: run_dir`, `formats: [netcdf, csv]` và `artifacts: all`:

```text
outputs/run_YYYYmmdd_HHMMSS/
  manifest.json
  config.json
  qa.json              # toàn bộ bản ghi QACheck (JSON chuẩn RFC 8259)
  <biến>/
    qdm.nc / qdm.csv
    adj.nc             # tham số đã huấn luyện (bỏ qua nếu adjust_only)
    evaluation.csv
    change_signal.csv
    hist_eval.nc / hist_eval.csv
```

- **Hủy hợp tác (`Ctrl+C` hoặc `--cancel-file PATH`):** nhấn `Ctrl+C` một lần sẽ dừng sau khi hoàn tất thao tác/batch hiện tại, **giữ và lưu các biến đã xong**, hủy các block dở của biến đang chạy và thoát với mã `130`. Nhấn `Ctrl+C` lần hai để dừng ngay lập tức (có thể làm file dở dang).
- **Mã thoát của `bcflow run`:** `0` (thành công), `1` (có biến lỗi), `2` (lỗi cấu hình/khởi chạy/lưu trữ lượt chạy), `130` (đã hủy). `validate` trả về `0` khi hợp lệ (kể cả có `warnings`) và `1` khi có lỗi.
- **Chế độ máy đọc (`--json`):** `bcflow run CONFIG --json` xuất từng sự kiện JSON trên mỗi dòng `stdout` (`allow_nan=False`, mọi giá trị `NaN`/`±Inf` trong `QACheck` ở NDJSON và `qa.json` đều được `sanitize_json()` chuyển thành `null` để các trình phân tích nghiêm ngặt và web app đọc an toàn; riêng dữ liệu khoa học trong `evaluation.csv` và NetCDF vẫn giữ nguyên `NaN`).

## 8. Xử lý sự cố thường gặp

| Hiện tượng | Cách kiểm tra / xử lý |
| --- | --- |
| Môi trường Python lỗi trên Windows | Chạy `$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'` trong PowerShell rồi `uv sync --extra web` |
| Cổng `8501` đã bị chiếm | Chạy `uv run --extra web python -m app.launch --server.port=8502` |
| Không tìm thấy file dữ liệu | Nhớ rằng đường dẫn tương đối tính từ thư mục chứa tệp config; kiểm tra `{var}` trong `model.hist`/`sim` |
| Lỗi đơn vị (như `var_unit` từ CDO) | Chạy `bcflow inspect` kiểm tra file rồi khai báo đơn vị thật trong `grid.units` hoặc `model.units` |
| Cảnh báo `calibration` và `validation` | Đặt hai khoảng thời gian tách biệt; không dùng trùng năm |
| Trạm/ô có cảnh báo `low coverage` | Hệ thống vẫn chạy bình thường, xem `qa.json` để đánh giá độ tin cậy |
| Thiếu RAM hoặc chậm trên lưới lớn | Thử `grid.region` nhỏ, giảm `grid.block_size`, đặt `workers: 1`, và bỏ `csv` khỏi `output.formats`. Hai mục đầu làm đổi lượng mưa của một số ngày, còn trung bình gần như giữ nguyên |
| Nút **Run correction** trên web bị mờ | Bấm **Validate config** lại cho đúng bản nháp mới sửa |
| Kết quả thiếu một biến | Kiểm tra `manifest.json` (`ok`/`failed`/`cancelled`/`skipped`) và `qa.json` |

## 9. Tài liệu đọc tiếp và kiểm thử phát triển

- [Cổng tài liệu người dùng (0.6.0)](docs/user-guide/README.md)
- [Quy ước dữ liệu và cấu hình](docs/user-guide/input-data-and-conventions.md)
- [Hướng dẫn CLI & NDJSON](docs/user-guide/cli.md)
- [Hướng dẫn Python API](docs/user-guide/python-api.md)
- [Hướng dẫn giao diện Web Streamlit](docs/user-guide/web-app.md) và [app/README.md](app/README.md)
- [README tổng quan (English)](README.md) và [quy tắc cộng tác viên](AGENTS.md)

Kiểm thử và lint toàn bộ repo khi phát triển:

```powershell
uv run --extra web python -m pytest -q -p no:cacheprovider
uvx ruff check src app tests scripts
uv run python -B scripts/lint_harness.py
```
