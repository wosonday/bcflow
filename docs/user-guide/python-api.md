# Hướng dẫn Python API của bcflow

Tài liệu này mô tả giao diện lập trình Python của **bcflow 0.6.0**, từ tầng dịch vụ mức cao (`bcflow.service`) dùng cho tự động hóa và giao diện người dùng, đến tầng pipeline (`bcflow.pipeline`, `bcflow.adjust`), registry thuật toán (`bcflow.discovery`, `bcflow.methods`, `bcflow.native`), đọc kết quả an toàn (`bcflow.results`), đánh giá mô hình (`bcflow.evaluate`) và API mức thấp (`bcflow.qa`, `bcflow.cell`).

> **Tài liệu liên quan:** [Cổng tài liệu người dùng](README.md) | [Quy ước dữ liệu và cấu hình](input-data-and-conventions.md) | [Hướng dẫn CLI](cli.md) | [Ứng dụng Web (Streamlit)](web-app.md)

## 1. Thiết kế gói và Lazy Imports

Module gốc [`src/bcflow/__init__.py`](../../src/bcflow/__init__.py) áp dụng cơ chế **lazy import** thông qua `__getattr__` và bảng ánh xạ `_EXPORT_MODULES`. Khi bạn chỉ chạy `import bcflow` hoặc nhập các module khám phá nhẹ như `bcflow.discovery`, `bcflow._version`, gói **không** nạp ngay `xarray`, `xsdba`, `pandas` hay `dask`. Các thư viện khoa học nặng chỉ được nạp khi bạn truy cập vào một symbol thực sự cần chúng.

### Danh sách 17 symbol công khai trong `bcflow.__all__`

| Symbol | Module nguồn | Vai trò chính |
| :--- | :--- | :--- |
| `DEFAULTS` | `bcflow.variables` | Từ điển `VariableSpec` mặc định cho 6 biến chuẩn |
| `VARIABLES` | `bcflow.variables` | Tuple 6 tên biến chuẩn: `precip`, `tmax`, `tmin`, `wind`, `solar`, `humidity` |
| `OutputConfig` | `bcflow.config_schema` | Schema Pydantic cho khối `output:` |
| `PipelineConfig` | `bcflow.config_schema` | Schema Pydantic gốc của toàn bộ cấu hình |
| `QACheck` | `bcflow.qa` | Bản ghi kiểm tra chất lượng (`pass`, `warn`, `fail`) |
| `VariableSpec` | `bcflow.variables` | Dataclass bất biến mô tả quy tắc hiệu chỉnh một biến |
| `all_pass` | `bcflow.qa` | Trả về `True` nếu không có `QACheck` nào mang trạng thái `"fail"` |
| `failures` | `bcflow.qa` | Lọc các `QACheck` có `status == "fail"` |
| `load_config` | `bcflow.config_schema` | Xác thực `dict` thành `PipelineConfig` |
| `main` | `bcflow.cli` | Điểm vào dòng lệnh `bcflow` |
| `run_pipeline` | `bcflow.pipeline` | Điều phối chạy tất cả target/biến trong cấu hình |
| `run_variable` | `bcflow.adjust` | Chạy hiệu chỉnh cho một biến đơn lẻ |
| `warnings_only` | `bcflow.qa` | Lọc các `QACheck` có `status == "warn"` |
| `write_run` | `bcflow.writers` | Ghi toàn bộ kết quả lượt chạy theo `OutputConfig` (`layout="flat"` mặc định hoặc `"run_dir"`) |
| `write_station_csv` | `bcflow.writers` | Helper Mức B: ghi `DataArray (time, station)` thẳng ra một tệp CSV (tự tạo thư mục cha) |
| `write_evaluation_csv` | `bcflow.writers` | Helper Mức B: ghi bảng `evaluation` thẳng ra một tệp CSV (tự tạo thư mục cha) |
| `write_hist_eval_csv` | `bcflow.writers` | Helper Mức B: ghi `hist_eval` dạng bảng dài thẳng ra một tệp CSV (tự tạo thư mục cha) |

### Cách lấy phiên bản `bcflow`

`bcflow` **không** định nghĩa thuộc tính `bcflow.__version__` (truy cập `bcflow.__version__` sẽ gây lỗi `AttributeError`). Thay vào đó, hãy dùng hàm `bcflow_version()`:

```python
from bcflow._version import bcflow_version
# Hoặc thông qua tầng service:
from bcflow.service import bcflow_version as service_version

print(bcflow_version())  # Ví dụ: "0.6.0" (hoặc "unknown" nếu chạy từ mã nguồn chưa cài đặt)
```

Hàm này đọc metadata gói cài đặt qua `importlib.metadata.version("bcflow")` và trả về `"unknown"` nếu gói đang chạy trực tiếp từ cây mã nguồn chưa được cài đặt.

## 2. High-Level Service API (`bcflow.service`)

Module [`src/bcflow/service.py`](../../src/bcflow/service.py) là lớp giao diện mức cao nhất, được thiết kế cho CLI (`--json`), ứng dụng Web và các kịch bản tích hợp. Mọi hàm trong `bcflow.service.__all__` chỉ trả về dữ liệu thuần JSON (`dict`, `list`, `str`, `int`, `float`, `bool`, `None`) — không bao giờ trả về đối tượng `xarray` hay `pandas.DataFrame`.

Danh sách 6 hàm công khai trong `bcflow.service.__all__`:

1. `validate_config_file(path: str | Path) -> dict`
2. `run_config_file(path: str | Path, on_event: EventHandler | None = None, *, control: RunControl | None = None) -> dict`
3. `inspect_path(path: str | Path) -> dict`
4. `list_methods() -> list[dict[str, Any]]`
5. `config_json_schema() -> dict`
6. `bcflow_version() -> str`

### `validate_config_file(path)`

Kiểm tra toàn diện một file cấu hình `.yaml`, `.yml` hoặc `.json` mà không chạy hiệu chỉnh: cú pháp file, schema Pydantic, tên phương pháp và tính khả dụng (`POT`), tên tham số của phương pháp, đơn vị và ngưỡng, sự tồn tại của tệp dữ liệu đầu vào, và kiểm tra độ phủ dữ liệu trạm (nếu dùng `stations:`). Cảnh báo (`warnings`) không làm cấu hình bị coi là không hợp lệ.

Cấu trúc `dict` trả về:

```python
{
    "valid": True,  # bool: True khi danh sách errors rỗng
    "variables": ["precip", "tmax"],
    "errors": [
        # Mỗi phần tử khi có lỗi:
        # {"variable": "precip" | None, "loc": ["model", "hist"], "message": "..."}
    ],
    "warnings": [
        # Mỗi phần tử khi có cảnh báo (độ phủ trạm, trường correction bị targets thay thế):
        # {"variable": "precip", "loc": ["stations"], "name": "...", "message": "...", "context": {...}}
    ],
}
```

### `run_config_file(path, on_event=None, *, control=None)`

Đọc file cấu hình, xác thực lược đồ Pydantic (`load_config`), chạy `run_pipeline(...)` rồi lưu kết quả bằng `write_run(...)`. Việc kiểm tra phương pháp và mở tệp dữ liệu mô hình diễn ra trong quá trình thực thi từng target — do đó một tệp mô hình bị thiếu hoặc lỗi phương pháp sẽ tạo ra target ở trạng thái `"failed"` và trả về `exit_code: 1`. Mã `exit_code: 2` áp dụng khi không chạy được: tệp cấu hình thiếu, không có quyền đọc, sai mã hóa, sai cú pháp hoặc sai lược đồ; `output.path` có dấu mà thư viện NetCDF không ghi được (báo trước khi tính); hoặc `OSError` lưu trữ cấp lượt chạy (ví dụ không tạo được thư mục đích). Hỗ trợ hủy hợp tác qua `RunControl` (giữ lại các biến đã hoàn tất, loại bỏ biến đang chạy dở và đánh dấu biến chưa chạy là `"skipped"`).

Cấu trúc `dict` trả về:

```python
{
    "status": "ok",       # "ok" | "failed" | "error" | "cancelled"
    "exit_code": 0,       # 0 (ok) | 1 (failed) | 2 (error) | 130 (cancelled)
    "error": None,        # str | None (khác None khi không thể khởi chạy hoặc lỗi ghi đĩa)
    "run_dir": "outputs/run_20261203_120000",
    "manifest": "outputs/run_20261203_120000/manifest.json",
    "variables": {"precip": "ok", "tmax": "ok"},  # "ok" | "failed" | "cancelled" | "skipped"
    "counts": {"pass": 12, "warn": 1, "fail": 0},
    "qa": [
        # Danh sách dict từ QACheck.as_dict()
    ],
}
```

### `inspect_path(path)`

Khảo sát nhanh một tệp hoặc thư mục đầu vào để hỗ trợ điền cấu hình. Ném `FileNotFoundError` nếu đường dẫn không tồn tại, hoặc `ValueError` nếu định dạng không được hỗ trợ (`.nc`, `.nc4`, `.netcdf`, `.zarr`, `.csv`, hoặc thư mục chứa `.csv`).

- **Raster (`.nc`, `.nc4`, `.netcdf`, `.zarr`)** (`time` là `None` nếu tệp không có trục `time` chứa ngày): `{"kind": "raster", "path": str, "format": "netcdf" | "zarr", "variables": [{"name", "dims", "shape", "units", "long_name"}], "coords": {name: {"dims", "size"}}, "time": {"start", "end", "n", "calendar"} | None}`.
- **Bảng (`.csv`)**: `{"kind": "table", "path": str, "columns": [str], "n_rows": int, "time": {"start", "end", "n", "calendar"} | None}` (`time` là `None` nếu không có cột `date`/`time` hoặc cột không chứa giá trị thời gian hợp lệ nào).
- **Thư mục trạm**: `{"kind": "station_folder", "path": str, "n_files": int, "stations": [stem, ...], "sample": <table_dict> | None}`. Một thư mục trống (không chứa tệp `.csv` nào) vẫn được chấp nhận và trả về `kind: "station_folder"`, `n_files: 0`, `stations: []`, `sample: None`.

### `list_methods()` và `config_json_schema()`

- `list_methods()` (được re-export từ `bcflow.discovery`) trả về danh sách 14 phương pháp đã đăng ký, mỗi phần tử gồm: `name`, `short_name`, `class`, `summary`, `family`, `min_vars`, `supports_projection`, `native_adapt_freq`, `uses_quantiles`, `extra`. `bcflow.discovery.method_output_stem(method, post=())` ghép `short_name` bằng `_` (ví dụ `qdm_ev`).
- `config_json_schema()` trả về `PipelineConfig.model_json_schema()`, hữu ích để sinh biểu mẫu hoặc kiểm tra JSON Schema phía frontend.

## 3. Pipeline và Config API

Khi cần làm việc trực tiếp với đối tượng `xarray.DataArray`, `pandas.DataFrame` trong bộ nhớ hoặc tùy biến quy trình chạy, bạn sử dụng trực tiếp các module lõi dưới đây.

### Đọc và xác thực cấu hình (`bcflow.config_loader`, `bcflow.config_schema`)

Có hai cách tạo `PipelineConfig`:

1. **Từ tệp YAML/JSON trên đĩa** — dùng `load_config_file(path)` rồi truyền sang `load_config(raw)`:
   - `load_config_file(path: str | Path) -> dict` đọc tệp `.yaml`, `.yml`, hoặc `.json` và tự động chuyển mọi khóa đường dẫn (`path`, `metadata`, `data_dir`, `hist`, `sim`) sang đường dẫn tuyệt đối theo **thư mục chứa tệp cấu hình** (không theo `cwd`), đồng thời giữ nguyên placeholder `{var}` trong `model.hist` và `model.sim`.
2. **Trực tiếp từ `dict` trong Python** — gọi `load_config(raw: dict) -> PipelineConfig` hoặc `PipelineConfig.model_validate(raw)` (hoặc khởi tạo `PipelineConfig(...)`). Khi tạo từ `dict`, đường dẫn tương đối không tự động phân giải trừ khi bạn gọi `bcflow.results.resolve_config_paths(raw, base_dir)`.

Hai phương thức quan trọng trên `PipelineConfig`:

- `cfg.resolved_output_formats() -> list[OutputFormat]`: trả về `cfg.output.formats` nếu đặt tường minh, ngược lại trả về `["netcdf"]` cho `grid:` và `["csv"]` cho `stations:`.
- `cfg.output.resolved_artifacts() -> list[OutputArtifact]`: trả về đủ 6 artifact phụ khi `artifacts == "all"`, hoặc bản sao danh sách đã chọn (mặc định `["evaluation"]`).
- `cfg.resolved_targets() -> list[TargetConfig]`: trả về danh sách `cfg.targets` nếu cấu hình có khai báo `targets:`, ngược lại tự động suy ra một `TargetConfig` đơn biến cho từng biến trong `cfg.variables` (kết hợp `cfg.spec(v)` và ghi đè từ `cfg.correction[v]`).
- `cfg.spec(variable: str) -> VariableSpec`: hợp nhất `DEFAULTS[variable]` (hoặc định nghĩa trong `cfg.custom_variables[variable]`) với các ghi đè tương ứng trong `cfg.correction`.

### Chạy pipeline và ghi kết quả (`bcflow.pipeline`, `bcflow.adjust`, `bcflow.writers`)

#### `run_pipeline(config, on_event=None, *, control=None) -> dict`

Nhận `config` kiểu `PipelineConfig` hoặc `dict`. Lược đồ cấu hình (`load_config`) được xác thực trước khi bất kỳ biến nào chạy; nếu sai lược đồ sẽ ném `ValueError` (bao gồm `pydantic.ValidationError`). Trong quá trình thực thi từng target, pipeline mới kiểm tra phương pháp và mở tệp dữ liệu (bao gồm tệp mô hình); lỗi ở bước này (ví dụ thiếu tệp mô hình hoặc phương pháp không hợp lệ) được cô lập vào danh sách `qa` như một target thất bại và không làm dừng các target khác.

Giá trị trả về là `dict` gồm 4 khóa:

- `"results"`: `dict[str, dict | None]` — kết quả cho từng biến (xem cấu trúc ở `run_variable` bên dưới; `None` nếu lỗi).
- `"qa"`: `list[QACheck]` — toàn bộ bản ghi QA của lượt chạy.
- `"cancelled"`: `bool` — `True` nếu lượt chạy bị hủy.
- `"variable_statuses"`: `dict[str, str]` — trạng thái cuối cùng của từng biến: `"ok"`, `"failed"`, `"cancelled"`, hoặc `"skipped"`.

> **Chạy lưới bằng nhiều tiến trình từ một script:** `bcflow` mở tiến trình con theo kiểu `spawn` trên mọi hệ điều hành, nên script gọi `run_pipeline`, `run_target`, `run_variable` hoặc `run_config_file` với khối `grid:` phải đặt lời gọi trong `if __name__ == "__main__":`. Thiếu dòng này, mỗi tiến trình con chạy lại cả script và biến thất bại với lỗi `An attempt has been made to start a new process...`. Lệnh `bcflow run`, cửa sổ Python tương tác và `grid.workers: 1` không cần dòng này.

Các sự kiện truyền tới `on_event(event: dict)` (luôn kèm `elapsed_seconds`):

- `{"event": "run_started", "variables": [...]}`
- `{"event": "variable_started", "variable": name, "index": i, "total": n}`
- `{"event": "progress", "variable": name, "stage": stage, ...}`
- `{"event": "qa", "variable": name, "check": {...}}`
- `{"event": "variable_finished", "variable": name, "status": status}`
- `{"event": "run_cancelled", "variable": name | None, "message": "..."}`

#### `write_run(out, output_cfg, *, config=None, control=None) -> Path`

Ghi toàn bộ `out` (do `run_pipeline` trả về) theo `output_cfg`: mặc định `layout="flat"` ghi thẳng vào `output_cfg.path` và ghi đè tại chỗ (không gọi `shutil.rmtree`), hoặc `layout="run_dir"` tạo thư mục mới `run_YYYYmmdd_HHMMSS/` (tự thêm hậu tố `_2`, `_3` nếu trùng giây), và trả về `Path` tới tệp `manifest.json`. Tên tệp dữ liệu đã hiệu chỉnh dùng `method_output_stem(method, post)` (ví dụ `qdm.csv`, `qdm_ev.csv`, `qdm.nc`); chỉ ghi các artifact nằm trong `output_cfg.resolved_artifacts()`.

- Nếu truyền `config: dict` và `"config"` có trong `output_cfg.artifacts`, tệp `config.json` được lưu kèm để tái lập lượt chạy. Nếu JSON không lưu được cấu hình đó (ví dụ chứa `NaN`), kết quả vẫn được ghi đủ, không có `config.json`, và `out["qa"]` có thêm `writers:config:skipped` (`warn`).
- Lỗi khi ghi một biến được cô lập giống `run_pipeline`: ghi thêm một `QACheck(status="fail")` vào `out["qa"]` và đánh dấu biến đó là `"failed"` trong `manifest.json`.
- Khi `control.cancelled` là `True`, các biến đã hoàn tất vẫn được lưu đầy đủ; biến bị hủy hoặc bỏ qua chỉ ghi trạng thái trong `manifest.json`.

#### `run_variable(...)` và `run_target(...)`

- `run_variable(cfg: PipelineConfig, variable: str, qa: list[QACheck], *, control: RunControl | None = None) -> dict`: chạy hiệu chỉnh cho một biến đơn lẻ. Trả về `{"scen": xr.DataArray, "adj": Any | None, "evaluation": pd.DataFrame | None, "change_signal": pd.DataFrame | None, "hist_eval": xr.Dataset | None, "grid": TargetGrid | None}`.
- `run_target(cfg: PipelineConfig, target: TargetConfig, qa: list[QACheck], *, control: RunControl | None = None) -> dict[str, dict]`: chạy một `TargetConfig` đơn biến hoặc đa biến (trên trạm hoặc lưới), trả về `{var_name: result_dict}` cùng cấu trúc với `run_variable`.

### Điều khiển tiến trình, chuẩn hóa JSON và hủy hợp tác (`bcflow.progress`)

Module [`src/bcflow/progress.py`](../../src/bcflow/progress.py) thuần stdlib, cung cấp cơ chế theo dõi sự kiện, chuẩn hóa JSON nghiêm ngặt và hủy lượt chạy an toàn trên cả Linux/macOS lẫn Windows:

- `sanitize_json(obj)`: duyệt đệ quy qua `float`, `dict`, `list`, `tuple` (và vô hướng/mảng NumPy qua `sys.modules.get("numpy")` nếu đã nạp, không bắt buộc import NumPy) để chuyển mọi giá trị không hữu hạn (`NaN`, `+Inf`, `-Inf`) thành `None` (`null` trong JSON). CLI `--json` và `write_qa()` trong `bcflow.writers` dùng hàm này trước khi ghi với `allow_nan=False`.
- `RunControl(on_event: EventHandler | None = None, *, cancel_file: str | Path | None = None)`:
  - `request_cancel() -> None`: đặt cờ `cancelled = True` từ mã Python.
  - `check_cancelled() -> None`: kiểm tra cờ `cancelled` và sự tồn tại của `cancel_file`; nếu đã yêu cầu hủy thì ném `RunCancelled`.
  - `emit(event: dict) -> None`: gửi sự kiện kèm trường `elapsed_seconds` tới `on_event`.
  - `progress(variable: str, stage: str, **details) -> None`: kiểm tra hủy trước và sau khi phát sự kiện `"progress"`.
- `RunCancelled(KeyboardInterrupt)`: lớp ngoại lệ kế thừa từ `KeyboardInterrupt` để đi xuyên qua các khối `except Exception` cô lập lỗi biến và dừng lượt chạy có trật tự.

## 4. Registry thuật toán và 3 phương pháp Native mới ở `0.3.0`

### Tách biệt metadata tĩnh và registry runtime

- **`bcflow.discovery`** (thuần Python, không nạp `xsdba`):
  - `METHOD_CATALOG: tuple[MethodMeta, ...]`: danh mục tĩnh gồm 14 phương pháp.
  - `METHOD_META_BY_NAME: dict[str, MethodMeta]` và `get_method_meta(name: str) -> MethodMeta`.
  - `list_methods() -> list[dict[str, Any]]`.
- **`bcflow.methods`** (nạp lớp thực thi từ `xsdba.adjustment` và `bcflow.native`):
  - `METHODS: dict[str, MethodSpec]` và `METHOD_REGISTRY: dict[str, type]`.
  - `get_method(name: str) -> MethodSpec`: lấy đặc tả runtime (gồm `.meta` và `.cls`).
  - `check_available(spec: MethodSpec) -> None`: kiểm tra phụ thuộc tùy chọn; các phương pháp có `extra == "POT"` (`otc`, `dotc`) yêu cầu gói `POT` (`import ot`), nếu thiếu sẽ ném `ValueError` kèm hướng dẫn `pip install POT`.
  - `get_accepted_params(spec: MethodSpec, step: "train" | "adjust", params: dict | None = None) -> set[str] | None`: tên các tham số mà `train_params` hoặc `adjust_params` của phương pháp nhận; `None` nếu bước đó nhận mọi tên, như bước `adjust` của `otc`. Khi `params` có `group` dạng chuỗi (ví dụ `"time.month"`), xsdba đọc cả `window` và `add_dims` ở đó nên hai tên này cũng được nhận.

### 3 phương pháp Native mới ở `0.3.0` (`bcflow.native`)

Từ `0.3.0`, `bcflow` bổ sung 3 thuật toán đơn biến theo nhóm cài đặt trực tiếp trong [`src/bcflow/native.py`](../../src/bcflow/native.py), kế thừa `_NativeGrouped(xsdba.adjustment.TrainAdjust)` nên tương thích hoàn toàn với `train(...)`, `adjust(...)`, `Grouper`, `dask` và lưu trữ `adj.nc`:

| Tên đăng ký | Lớp Python | Tham số `_train` chính | Đặc điểm toán học |
| :--- | :--- | :--- | :--- |
| `variance_scaling` | `VarianceScaling` | `group="time"`, `kind="+"` | Khi `kind="+"`, hiệu chỉnh cả trung bình và độ lệch chuẩn theo nhóm: `(sim - mean_hist) * (sd_ref / sd_hist) + mean_ref`. Khi `kind="*"`, chỉ hiệu chỉnh tỷ số trung bình `sim * (mean_ref / mean_hist)`. |
| `parametric_quantile_mapping` | `ParametricQuantileMapping` | `group="time"`, `kind="+"`, `dist=None`, `thresh=0.0` | Khớp tham số theo phương pháp mô-men cho phân phối chuẩn (`dist="norm"`, mặc định khi `kind="+"`) hoặc gamma (`dist="gamma"`, mặc định khi `kind="*"`). Với `gamma`, chỉ khớp các giá trị `> thresh` (hỗ trợ chuỗi có đơn vị như `"1 mm d-1"`) và ánh xạ các giá trị `<= thresh` về `0.0`. |
| `power_transformation` | `PowerTransformation` | `group="time"`, `kind="*"` | Phép biến đổi lũy thừa Leander & Buishand (2007) cho lượng mưa: `a * max(sim, 0) ** b`, tìm số mũ `b` khớp hệ số biến thiên ngày mưa và hệ số `a` khớp trung bình. Bắt buộc `kind="*"` (ném `ValueError` nếu khác). |

### Thứ tự ưu tiên phân giải tham số

Khi thực thi một cell/target, tham số huấn luyện (`train_kws`) và hiệu chỉnh (`adjust_kws`) được hợp nhất theo thứ tự từ thấp đến cao qua `resolve_method_params(spec, meta, *, explicit_train=None, explicit_adjust=None)` trong [`src/bcflow/variables.py`](../../src/bcflow/variables.py) và `_fill_registry_defaults(...)` trong [`src/bcflow/cell.py`](../../src/bcflow/cell.py):

1. **Mặc định của phương pháp (`MethodMeta.default_train_params` / `default_adjust_params`)**: ví dụ EQM/DQM/QDM có `nquantiles=50`, `interp="linear"`, `extrapolation="constant"`.
2. **Mặc định cấp biến**: áp dụng cho phương pháp đơn biến (`min_vars == 1`). Trước hết là `DEFAULTS[<biến>].adjust_params`, chỉ cho phương pháp dùng quantile (`meta.uses_quantiles`); hiện chỉ `precip` có, là `interp="nearest"`. Sau đó là `VariableSpec.train_params` / `adjust_params`. Mọi lớp đều gộp từng khóa, nên khóa nào không ghi thì giữ nguyên. Với phương pháp đa biến (`min_vars > 1`), `VariableSpec` đơn biến không bị trộn vào `train_kws`/`adjust_kws`.
3. **Ghi đè tường minh của người dùng (`explicit_train` / `explicit_adjust`)**: đến từ `correction.<var>.train_params` / `adjust_params` hoặc `targets[].train_params` / `adjust_params` (ưu tiên cao nhất).
4. **Điền khóa bắt buộc còn thiếu (`registry_defaults`)**: `inject_registry_defaults` chỉ thêm các khóa chưa có (`kind`, `thresh`, `cluster_thresh`, `crd_dim`). Riêng `base_kws_vars` của `mbcn` được bổ sung `kind` cho từng biến, giữ nguyên phần người dùng đã đặt. Thiếu ngưỡng bắt buộc thì ném `ValueError`.
5. **Mặc định phụ thuộc cửa sổ**: khi `quantile_delta_mapping` được huấn luyện với `window > 1` mà chưa đặt `rank_window`, bước hiệu chỉnh dùng `rank_window=True`; mặc định của xsdba là `False`. Thuộc tính `bias_adjustment` của `scen` trong bộ nhớ, và của `<stem>.nc` ở chế độ trạm, ghi lại lệnh gọi thật.

## 5. Đọc kết quả an toàn (`bcflow.results` — mới ở `0.3.0`)

Module [`src/bcflow/results.py`](../../src/bcflow/results.py) cung cấp bộ hàm chuẩn hóa, có giới hạn kích thước và chống lỗ hổng đường dẫn để đọc kết quả lượt chạy từ mã Python hoặc frontend.

Hằng số giới hạn JSON: `MAX_JSON_BYTES = 8 * 1024 * 1024` (8 MiB).

| Hàm | Chữ ký | Hành vi và bảo vệ chính |
| :--- | :--- | :--- |
| `load_manifest` | `load_manifest(path: str \| Path) -> dict` | Đọc `manifest.json` trong giới hạn 8 MiB, kiểm tra cấu trúc `variables` là mapping và kiểu chuỗi của `created`/`status`. Không kiểm tra sự tồn tại của từng artifact để vẫn liệt kê được lượt chạy lỗi/dở dang. |
| `list_manifests` | `list_manifests(root: str \| Path, limit: int = 30) -> list[dict]` | Quét đúng 1 cấp (`root/manifest.json` và `root/run_*/manifest.json`), trả về tối đa `limit` lượt chạy mới nhất theo `(created, path)`. Tự động bỏ qua symlink, file hỏng hoặc vượt quá 8 MiB. |
| `artifact_path` | `artifact_path(manifest_path: str \| Path, relative_path: str) -> Path` | Phân giải một tệp thông thường nằm **chặt chẽ trong thư mục chứa manifest**. Từ chối chuỗi rỗng, ký tự NUL (`\x00`), thành phần `..`, đường dẫn tuyệt đối POSIX/Windows (ổ đĩa, root) và mọi symlink trỏ ra ngoài thư mục lượt chạy. |
| `read_qa` | `read_qa(manifest_path: str \| Path) -> list[dict]` | Đọc tệp `qa.json` khai báo trong manifest (qua `artifact_path` và giới hạn 8 MiB). Trả về `[]` nếu trường `"qa"` vắng mặt hoặc `None`. |
| `read_evaluation` | `read_evaluation(manifest_path: str \| Path, variable: str, *, max_rows: int = 50000) -> pd.DataFrame` | Đọc tối đa `max_rows` dòng từ `evaluation.csv` của `variable`, đặt `df.attrs["truncated"] = True` nếu tệp còn dữ liệu. Kiểm tra các cột bắt buộc (`metric`, `raw`, `corrected`, và `station` hoặc cặp `lat`/`lon`), giữ `station` kiểu `string` (không mất số `0` đầu hoặc biến `"NA"` thành `NaN`). |
| `read_change_signal` | `read_change_signal(manifest_path: str \| Path, variable: str, *, max_rows: int = 50000) -> pd.DataFrame` | Đọc tối đa `max_rows` dòng từ `change_signal.csv` của `variable` (`kind`, `raw`, `corrected`, `difference` và `station` hoặc `lat`/`lon`), đặt `df.attrs["truncated"]` và giữ nguyên chuỗi `station`. |
| `declared_artifacts` | `declared_artifacts(manifest: dict) -> list[tuple[str, str]]` | Trải phẳng mọi artifact khai báo trong manifest thành danh sách `(label, relative_path)` (gồm `qa`, `config`, và từng `evaluation`, `change_signal`, `adj`, `scen`, `hist_eval` khác `null` theo biến). |
| `finite_values` | `finite_values(data: pd.DataFrame) -> pd.DataFrame` | Trả về bản sao DataFrame với các giá trị `+inf`/`-inf` ở cột số được thay bằng `NaN`. |
| `resolve_config_paths` | `resolve_config_paths(config: Any, base_dir: str \| Path) -> Any` | Phân giải mọi trường đường dẫn trong cấu trúc config theo `base_dir` (dùng chung logic với `config_loader`). |
| `read_bounded_bytes` | `read_bounded_bytes(path: str \| Path, max_bytes: int, *, label: str) -> bytes` | Đọc tối đa `max_bytes` từ tệp thông thường; từ chối thiết bị đặc biệt/thư mục và tệp vượt kích thước cho phép. |
| `resolve_local_path` | `resolve_local_path(raw: str \| Path, base: str \| Path, *, resolve: bool = False) -> Path` | Mở rộng `~` và neo đường dẫn tương đối vào `base`. |

## 6. Đánh giá và Tín hiệu biến đổi khí hậu (`bcflow.evaluate`)

Module [`src/bcflow/evaluate.py`](../../src/bcflow/evaluate.py) đánh giá mô hình trước và sau hiệu chỉnh theo khung VALUE (Maraun et al., 2015) và chỉ số cực trị ETCCDI (Zhang et al., 2011).

### `evaluate(...)`

```python
def evaluate(
    obs: xr.DataArray,
    raw: xr.DataArray,
    corrected: xr.DataArray,
    *,
    wet_thresh: float | None = None,
    period: str = "",
    obs_paired: xr.DataArray | None = None,
) -> pd.DataFrame: ...
```

Ba mảng đầu vào đều có chiều `(time, station)` trên cùng giai đoạn đánh giá. Kết quả là bảng dạng dài gồm 7 cột: `period`, `station`, `metric`, `ideal`, `raw`, `corrected`, `improved` (`True` nếu `corrected` gần `ideal` ít nhất bằng `raw`, `None` nếu giá trị thiếu).

### Bảng chỉ số đánh giá (`IDEAL`: 11 chỉ số mặc định, 16 chỉ số khi có `wet_thresh`)

Bản `0.3.0` bổ sung **7 chỉ số mới** (đánh dấu **Mới 0.3.0** trong bảng dưới). Hàm `evaluate()` trả về **11 chỉ số** khi `wet_thresh=None` và **16 chỉ số** khi truyền `wet_thresh` (ví dụ cho `precip`); tín hiệu biến đổi khí hậu được tính riêng qua `change_signal()`:

| Chỉ số (`metric`) | Giá trị lý tưởng | Phiên bản | Điều kiện tính | Ý nghĩa |
| :--- | :---: | :---: | :--- | :--- |
| `mean_bias` | `0.0` | Có sẵn | Mọi biến | Sai số trung bình `mean(model) - mean(obs)` |
| `sd_ratio` | `1.0` | Có sẵn | Mọi biến | Tỷ số độ lệch chuẩn `sd(model) / sd(obs)` |
| `q10_bias` | `0.0` | Có sẵn | Mọi biến | Sai số phân vị 10% |
| `q50_bias` | `0.0` | Có sẵn | Mọi biến | Sai số trung vị (phân vị 50%) |
| `q90_bias` | `0.0` | Có sẵn | Mọi biến | Sai số phân vị 90% |
| `q99_bias` | `0.0` | Có sẵn | Mọi biến | Sai số phân vị 99% |
| `qq_rmse` | `0.0` | Có sẵn | Mọi biến | RMSE trên 99 phân vị từ 1% đến 99% |
| `rmse` | `0.0` | Có sẵn | Mọi biến | RMSE ghép cặp theo ngày chung (nhạy với pha thời tiết của GCM) |
| `wet_day_freq_diff` | `0.0` | Có sẵn | Cần `wet_thresh` | Hiệu tần suất ngày mưa (`>= wet_thresh`) |
| `annual_cycle_rmse` | `0.0` | **Mới 0.3.0** | Cần `>= 1` năm đầy đủ | RMSE giữa 12 giá trị trung bình khí hậu tháng (VALUE) |
| `lag1_autocorr_diff` | `0.0` | **Mới 0.3.0** | Mọi biến (`>= 3` bản ghi) | Hiệu tự tương quan bậc 1 trên các bản ghi liền kề trong chuỗi đầu vào (VALUE) |
| `ks_stat` | `0.0` | **Mới 0.3.0** | Mọi biến (`>= 2` giá trị hữu hạn) | Khoảng cách cực đại hai mẫu Kolmogorov-Smirnov giữa hai CDF thực nghiệm |
| `rx1day_bias` | `0.0` | **Mới 0.3.0** | Cần `wet_thresh` và `>= 1` năm đầy đủ | Sai số trung bình năm của lượng mưa ngày lớn nhất (ETCCDI) |
| `r95p_bias` | `0.0` | **Mới 0.3.0** | Cần `wet_thresh` và `>= 1` năm đầy đủ | Sai số tổng mưa năm vượt ngưỡng p95 ngày mưa của quan trắc (ETCCDI) |
| `cdd_bias` | `0.0` | **Mới 0.3.0** | Cần `wet_thresh` và `>= 1` năm đầy đủ | Sai số chuỗi bản ghi khô liền kề dài nhất trung bình năm (`< wet_thresh`, ETCCDI) |
| `cwd_bias` | `0.0` | **Mới 0.3.0** | Cần `wet_thresh` và `>= 1` năm đầy đủ | Sai số chuỗi bản ghi mưa liền kề dài nhất trung bình năm (`>= wet_thresh`, ETCCDI) |

> **Lưu ý về năm đầy đủ và bản ghi liền kề:** Một năm lịch được coi là đầy đủ khi có ít nhất 360 ngày (hỗ trợ cả lịch `cftime` như `360_day`, `noleap`), bắt đầu từ ngày 1 tháng 1 và kết thúc vào ngày cuối tháng 12; nếu không có năm đầy đủ nào, các chỉ số năm và `annual_cycle_rmse` trả về `NaN`. Riêng `lag1_autocorr_diff`, `cdd_bias` (CDD) và `cwd_bias` (CWD) tính trên các **bản ghi liền kề** trong chuỗi đầu vào (không tự chèn các mốc thời gian bị thiếu, nên khoảng trống dữ liệu có thể ảnh hưởng tới giá trị các chỉ số này).

### `change_signal`, `paired_series` và `obs_on_model_dates`

- `change_signal(hist: xr.DataArray, sim: xr.DataArray, scen_hist: xr.DataArray, scen_sim: xr.DataArray, kind: str) -> xr.Dataset`:
  Tính tín hiệu biến đổi khí hậu trung bình từ quá khứ (`hist`) sang kịch bản (`sim`) cho cả mô hình thô và mô hình sau hiệu chỉnh (`scen_hist`, `scen_sim`).
  - `kind="+"`: tín hiệu dạng hiệu (`sim.mean("time") - hist.mean("time")`, thường dùng cho nhiệt độ).
  - `kind="*"`: tín hiệu dạng tỷ số (`sim.mean("time") / hist.mean("time")`, thường dùng cho lượng mưa).
  - Trả về `xr.Dataset` với 3 biến dữ liệu: `raw`, `corrected`, và `difference` (`corrected - raw`).
- `paired_series(obs, raw, corrected, *, period: str, obs_paired=None) -> xr.Dataset`:
  Ghép `obs`, `raw`, `corrected` trên cùng trục thời gian của mô hình và gắn tọa độ `period` cho từng ngày.
- `obs_on_model_dates(obs: xr.DataArray, model: xr.DataArray) -> xr.DataArray`:
  Đánh chỉ mục lại `obs` theo ngày lịch (`YYYY-MM-DD`) của `model` (hỗ trợ cả `datetime64` và `cftime`). Ngày mô hình có nhưng quan trắc thiếu trở thành `NaN`; ngày quan trắc thừa (như 29/02 với mô hình `noleap`) được loại bỏ.

## 7. QA và API mức thấp (`bcflow.qa`, `bcflow.cell`)

### Kiểm tra chất lượng (`bcflow.qa`)

Thay vì dùng `warnings.warn()` dễ bị mất qua stderr, mọi bước xử lý ghi `QACheck` vào cùng một danh sách dùng chung:

- `QACheck(name: str, status: Literal["pass", "warn", "fail"], message: str, context: dict[str, Any] = field(default_factory=dict))` (`context` dùng factory tạo từ điển mới cho mỗi thực thể):
  - `is_ok() -> bool`: trả về `True` nếu `status` là `"pass"` hoặc `"warn"`.
  - `as_dict() -> dict`: chuyển sang từ điển tuần tự hóa JSON.
- `all_pass(checks: list[QACheck]) -> bool`: `True` nếu không có mục `"fail"`.
- `failures(checks: list[QACheck]) -> list[QACheck]`: danh sách các mục `"fail"`.
- `warnings_only(checks: list[QACheck]) -> list[QACheck]`: danh sách các mục `"warn"`.
- `describe_error(exc: BaseException) -> str`: nội dung của lỗi; nếu `xsdba` bọc một lỗi khác bên trong thì thêm phần `Cause:` nêu lỗi gốc. Dùng cho thông báo `pipeline:<label>:exception`.

### Hợp đồng thực thi 7 bước cấp cell (`bcflow.cell`)

Module [`src/bcflow/cell.py`](../../src/bcflow/cell.py) đóng gói quy trình hiệu chỉnh bất biến theo thuật toán thành 7 bước: (1) xác thực phương pháp, (2) đóng gói tensor đơn/đa biến theo chiều `multivar`, (3) phân giải tham số & `Grouper`, (4) tiền xử lý (`ZeroHandling` jitter và `adapt_freq`), (5) huấn luyện (`_train`), (6) hiệu chỉnh (`_adjust`), (7) hậu xử lý (`post:`), khôi phục số 0, giữ đơn vị, cắt biên vật lý và chuẩn hóa chiều `("time", ...)`.

Các kiểu dữ liệu và hàm chính:

- `PostStep(method: str, train_params=(), adjust_params=())`: cấu hình bất biến (pickle-safe) cho bước hậu xử lý (`family="post"`, ví dụ `extreme_values`).
- `CellPlan(target_name, variables, method, group="month", window=1, pool_dims=(), train_params=(), adjust_params=(), post=(), has_projection=True)`: kế hoạch thực thi bất biến cho một khối/ô dữ liệu.
- `CellResult(scen, trained_ds, qa, timing, clip_counts=field(default_factory=dict), trained_obj=None, zeros=None, post_trained=())` (`clip_counts` dùng factory tạo từ điển mới cho mỗi thực thể): kết quả trả về từ `run_cell`.
- `run_cell(plan: CellPlan, *, ref: xr.Dataset, hist: xr.Dataset, sim: xr.Dataset, specs: dict[str, VariableSpec], units: dict[str, str], control: RunControl | None = None, seed: int = SEED, qa: list[QACheck] | None = None) -> CellResult`.
- `adjust_trained(plan: CellPlan, trained_obj: Any, *, sim: xr.Dataset, ref: xr.Dataset, hist: xr.Dataset, specs: dict[str, VariableSpec], units: dict[str, str], zeros: ZeroHandling | None = None, post_trained=None, qa: list[QACheck] | None = None) -> xr.Dataset`: tái áp dụng Bước 6–7 lên một tập `sim` mới mà không cần huấn luyện lại.

### Nạp lại tệp `adj.nc` đã lưu

Mỗi lượt chạy thành công với phương pháp `train_adjust` lưu tham số huấn luyện của bước hiệu chỉnh chính vào `<run_dir>/<var>/adj.nc` (NetCDF chứa `trained.ds`). Đoạn mã dưới đây dùng `manifest_path` thu được từ Ví dụ 1 (với cấu hình dùng `quantile_delta_mapping` cho `tmax` như `configs/example_toy.yaml`) cùng `bcflow.results.artifact_path()` để phân giải đường dẫn `adj` đã khai báo rồi tái tạo đối tượng `xsdba` cho bước chính:

```python
import xarray as xr
from xsdba.adjustment import QuantileDeltaMapping

from bcflow.results import artifact_path, load_manifest

# 1. Phân giải tệp adj.nc đã khai báo cho biến tmax từ manifest_path của Ví dụ 1
#    (yêu cầu lượt chạy đó đã dùng method="quantile_delta_mapping" cho tmax)
manifest = load_manifest(manifest_path)
adj_rel = manifest["variables"]["tmax"]["adj"]
adj_path = artifact_path(manifest_path, adj_rel)

adj_ds = xr.open_dataset(adj_path)
print(adj_ds)

# 2. Tái tạo đối tượng xsdba cho bước chính (cần cùng đơn vị, trục thời gian chuẩn hóa;
#    nếu pipeline có ZeroHandling, adapt_freq, post: extreme_values hoặc cắt biên,
#    hãy dùng bcflow.cell.adjust_trained với post_trained/zeros tương ứng)
trained = QuantileDeltaMapping.from_dataset(adj_ds)
# new_scen = trained.adjust(new_sim, rank_window=True, interp="linear", extrapolation="constant")
```

> **Lưu ý:**
> - Với các phương pháp `adjust_only` (`npdf_transform`, `otc`, `dotc`), không có bước huấn luyện nên `adj` là `None` và không có tệp `adj.nc`.
> - `adj.nc` chỉ lưu trạng thái bước chính (`trained.ds`), không lưu trạng thái bước hậu xử lý `post:` (ví dụ `extreme_values` nằm trong `post_trained` trên bộ nhớ của `CellResult`).
> - `quantile_delta_mapping` với `window > 1` cần `rank_window=True` như trên mới ra đúng `<stem>.nc`, vì mặc định của `xsdba` khác với `bcflow`. `adjust_trained` tự lo việc này.

## 8. Các ví dụ Python hoàn chỉnh

### Ví dụ 1: Chạy pipeline đầy đủ với `RunControl` và ghi kết quả

Trước khi chạy ví dụ với cấu hình mẫu [`configs/example_toy.yaml`](../../configs/example_toy.yaml), hãy sinh dữ liệu thử một lần bằng:

```bash
uv run python scripts/make_toy_data.py
```

Ví dụ dưới đây in tiến trình theo thời gian thực, hỗ trợ hủy qua tệp `cancel.request`, lưu toàn bộ kết quả ra đĩa và đọc lại trạng thái từ `manifest.json` (hiển thị cả lỗi ghi đĩa nếu phát sinh trong `write_run`):

```python
from pathlib import Path

from bcflow import all_pass, load_config, run_pipeline, write_run
from bcflow.config_loader import load_config_file
from bcflow.progress import RunControl
from bcflow.results import load_manifest


def on_event(event: dict) -> None:
    kind = event["event"]
    elapsed = event.get("elapsed_seconds", 0.0)
    if kind == "variable_started":
        print(f"[{elapsed:5.1f}s] Bắt đầu {event['variable']} ({event['index']}/{event['total']})")
    elif kind == "progress":
        print(f"[{elapsed:5.1f}s]   {event['variable']}: {event['stage']}")
    elif kind == "variable_finished":
        print(f"[{elapsed:5.1f}s] Hoàn tất {event['variable']}: {event['status']}")
    elif kind == "run_cancelled":
        print(f"[{elapsed:5.1f}s] Đã hủy: {event['message']}")


config_path = Path("configs/example_toy.yaml")
raw = load_config_file(config_path)
cfg = load_config(raw)

control = RunControl(on_event=on_event, cancel_file="outputs/cancel.request")
out = run_pipeline(cfg, control=control)

manifest_path = write_run(out, cfg.output, config=raw, control=control)
manifest = load_manifest(manifest_path)
print("Manifest:", manifest_path)
print(
    "Trạng thái biến (sau ghi):",
    {var: info["status"] for var, info in manifest["variables"].items()},
)
print("Tất cả QA đạt:", all_pass(out["qa"]))
```

### Ví dụ 2: Đọc kết quả lượt chạy an toàn bằng `bcflow.results`

```python
import xarray as xr

from bcflow.results import (
    artifact_path,
    declared_artifacts,
    finite_values,
    list_manifests,
    load_manifest,
    read_evaluation,
    read_qa,
)

runs = list_manifests("outputs", limit=5)
if not runs:
    raise SystemExit("Chưa có lượt chạy nào trong thư mục outputs/.")

latest_path = runs[0]["path"]
manifest = load_manifest(latest_path)
print("Lượt chạy mới nhất:", latest_path, "| Trạng thái:", manifest["status"])

# Đọc QA và đếm số cảnh báo/lỗi
checks = read_qa(latest_path)
warns = [c for c in checks if c["status"] == "warn"]
fails = [c for c in checks if c["status"] == "fail"]
print(f"QA: {len(checks)} tổng, {len(warns)} cảnh báo, {len(fails)} lỗi")

# Đọc bảng đánh giá của biến đầu tiên có evaluation.csv
for var_name, record in manifest["variables"].items():
    if record.get("evaluation"):
        df = finite_values(read_evaluation(latest_path, var_name, max_rows=50000))
        print(f"Đánh giá {var_name}: {len(df)} dòng (truncated={df.attrs['truncated']})")
        print(df.groupby("metric")[["raw", "corrected"]].mean().head())
        break

# Phân giải an toàn đường dẫn <stem>.nc (khóa scen) trước khi mở bằng xarray
for label, rel_path in declared_artifacts(manifest):
    if label.endswith("/ scen / netcdf"):
        safe_nc = artifact_path(latest_path, rel_path)
        with xr.open_dataset(safe_nc) as ds:
            print(label, "->", dict(ds.sizes))
```

### Ví dụ 3: Tính tín hiệu biến đổi khí hậu với `change_signal`

```python
import numpy as np
import pandas as pd
import xarray as xr

from bcflow.evaluate import change_signal

stations = ["S1", "S2"]
hist_time = pd.date_range("1981-01-01", "2000-12-31", freq="D")
sim_time = pd.date_range("2041-01-01", "2060-12-31", freq="D")

rng = np.random.default_rng(42)
hist = xr.DataArray(
    25.0 + rng.normal(0, 2.0, (len(hist_time), len(stations))),
    dims=("time", "station"),
    coords={"time": hist_time, "station": stations},
)
sim = xr.DataArray(
    27.2 + rng.normal(0, 2.0, (len(sim_time), len(stations))),
    dims=("time", "station"),
    coords={"time": sim_time, "station": stations},
)
# Giả sử sau hiệu chỉnh cộng thêm độ lệch +0.5 degC cho cả hist và sim
scen_hist = hist + 0.5
scen_sim = sim + 0.5

sig = change_signal(hist, sim, scen_hist, scen_sim, kind="+")
print(sig.to_dataframe())
```
