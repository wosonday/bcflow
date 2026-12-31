# Hướng dẫn sử dụng giao diện dòng lệnh (CLI) `bcflow`

Tài liệu này mô tả đầy đủ cách cài đặt, gọi lệnh, các tùy chọn đầu ra dạng văn bản và JSON/NDJSON nghiêm ngặt, cơ chế hủy an toàn, tối ưu tài nguyên CPU/RAM cho dữ liệu lưới và cấu trúc thư mục kết quả của **bcflow 0.6.0**.

> **Tài liệu liên quan:** [Cổng tài liệu người dùng](README.md) | [Quy ước dữ liệu và cấu hình](input-data-and-conventions.md) | [Python API](python-api.md) | [Ứng dụng Web](web-app.md) | [Quick-Start](../../HUONG_DAN_SU_DUNG.md)

## 1. Cài đặt và cách gọi

`bcflow` yêu cầu **Python >= 3.14** và quản lý môi trường bằng `uv` (`pyproject.toml`):

```bash
# Cài đặt lõi CLI và thư viện Python
uv sync

# Cài đặt kèm giao diện web Streamlit (optional extra "web")
uv sync --extra web

# Phương pháp optimal transport (otc / dotc) cần gói POT. `uv sync` đã cài sẵn gói này
# cùng nhóm dev mặc định; chỉ cần lệnh dưới đây nếu cài bằng `uv sync --no-dev`
uv pip install POT
```

Lưu ý trên Windows: nếu dự án dùng môi trường riêng `.venv-windows` (tránh xung đột với `.venv` của WSL/Linux), kích hoạt hoặc chỉ định môi trường trước khi gọi lệnh:

```powershell
# PowerShell: chạy qua uv với môi trường .venv-windows
$env:UV_PROJECT_ENVIRONMENT = ".venv-windows"
uv sync
uv run bcflow --version

# Hoặc gọi trực tiếp module Python trong môi trường ảo
.venv-windows\Scripts\python.exe -m bcflow --version
```

Hai cách gọi tương đương nhau trên mọi hệ điều hành (`src/bcflow/__main__.py` và entry point `bcflow = "bcflow.cli:main"`):

- `uv run bcflow <COMMAND> [OPTIONS]`
- `python -m bcflow <COMMAND> [OPTIONS]` (hữu ích khi gọi từ ứng dụng web hoặc script chỉ định sẵn đường dẫn Python venv).

## 2. Chi tiết các lệnh CLI và `--version`

`bcflow` cung cấp cờ `--version` và 5 lệnh con (`src/bcflow/cli.py`): `methods`, `schema`, `inspect`, `validate`, `run`.

### 2.1. `bcflow --version`

In phiên bản `bcflow` hiện đang cài đặt rồi thoát với mã `0`:

```bash
uv run bcflow --version   # In: bcflow 0.6.0
```

### 2.2. `bcflow methods [--json]`

Liệt kê toàn bộ **14 phương pháp** hiệu chỉnh sai số đã đăng ký trong `METHOD_CATALOG` (`src/bcflow/discovery.py`).

- Không có `--json`: in danh sách dạng bảng gọn `<name> <summary>`.
- Có `--json`: in một mảng JSON trên `stdout`, mỗi phần tử gồm đủ **10 trường**:

| Trường JSON | Kiểu | Ý nghĩa |
| :--- | :--- | :--- |
| `name` | `string` | Tên khóa dùng trong `correction.<var>.method`, `targets[].method` hoặc `post[].method` (cho `extreme_values`) |
| `short_name` | `string` | Tên ngắn dùng làm tiền tố tệp đầu ra (ví dụ `qdm`, `dqm`, `eqm`, `ev`; `post:` nối bằng `_`) |
| `class` | `string` | Tên lớp Python thực thi (từ `xsdba.adjustment` hoặc `bcflow.native`) |
| `summary` | `string` | Mô tả ngắn của thuật toán |
| `family` | `string` | Họ thực thi: `"train_adjust"`, `"adjust_only"` hoặc `"post"` |
| `min_vars` | `integer` | Số biến tối thiểu (`1` cho đơn biến, `2` cho đa biến) |
| `supports_projection` | `boolean` | Có hỗ trợ chiếu sang chuỗi tương lai `sim` hay không (`false` chỉ với `otc`) |
| `native_adapt_freq` | `boolean` | Có hỗ trợ `adapt_freq_thresh` nội sinh hay không (`train_params.adapt_freq_thresh` cho EQM/DQM/QDM; `adjust_params.adapt_freq_thresh` cho `dotc` và `otc`) |
| `uses_quantiles` | `boolean` | Có dùng phân vị hay không (quyết định áp dụng `jitter_under_thresh` và tham số phân vị mặc định) |
| `extra` | `string \| null` | Gói phụ thuộc tùy chọn cần cài thêm (`"POT"` cho `otc`/`dotc`, `null` cho các phương pháp còn lại) |

Danh sách đầy đủ 14 phương pháp:

| `name` | `class` | `family` | `min_vars` | `supports_projection` | `native_adapt_freq` | `uses_quantiles` | `extra` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `empirical_quantile_mapping` | `EmpiricalQuantileMapping` | `train_adjust` | `1` | `true` | `true` | `true` | `null` |
| `detrended_quantile_mapping` | `DetrendedQuantileMapping` | `train_adjust` | `1` | `true` | `true` | `true` | `null` |
| `quantile_delta_mapping` | `QuantileDeltaMapping` | `train_adjust` | `1` | `true` | `true` | `true` | `null` |
| `scaling` | `Scaling` | `train_adjust` | `1` | `true` | `false` | `false` | `null` |
| `loci` | `LOCI` | `train_adjust` | `1` | `true` | `false` | `false` | `null` |
| `extreme_values` | `ExtremeValues` | `post` | `1` | `true` | `false` | `true` | `null` |
| `variance_scaling` | `VarianceScaling` | `train_adjust` | `1` | `true` | `false` | `false` | `null` |
| `parametric_quantile_mapping` | `ParametricQuantileMapping` | `train_adjust` | `1` | `true` | `false` | `true` | `null` |
| `power_transformation` | `PowerTransformation` | `train_adjust` | `1` | `true` | `false` | `false` | `null` |
| `principal_components` | `PrincipalComponents` | `train_adjust` | `2` | `true` | `false` | `false` | `null` |
| `mbcn` | `MBCn` | `train_adjust` | `2` | `true` | `false` | `false` | `null` |
| `npdf_transform` | `NpdfTransform` | `adjust_only` | `2` | `true` | `false` | `false` | `null` |
| `otc` | `OTC` | `adjust_only` | `2` | `false` | `true` | `false` | `"POT"` |
| `dotc` | `DynamicalOTC` | `adjust_only` | `2` | `true` | `true` | `false` | `"POT"` |

### 2.3. `bcflow schema`

In ra JSON Schema đầy đủ của `PipelineConfig` (định dạng đẹp `indent=2`) để phục vụ kiểm tra cấu hình hoặc tự sinh biểu mẫu trên giao diện:

```bash
uv run bcflow schema
```

Mã thoát: `0`.

### 2.4. `bcflow inspect PATH [--json]`

Mô tả nhanh một tệp dữ liệu hoặc thư mục trạm để hỗ trợ điền đúng `var_map`, `units`, `lat_name`/`lon_name`/`time_name` (`src/bcflow/service.py`):

```bash
# Sinh bộ dữ liệu thử vào data/toy/ trước khi chạy các lệnh minh họa bên dưới
uv run python scripts/make_toy_data.py

uv run bcflow inspect data/toy/obs_grid.nc
uv run bcflow inspect data/toy/weather --json
```

Hỗ trợ 3 loại đầu vào (`kind`):

1. **`raster`** (`.nc`, `.nc4`, `.netcdf`, `.zarr` hoặc thư mục chứa `.zgroup`/`zarr.json`): trả về `format` (`"netcdf"` hoặc `"zarr"`), danh sách `variables` (`name`, `dims`, `shape`, `units`, `long_name`), `coords` (`dims`, `size`) và `time` (`start`, `end`, `n`, `calendar`; `null` nếu tệp không có trục `time` chứa ngày).
2. **`table`** (`.csv`): trả về `columns`, `n_rows`, và `time` (nếu có cột `date` hoặc `time`, `calendar: "standard"`; trả về `null` nếu không có cột này hoặc cột không có giá trị thời gian hợp lệ nào phân tích được).
3. **`station_folder`** (thư mục trạm): trả về `n_files`, danh sách `stations` (tên tệp `*.csv` không gồm phần mở rộng) và `sample` (kết quả inspect của tệp đầu tiên). Một thư mục trống (hoặc không có tệp `.csv` nào) vẫn được chấp nhận và trả về `kind: "station_folder"`, `n_files: 0`, `stations: []`, `sample: null`.

Mã thoát:

- `0`: đọc và mô tả thành công.
- `2`: đường dẫn không tồn tại, không đọc được hoặc định dạng không hỗ trợ (`--json` in `{"error": "..."}` ra `stdout`; chế độ thường in `[FAIL] ...` ra `stderr`).

### 2.5. `bcflow validate CONFIG [--json]`

Kiểm tra toàn diện tệp cấu hình YAML/JSON **mà không chạy hiệu chỉnh**, gom toàn bộ lỗi trong một lần chạy (`service.validate_config_file()`):

```bash
# Đảm bảo đã chạy `uv run python scripts/make_toy_data.py` trước khi dùng các cấu hình toy
uv run bcflow validate configs/example_multivariate_stations.yaml --json

# Cấu hình thực tế (cần bộ dữ liệu OBS.Vietnam và GCM riêng, xem HUONG_DAN_SU_DUNG.md)
uv run bcflow validate configs/cnrm_obs_vietnam.yaml
```

Các tầng kiểm tra theo thứ tự:

1. **Đọc tệp cấu hình** (`load_config_file`): kiểm tra tệp tồn tại và đọc được, phần mở rộng `.yaml`/`.yml`/`.json`, mã hóa UTF-8, cú pháp hợp lệ, cấu trúc gốc là mapping và phân giải các đường dẫn tương đối.
2. **Kiểm tra lược đồ Pydantic** (`load_config`): kiểm tra kiểu dữ liệu, khóa thừa (`extra="forbid"`), `stations` XOR `grid`, `periods`, `custom_variables`, `targets`, `mbcn` với `group: none`, v.v.; từ chối giá trị mà `config.json` không lưu được (`.nan`, `.inf`, ngày dùng làm khóa) và nêu rõ vị trí.
3. **Kiểm tra ngữ nghĩa** (`_semantic_errors`):
   - Phương pháp đã đăng ký, đúng họ (`post` chỉ dùng trong `post:`, `adjust_only` không nhận `train_params`), đủ số biến `min_vars`, hỗ trợ `projection` khi dùng `targets:`, và gói tùy chọn (`POT`) đã cài đặt.
   - Tên tham số trong `train_params`/`adjust_params` thuộc phương pháp, `nquantiles` hợp lệ, đơn vị viết trong cấu hình và mọi ngưỡng đổi được sang đơn vị của biến, không thiếu ngưỡng bắt buộc của `loci` và `extreme_values`.
   - Tồn tại tệp `stations.metadata`/`stations.data_dir` (và có ít nhất 1 tệp khớp `file_pattern`), hoặc tệp `grid.path` (mở được từng biến đã chọn trong `variables` trên lưới tham chiếu và đơn vị hợp lệ với Pint; các mục dư trong `grid.var_map` không nằm trong `variables` vẫn được phép).
   - Tồn tại toàn bộ tệp `model.hist` và `model.sim` sau khi thay `{var}`; tệp NetCDF đầu vào và `output.path` có đường dẫn mà thư viện NetCDF trên máy mở được.
4. **Kiểm tra dữ liệu** (`_data_checks`, chỉ chạy khi không có lỗi ở 3 tầng trên): cảnh báo các trường `correction:` mất tác dụng vì `targets:`. Nếu nguồn là `stations:`, nạp từng biến trạm và chạy `check_coverage()` để báo sớm ngày sai, dòng thiếu ngày, ô không phải số, trạm thiếu tệp/cột, giá trị `-99`, độ phủ `< min_coverage`, hoặc kỳ hiệu chỉnh `< 30` năm (không mở tệp mô hình nên chạy rất nhanh).

Cấu trúc JSON trả về khi dùng `--json`:

```json
{
  "valid": true,
  "variables": ["precip", "tmax"],
  "errors": [],
  "warnings": [
    {
      "variable": "precip",
      "loc": ["periods", "calibration"],
      "name": "coverage:precip:short_period",
      "message": "...",
      "context": {"variable": "precip", "years": 13.0, "recommended": 30}
    }
  ]
}
```

Khi `"valid": false`, mỗi phần tử trong `"errors"` có dạng `{"variable": "precip", "loc": ["model", "hist"], "message": "..."}` (với `"variable"` là `null` cho lỗi cấp cấu hình).

Mã thoát:

- `0`: cấu hình hợp lệ (`valid: true`, vẫn được phép có `warnings`).
- `1`: cấu hình có ít nhất một lỗi (`valid: false`).

### 2.6. `bcflow run CONFIG [--json] [--cancel-file PATH]`

Chạy toàn bộ pipeline hiệu chỉnh, đánh giá và ghi tệp kết quả ra đĩa:

```bash
# Đảm bảo đã chạy `uv run python scripts/make_toy_data.py` trước khi chạy cấu hình toy
uv run bcflow run configs/example_grid.yaml --json

# Cấu hình thực tế (cần bộ dữ liệu OBS.Vietnam và GCM riêng)
uv run bcflow run configs/cnrm_obs_vietnam.yaml
uv run bcflow run configs/cnrm_obs_vietnam.yaml --cancel-file /tmp/bcflow.cancel
```

#### Chế độ hiển thị đầu ra

- **Terminal tương tác (`stderr.isatty()` = `True`, không có `--json`)**: hiển thị thanh tiến độ `tqdm` động trên `stderr` cho giai đoạn `scanning_reference` và tiến độ theo ô/block (`block_index` / `total_cells`), kèm nhãn `worker_selection` ở postfix; báo cáo QA và tổng kết từng biến in ra `stdout` khi xong.
- **Không phải TTY (redirect log / CI, không có `--json`)**: in từng dòng tiến độ thuần dạng `[<elapsed>s] <message>` ra `stderr` (không dùng thanh `tqdm`); báo cáo tổng kết in ra `stdout`.
- **Chế độ máy đọc (`--json`)**: `stdout` **chỉ** chứa các dòng đối tượng JSON thuần ASCII tuân thủ RFC 8259 (`allow_nan=False`, mỗi dòng 1 đối tượng, flush ngay lập tức); mọi cảnh báo thư viện hoặc traceback đi ra `stderr`. Trước khi tuần tự hóa, `bcflow.progress.sanitize_json()` chuyển mọi số thực không hữu hạn (`NaN`/`±Inf`) trong các sự kiện `qa` và bản tổng kết `run_finished` thành JSON `null`, bảo đảm các chỉ số có `NaN` (ví dụ `annual_cycle_rmse` trên chuỗi ngắn hơn 1 năm) vẫn được trình phân tích JSON nghiêm ngặt và ứng dụng web đọc bình thường.

#### Cơ chế hủy an toàn (Ctrl+C và `--cancel-file`)

- **Nhấn `Ctrl+C` lần 1**: bật cờ hủy hợp tác (`control.request_cancel()`). Pipeline đợi hoàn tất thao tác hiện tại ở ranh giới stage/batch, **loại bỏ kết quả dở dang** của biến/target đang chạy, đánh dấu các biến chưa chạy là `skipped`, và **lưu toàn bộ các biến đã hoàn thành** vào thư mục chạy kèm `manifest.json` (`status: "cancelled"`).
- **Nhấn `Ctrl+C` lần 2**: kích hoạt `_ForcedCancellation`, dừng ngay lập tức (kể cả chấm dứt cưỡng bức các worker process). Tệp đầu ra có thể chưa đầy đủ; ở chế độ `--json` vẫn phát sự kiện `run_finished` với `"forced": true` và `"exit_code": 130`.
- **`--cancel-file PATH`**: phương án hủy di động cho GUI hoặc tiến trình cha (đặc biệt trên Windows nơi tiến trình cha không thể gửi `SIGINT` tin cậy sang tiến trình con). Ngay khi tệp `PATH` xuất hiện trên đĩa, `RunControl.check_cancelled()` kích hoạt hủy hợp tác giống như `Ctrl+C` lần 1.

#### Bảng mã thoát của `bcflow run`

| Exit code | `status` | Ý nghĩa |
| :--- | :--- | :--- |
| `0` | `"ok"` | Chạy xong, không có `QACheck` nào ở trạng thái `fail` (cho phép `warn`) |
| `1` | `"failed"` | Pipeline đã qua bước đọc/xác thực lược đồ cấu hình và bắt đầu chạy, nhưng có ít nhất một biến/target bị `fail` (ví dụ lỗi tương thích phương pháp, thiếu tệp mô hình khi mở lúc chạy target, hoặc lỗi ghi tệp của biến) |
| `2` | `"error"` | Không chạy được: tệp cấu hình thiếu, không có quyền đọc, sai mã hóa, sai cú pháp hoặc sai lược đồ; `output.path` có dấu mà thư viện NetCDF không ghi được; hoặc `OSError` lưu trữ cấp lượt chạy (ví dụ không tạo được thư mục `output.path`). Ở chế độ `--json`, dòng `run_finished` vẫn được in với `error` nêu lý do |
| `130` | `"cancelled"` | Bị hủy bởi người dùng (`Ctrl+C` hoặc `--cancel-file`) |

## 3. Đặc tả luồng sự kiện NDJSON (`run --json`)

Trong chế độ `bcflow run CONFIG --json`, mọi sự kiện phát qua `RunControl.emit()` đều tự động gắn trường `"elapsed_seconds"` (số giây làm tròn 2 chữ số thập phân kể từ khi bắt đầu chạy), ngoại trừ dòng kết thúc `run_finished` được CLI in trực tiếp từ bản tổng kết.

### 3.1. Các loại sự kiện (`event`)

| `event` | Thời điểm phát | Các trường chính |
| :--- | :--- | :--- |
| `run_started` | Ngay khi bắt đầu pipeline | `elapsed_seconds`, `variables` (`list[str]`) |
| `variable_started` | Trước khi bắt đầu mỗi biến | `elapsed_seconds`, `variable`, `index` (1-based), `total` |
| `progress` | Trong quá trình nạp, quét, trích xuất, regrid, chọn worker, tính toán và ghi tệp | `elapsed_seconds`, `variable`, `stage`, cộng thêm các trường ngữ cảnh theo `stage` |
| `qa` | Sau mỗi target (và sau bước ghi tệp nếu có lỗi ghi) cho từng `QACheck` mới | `elapsed_seconds`, `variable`, `check` (`{name, status, message, context}`) |
| `variable_finished` | Khi kết thúc một biến | `elapsed_seconds`, `variable`, `status` (`"ok"`, `"failed"`, `"cancelled"`) |
| `run_cancelled` | Khi phát hiện hủy giữa chừng | `elapsed_seconds`, `variable` (`str \| null`), `message` |
| `run_finished` | Dòng cuối cùng của luồng NDJSON | `status`, `exit_code`, `error`, `run_dir`, `manifest`, `variables`, `counts` (`{pass, warn, fail}`), `qa` (thêm `forced: true` nếu hủy cưỡng bức) |

### 3.2. Chi tiết các `stage` của sự kiện `progress`

| `stage` | Phạm vi | Các trường bổ sung |
| :--- | :--- | :--- |
| `loading_reference` | Trạm và lưới | Không |
| `scanning_reference` | Lưới | `completed`, `total`, `unit` (`"time steps"`) |
| `reading_reference` | Lưới | `completed`, `total`, `unit` (`"time steps"`) |
| `loading_model` | Trạm và lưới | `source` (`"hist"` hoặc `"sim"`) |
| `extracting` | Trạm (`source`: `"hist"`/`"sim"`) và lưới (`source`: `"reference"`) | `source` (và `block_index`, `total_blocks`, `completed_cells`, `total_cells`, `block_cells` nếu là lưới) |
| `worker_selection` | Lưới (đầu mỗi batch) | `workers`, `cpu_limit`, `memory_limit`, `available_bytes`, `budget_bytes`, `estimated_task_bytes`, `over_budget` |
| `block_started` | Lưới | `block_index`, `total_blocks`, `completed_cells`, `total_cells`, `block_cells` |
| `regridding` | Lưới | `source` (`"hist"` hoặc `"sim"`) + ngữ cảnh block |
| `preparing` | Trạm (target một biến) và lưới (1 worker) | Ngữ cảnh block (nếu là lưới) |
| `training` | Trạm và lưới (1 worker) | Ngữ cảnh block (nếu là lưới) |
| `adjustment` | Trạm và lưới (1 worker) | Ngữ cảnh block (nếu là lưới) |
| `evaluation` | Trạm và lưới (1 worker) | Ngữ cảnh block (nếu là lưới) |
| `training_and_adjusting` | Lưới (khi `workers > 1`) | Ngữ cảnh block của block cuối trong batch + `active_blocks` |
| `block_finished` | Lưới | Ngữ cảnh block (với `completed_cells` đã cập nhật) |
| `combining` | Trạm và lưới | Không |
| `writing` | Khi `write_run()` ghi tệp từng biến | Không |

Ví dụ sự kiện `worker_selection`:

```json
{"elapsed_seconds": 4.12, "event": "progress", "variable": "tmax", "stage": "worker_selection", "workers": 3, "cpu_limit": 7, "memory_limit": 4, "available_bytes": 12884901888, "budget_bytes": 7730941132, "estimated_task_bytes": 1610612736, "over_budget": false}
```

## 4. Tối ưu CPU và RAM cho dữ liệu lưới

Khi chạy với nguồn tham chiếu `grid:`, `bcflow` chia các ô có dữ liệu thành các khối không gian kích thước `grid.block_size` và lập lịch song song từng batch theo ngân sách CPU/RAM (`src/bcflow/resources.py`).

### 4.1. Ba tham số điều khiển trong khối `grid:`

- **`grid.block_size`** (mặc định `500`, `>= 1`): số ô lưới được hiệu chỉnh trong mỗi khối. Giảm `block_size` (ví dụ `100`–`250`) giúp giảm đỉnh RAM của mỗi worker; tăng `block_size` giúp giảm chi phí điều phối nếu RAM dồi dào. Đổi `block_size` cũng đổi lượng mưa của một số ngày; xem mục 7.4 trong [input-data-and-conventions.md](input-data-and-conventions.md).
- **`grid.workers`** (mặc định `"auto"`, hoặc số nguyên `>= 1`): số tiến trình worker tối đa.
- **`grid.memory_fraction`** (mặc định `0.6`, trong `(0, 1]`): tỷ lệ RAM trống hiện có (có xét cả giới hạn cgroup v1/v2 trên Linux nếu chạy trong container) được phép phân bổ cho các worker.

### 4.2. Cách `resources.py` ước lượng và chọn số worker

Trước mỗi batch, `select_workers()` tính:

- `cpu_limit = max(1, dask.system.cpu_count() - 1)` (dành 1 CPU cho tiến trình cha và hệ điều hành).
- `budget_bytes = int(available_bytes * memory_fraction)`.
- `estimated_task_bytes` theo công thức `estimate_task_bytes()`:
  - Phần mảng đầu vào: `(ref_steps + hist_steps + sim_steps) * cells * 8 * 4` (hệ số 4 cho bản sao, căn chỉnh, jitter, đầu ra và đánh giá).
  - Phần phân vị: `cells * nquantiles * groups * 8 * 3`.
  - Nhân với `n_vars * method_memory_factor(method)` (trong đó `principal_components` có hệ số `1.5`; `npdf_transform`, `otc`, `dotc` có hệ số `2.0`; `mbcn` có hệ số `2.5`; phương pháp đơn biến là `1.0`, hoặc `2.5` khi có chỉnh tần suất `adapt_freq`, tức là mặc định của `precip` với EQM, DQM và QDM).
  - Cộng thêm nền tiến trình worker cố định `768 MiB` (`_WORKER_BASELINE`).
- `memory_limit = max(1, budget_bytes // estimated_task_bytes)`.
- `workers = min(cpu_limit, memory_limit, remaining_blocks)` (và chặn trên bởi `grid.workers` nếu đặt số nguyên).
- Nếu `estimated_task_bytes > budget_bytes` (`over_budget: true`), `bcflow` vẫn chạy với 1 worker và ghi cảnh báo `resources:<label>:memory` nhắc giảm `grid.block_size`.
- `WorkerPool` giữ một pool tiến trình `spawn` dùng lại suốt các batch của biến, tự đặt `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1` để các worker không tranh chấp luồng BLAS/OpenMP.

### 4.3. Đo thử tốc độ bằng `scripts/bench_workers.py`

Trước khi chạy lưới lớn toàn quốc, dùng [bench_workers.py](../../scripts/bench_workers.py) để so sánh thời gian chạy giữa `workers = "auto"` và `workers = 1` trên một vùng cắt nhỏ (không ghi tệp đầu ra) và xác nhận kết quả giống hệt nhau:

```bash
uv run python scripts/bench_workers.py configs/cnrm_obs_vietnam.yaml
uv run python scripts/bench_workers.py configs/cnrm_obs_vietnam.yaml --variable tmax --block-size 250 --lat 20.0 21.5 --lon 105.0 107.0
```

## 5. Cấu trúc thư mục kết quả (`output.layout`, `formats`, `artifacts`)

Từ `bcflow 0.6.0`, mặc định (`layout: "flat"`, `formats: null`, `artifacts: ["evaluation"]`) ghi thẳng vào `output.path` và ghi đè tại chỗ (không gọi `shutil.rmtree`, an toàn với `outputs/.web-jobs/`):

```text
<output.path>/
├── manifest.json
└── <var>/
    ├── <short_name>.csv     # trạm (hoặc <short_name>.nc cho lưới; post: nối _)
    └── evaluation.csv       # bảng chỉ số đánh giá trước/sau
```

Đặt `output.layout: run_dir`, `output.formats: [netcdf, csv]` và `output.artifacts: all` (hoặc danh sách con trong `adj`, `evaluation`, `change_signal`, `hist_eval`, `qa`, `config`) để tạo thư mục riêng `run_YYYYmmdd_HHMMSS/` (thêm hậu tố `_2`, `_3`, ... nếu trùng giây — `src/bcflow/writers.py`):

```text
<output.path>/run_YYYYmmdd_HHMMSS/
├── manifest.json
├── qa.json
├── config.json
└── <var>/
    ├── <stem>.nc            # ghi nếu formats có "netcdf"
    ├── <stem>.csv           # ghi nếu formats có "csv"
    ├── adj.nc               # chỉ có với phương pháp họ train_adjust
    ├── evaluation.csv       # bảng chỉ số đánh giá trước/sau
    ├── change_signal.csv    # tín hiệu biến đổi khí hậu trước/sau
    ├── hist_eval.nc         # chuỗi obs/raw/corrected trên kỳ đánh giá
    └── hist_eval.csv        # ghi nếu formats có "csv"
```

### 5.1. Các tệp cấp lần chạy

- **`manifest.json`** (`"schema_version": 1`): chứa `status` (`"ok"`, `"failed"`, `"cancelled"`), `schema_version`, `bcflow_version`, `xsdba_version` (bản `xsdba` đã tính lần chạy này), `created` (ISO 8601 kèm múi giờ), `artifacts` (danh sách artifact đã phân giải khi ghi từ `write_run()`), `qa` (`"qa.json"` hoặc `null`), `config` (`"config.json"` hoặc `null`), và `variables`. Mọi đường dẫn trong manifest đều ở dạng tương đối chuẩn POSIX (`/`) theo thư mục chạy để có thể nén hoặc di chuyển sang máy khác.
  - Biến thành công có cấu trúc `{"status": "ok", "method": "<method_name>", "scen": {...}, "adj": "<var>/adj.nc" | null, "evaluation": "<var>/evaluation.csv" | null, "change_signal": "<var>/change_signal.csv" | null, "hist_eval": {...} | null}`.
  - **Lưu ý với phương pháp họ `adjust_only`** (`npdf_transform`, `otc`, `dotc`): không có đối tượng huấn luyện nên không ghi `adj.nc` và trường `"adj"` trong `manifest.json` có giá trị `null`.
  - Biến lỗi/hủy/bỏ qua có mục chỉ gồm `{"status": "failed" | "cancelled" | "skipped"}`.
- **`qa.json`**: danh sách toàn bộ `QACheck` của cả lần chạy (gồm cả lỗi ghi tệp nếu xảy ra), được chuẩn hóa qua `sanitize_json()` và ghi theo JSON nghiêm ngặt (`allow_nan=False`, chuyển `NaN`/`±Inf` thành `null`).
- **`config.json`**: bản sao đầy đủ cấu hình đã phân giải đường dẫn để tái lập chính xác lần chạy.

### 5.2. Các tệp theo từng biến (`<var>/`)

- **`<stem>.nc` / `<stem>.csv`** (khóa `"scen"` trong `manifest.json`): chuỗi `sim` đã hiệu chỉnh (`<stem>` là `method_output_stem(method, post)`, ví dụ `qdm`, `qdm_ev`).
  - Chế độ trạm: `<stem>.nc` có chiều `(time, station)`; `<stem>.csv` dạng bảng rộng (chỉ số `time`, mỗi trạm một cột).
  - Chế độ lưới: `<stem>.nc` được dựng lại thành khối 3 chiều `(time, lat, lon)` nén `zlib` mức 4 (`float32`, ô không có dữ liệu là `NaN`), ghi từng năm (`_CHUNK_DAYS = 365`); `<stem>.csv` ở dạng bảng dài `time, lat, lon, <var>` chỉ gồm các ô đã hiệu chỉnh.
- **`adj.nc`**: đối tượng tham số hiệu chỉnh đã huấn luyện của bước chính (`adj.ds`, luôn ghi định dạng NetCDF) cho các phương pháp họ `train_adjust`, cho phép áp dụng lại lên các kịch bản `sim` khác mà không cần huấn luyện lại. Lưu ý: tệp này không chứa trạng thái bước hậu xử lý `post:` (nằm riêng trong `post_trained`), tiền xử lý (`ZeroHandling`, `adapt_freq`), đổi đơn vị hay cắt biên vật lý; nếu pipeline có các bước đó thì cần tái tạo lại các bước tương ứng để cho kết quả giống `run_pipeline()`. Với `quantile_delta_mapping` có `window > 1`, gọi `adjust(..., rank_window=True)`.
- **`hist_eval.nc` / `hist_eval.csv`**: ba chuỗi `obs`, `raw` (mô hình lịch sử gốc) và `corrected` (mô hình lịch sử sau hiệu chỉnh) ghép đúng ngày trên kỳ `calibration` và `validation`, có tọa độ/cột `period`.
  - Chế độ trạm: `hist_eval.csv` có cột `time, station, period, obs, raw, corrected`.
  - Chế độ lưới: `hist_eval.nc` có chiều `(time, lat, lon)` kèm biến `period(time)`; `hist_eval.csv` có cột `time, lat, lon, period, obs, raw, corrected`.
- **`change_signal.csv`**: bảng tín hiệu biến đổi khí hậu trung bình từ kỳ `calibration` sang `sim` (`station, kind, raw, corrected, difference`) do `bcflow.evaluate.change_signal()` tính khi có chuỗi đánh giá `calibration`.
- **`evaluation.csv`**: bảng dài đánh giá trước/sau gồm 7 cột `period, station, metric, ideal, raw, corrected, improved` (`src/bcflow/evaluate.py`). Hàm `evaluate()` trả về **11 chỉ số** khi không có `wet_thresh` và **16 chỉ số** khi có `wet_thresh` (như `precip`):

| # | Chỉ số (`metric`) | `ideal` | Điều kiện áp dụng và ý nghĩa |
| :--- | :--- | :--- | :--- |
| 1 | `mean_bias` | `0.0` | `mean(model) - mean(obs)` |
| 2 | `sd_ratio` | `1.0` | `sd(model) / sd(obs)` |
| 3 | `q10_bias` | `0.0` | Sai lệch phân vị 10%: `Q10(model) - Q10(obs)` |
| 4 | `q50_bias` | `0.0` | Sai lệch trung vị (phân vị 50%): `Q50(model) - Q50(obs)` |
| 5 | `q90_bias` | `0.0` | Sai lệch phân vị 90%: `Q90(model) - Q90(obs)` |
| 6 | `q99_bias` | `0.0` | Sai lệch phân vị cực trị 99%: `Q99(model) - Q99(obs)` |
| 7 | `qq_rmse` | `0.0` | RMSE giữa 99 phân vị 1%..99% của mô hình và quan trắc |
| 8 | `rmse` | `0.0` | RMSE ghép từng ngày trên các ngày chung (phản ánh cả pha thời tiết với GCM tự do) |
| 9 | `annual_cycle_rmse` | `0.0` | RMSE của 12 trung bình khí hậu tháng (VALUE; cần ít nhất 1 năm dương lịch đủ) |
| 10 | `lag1_autocorr_diff` | `0.0` | Hiệu hệ số tự tương quan trễ 1 giữa các bản ghi liền kề trong chuỗi đầu vào: `r1(model) - r1(obs)` (VALUE; không chèn mốc thời gian bị thiếu nên khoảng trống dữ liệu có thể ảnh hưởng) |
| 11 | `ks_stat` | `0.0` | Khoảng cách cực đại giữa hai hàm phân bố tích lũy thực nghiệm (Kolmogorov–Smirnov) |
| 12 | `wet_day_freq_diff` | `0.0` | Hiệu tần suất ngày mưa `>= wet_thresh` (chỉ tính cho `precip`) |
| 13 | `rx1day_bias` | `0.0` | Sai lệch trung bình năm của lượng mưa ngày lớn nhất `Rx1day` (ETCCDI; chỉ `precip`, cần >= 1 năm đủ) |
| 14 | `r95p_bias` | `0.0` | Sai lệch trung bình năm của tổng mưa vượt ngưỡng p95 ngày mưa quan trắc `R95p` (ETCCDI; chỉ `precip`, cần >= 1 năm đủ) |
| 15 | `cdd_bias` | `0.0` | Sai lệch trung bình năm của chuỗi bản ghi khô liền kề dài nhất `CDD` trong chuỗi đầu vào (ETCCDI; chỉ `precip`, cần >= 1 năm đủ; không chèn ngày thiếu nên khoảng trống có thể ảnh hưởng) |
| 16 | `cwd_bias` | `0.0` | Sai lệch trung bình năm của chuỗi bản ghi mưa liền kề dài nhất `CWD` trong chuỗi đầu vào (ETCCDI; chỉ `precip`, cần >= 1 năm đủ; không chèn ngày thiếu nên khoảng trống có thể ảnh hưởng) |
