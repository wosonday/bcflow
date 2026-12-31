# Thiết kế kiểm soát đầu ra tối giản mặc định ở `bcflow` (`0.6.0`)

- **Trạng thái:** `approved` (Đã chốt bởi người dùng)
- **Ngày:** 2026-12-31
- **Phiên bản mục tiêu:** `0.6.0` (breaking change có chủ đích về mặc định đầu ra sạch)
- **Phạm vi kho mã:** `bias-correction` (`bcflow`)
- **Kế hoạch triển khai:** [2026-12-31-bcflow-output-controls-plan.md](../plans/2026-12-31-bcflow-output-controls-plan.md)
- **Phạm vi liên quan (triển khai ở bước sau):** Triển khai riêng thư viện core `bcflow` trước; các spec liên quan ngoài repo như `.harness` (`2026-12-31-result-hygiene-lint-design.md`, `RES001`–`RES006`) và `2025_DEGREES` (`2026-12-31-bias-output-hygiene-design.md`, Mức B) sẽ triển khai sau khi `bcflow` `0.6.0` merge vào `main`.

---

## 1. Vấn đề & các quyết định sản phẩm đã chốt

Ở các phiên bản `<= 0.5.0`, mặc định đầu ra của `bcflow` sinh quá nhiều file không cần thiết:
- Ghi vô điều kiện `adj.nc` cho mọi phương pháp `train_adjust`, kể cả khi người dùng chỉ yêu cầu `csv`.
- Luôn xuất kèm `hist_eval.nc`, `hist_eval.csv`, `change_signal.csv`, `qa.json`, `config.json` dù sản phẩm cuối cùng người dùng thực sự cần chỉ là **dữ liệu đã hiệu chỉnh (bias-corrected)** và **bảng chỉ số đánh giá trước/sau khi hiệu chỉnh**.
- Luôn bọc thêm thư mục thời gian `run_YYYYmmdd_HHMMSS/` gây dư tầng thư mục.
- Dùng tên file chung chung `scen.csv` / `scen.nc`, không phản ánh thuật toán đã chạy.
- `service._check_output_path()` luôn kiểm tra đường dẫn NetCDF cho phương pháp `train_adjust` dù không ghi file `.nc`.
- Chưa công khai helper ghi CSV phẳng trực tiếp cho các dự án chỉ gọi Python API.

### 5 quyết định đã chốt cho `bcflow` `0.6.0`

1. **Mặc định đầu ra tối giản (`OutputConfig.artifacts`):** mặc định chỉ `["evaluation"]` — mỗi biến chỉ xuất dữ liệu đã hiệu chỉnh + `evaluation.csv`, cùng 1 file `manifest.json` tại gốc `<output.path>/`. Hỗ trợ `artifacts: "all"` (đủ 6 artifact phụ như `0.5.0`), danh sách tùy chọn trong `{"adj", "evaluation", "change_signal", "hist_eval", "qa", "config"}`, hoặc `artifacts: []` (chỉ dữ liệu đã hiệu chỉnh + `manifest.json`).
2. **Định dạng đầu ra tự khớp đầu vào (`OutputConfig.formats`):** `formats: list[OutputFormat] | None = None` — khi bỏ trống, tự xuất `["csv"]` cho `stations:` và `["netcdf"]` cho `grid:`; người dùng vẫn có thể cấu hình tường minh `["csv"]`, `["netcdf"]`, hoặc `["netcdf", "csv"]`.
3. **Tên file dữ liệu theo thuật toán (`MethodMeta.short_name`):** đổi `scen.<ext>` thành `<short_name>.<ext>` theo bảng SSOT trong [discovery.py](../../../src/bcflow/discovery.py). Khi có các bước hậu xử lý `post:`, nối hậu tố bằng dấu `_` (ví dụ `qdm_ev.csv`). Fallback `"scen"` chỉ dùng khi gọi trực tiếp `write_result()` mà không truyền `method`.
4. **Không bọc `run_YYYYmmdd_HHMMSS/` mặc định — ghi thẳng & ghi đè tại chỗ (`OutputConfig.layout`):** mặc định `layout = "flat"`, ghi thẳng vào `output.path` và ghi đè các file đầu ra của lượt chạy nếu đã tồn tại. **Tuyệt đối không** gọi `shutil.rmtree(output.path)` nên an toàn với `outputs/.web-jobs/` của Streamlit và không cần file khóa `.bcflow-writing`. Giữ tùy chọn `layout = "run_dir"` cho người dùng muốn tạo thư mục theo thời gian `run_YYYYmmdd_HHMMSS/`.
5. **Giữ `manifest.json` (`schema_version: 1`) ở `write_run()` + công khai helper Mức B cho Python API:** `manifest.json` giữ khóa `"scen": {fmt: "<var>/<stem>.<ext>"}` để tương thích với [results.py](../../../src/bcflow/results.py) và giao diện Streamlit, đồng thời bổ sung `"method"` trên từng biến và `"artifacts"` ở gốc. Người gọi Python API không muốn cả `manifest.json` dùng các helper lazy-export từ [\_\_init\_\_.py](../../../src/bcflow/__init__.py): `write_station_csv()`, `write_evaluation_csv()`, `write_hist_eval_csv()`.

---

## 2. Bố cục đầu ra mặc định trên đĩa

### Đầu vào trạm (`stations:`, tự động `formats: ["csv"]`, `layout: "flat"`, `artifacts: ["evaluation"]`)

```text
<output.path>/
├── manifest.json          # 1 file chỉ mục duy nhất (CLI / bcflow.results / Streamlit)
├── precip/
│   ├── qdm.csv            # dữ liệu đã hiệu chỉnh (tên theo thuật toán)
│   └── evaluation.csv     # metric đánh giá trước & sau khi hiệu chỉnh
└── tmax/
    ├── dqm.csv
    └── evaluation.csv
```

### Đầu vào lưới (`grid:`, tự động `formats: ["netcdf"]`, `layout: "flat"`, `artifacts: ["evaluation"]`)

```text
<output.path>/
├── manifest.json
├── precip/
│   ├── qdm.nc             # dữ liệu đã hiệu chỉnh (time, lat, lon)
│   └── evaluation.csv
└── tmax/
    ├── qdm.nc
    └── evaluation.csv
```

### Khi cần chẩn đoán sâu / tái sử dụng `adj.nc` / tách thư mục theo lượt chạy

Người dùng cấu hình tường minh trong `output:`:

```yaml
output:
  path: outputs/debug_run
  layout: run_dir          # tạo run_YYYYmmdd_HHMMSS/
  formats: [netcdf, csv]   # hoặc bỏ trống để tự khớp đầu vào
  artifacts: all           # hoặc danh sách cụ thể: [adj, evaluation, change_signal, hist_eval, qa, config]
```

---

## 3. Bảng tên ngắn thuật toán (SSOT trong `src/bcflow/discovery.py`)

| Tên đăng ký (`MethodMeta.name`) | Tên file (`MethodMeta.short_name`) | Họ (`family`) |
| --- | --- | --- |
| `empirical_quantile_mapping` | `eqm` | `train_adjust` |
| `detrended_quantile_mapping` | `dqm` | `train_adjust` |
| `quantile_delta_mapping` | `qdm` | `train_adjust` |
| `parametric_quantile_mapping` | `pqm` | `train_adjust` |
| `scaling` | `scaling` | `train_adjust` |
| `loci` | `loci` | `train_adjust` |
| `variance_scaling` | `vs` | `train_adjust` |
| `power_transformation` | `pt` | `train_adjust` |
| `principal_components` | `pca` | `train_adjust` |
| `mbcn` | `mbcn` | `train_adjust` |
| `npdf_transform` | `npdf` | `adjust_only` |
| `otc` | `otc` | `adjust_only` |
| `dotc` | `dotc` | `adjust_only` |
| `extreme_values` | `ev` | `post` |

Quy tắc ghép hậu tố `post:`:
- `method_output_stem("quantile_delta_mapping")` → `"qdm"`
- `method_output_stem("quantile_delta_mapping", ["extreme_values"])` → `"qdm_ev"`
- Các bước `post:` được nối đúng thứ tự khai báo bằng dấu `_`.

---

## 4. Hợp đồng `manifest.json` (`schema_version: 1`)

- Không tăng `schema_version` vì schema v1 đã cho phép `null` cho `qa`, `config`, `adj`, `evaluation`, `change_signal`, `hist_eval`.
- Giữ nguyên khóa `"scen": {fmt: "<var>/<stem>.<ext>"}` để không làm gãy consumer đọc manifest v1 (`bcflow.results`, `app/ui/results.py`).
- Khi gọi từ `write_run()`, ghi thêm khóa gốc `"artifacts": [...]` (danh sách artifact đã phân giải từ `output.resolved_artifacts()`) để phân biệt rõ **"không yêu cầu ghi"** với **"đã yêu cầu nhưng không sinh ra được"**.
- Trên từng biến có `status == "ok"`, ghi thêm `"method": "<method_name>"` nếu có thông tin phương pháp.
- Trong `write_manifest()`, dùng sentinel `_UNSET` cho `qa_path` và mặc định `artifacts=None`: các lời gọi trực tiếp cũ không truyền `qa_path`/`artifacts` vẫn giữ `"qa": "qa.json"` và không bị ép thêm khóa ngoài dự kiến.

Ví dụ `manifest.json` mặc định cho lượt chạy trạm (`precip` dùng QDM, `tmax` dùng DQM):

```json
{
  "status": "ok",
  "schema_version": 1,
  "bcflow_version": "0.6.0",
  "xsdba_version": "0.7.0",
  "created": "2026-12-31T22:50:00+07:00",
  "artifacts": ["evaluation"],
  "qa": null,
  "config": null,
  "variables": {
    "precip": {
      "status": "ok",
      "method": "quantile_delta_mapping",
      "scen": {"csv": "precip/qdm.csv"},
      "adj": null,
      "evaluation": "precip/evaluation.csv",
      "change_signal": null,
      "hist_eval": null
    },
    "tmax": {
      "status": "ok",
      "method": "detrended_quantile_mapping",
      "scen": {"csv": "tmax/dqm.csv"},
      "adj": null,
      "evaluation": "tmax/evaluation.csv",
      "change_signal": null,
      "hist_eval": null
    }
  }
}
```

---

## 5. Thiết kế kỹ thuật chi tiết theo từng tệp (Phase 1)

### 5.1 [src/bcflow/discovery.py](../../../src/bcflow/discovery.py)
- Giữ thuần stdlib (không import `numpy`/`pandas`/`xarray`/`xsdba`).
- Bổ sung trường `short_name: str` vào `MethodMeta` theo bảng ở Mục 3.
- Bổ sung `"short_name": m.short_name` trong dict trả về của `list_methods()`.
- Thêm helper:
  ```python
  def method_output_stem(method: str, post: Sequence[str] = ()) -> str:
      """Return the output filename stem for a method and ordered post steps."""
  ```
  Ghép `get_method_meta(method).short_name` với `get_method_meta(step).short_name` cho từng bước trong `post` bằng dấu `"_"`.

### 5.2 [src/bcflow/config_schema.py](../../../src/bcflow/config_schema.py)
- Thêm kiểu Literal:
  ```python
  OutputArtifact = Literal[
      "adj", "evaluation", "change_signal", "hist_eval", "qa", "config"
  ]
  OutputLayout = Literal["flat", "run_dir"]
  ```
- Cập nhật `OutputConfig` (giữ `extra="forbid"`):
  - `path: str = "outputs"`
  - `formats: list[OutputFormat] | None = Field(default=None, min_length=1)` — `None` nghĩa là tự chọn theo nguồn dữ liệu tham chiếu (`["csv"]` cho `stations:`, `["netcdf"]` cho `grid:`).
  - `artifacts: list[OutputArtifact] | Literal["all"] = Field(default_factory=lambda: ["evaluation"])` — cho phép `[]`, danh sách tùy chọn, hoặc `"all"`.
  - `layout: OutputLayout = "flat"`
  - Validator `@field_validator("formats")`: nếu không phải `None`, từ chối tên trùng lặp (`ValueError`).
  - Validator `@field_validator("artifacts")`: nếu là `list`, từ chối tên trùng lặp (`ValueError`).
  - Helper `resolved_artifacts(self) -> list[OutputArtifact]`: trả về đủ 6 artifact theo thứ tự chuẩn khi `"all"`, hoặc bản sao `list(self.artifacts)`.
- Thêm phương thức trên `PipelineConfig`:
  ```python
  def resolved_output_formats(self) -> list[OutputFormat]:
      """Return explicit output formats, or ['csv'] for stations / ['netcdf'] for grid."""
  ```
  Nếu `self.output.formats is not None` thì trả về `list(self.output.formats)`; ngược lại trả về `["netcdf"]` nếu `self.grid is not None` else `["csv"]`.

### 5.3 [src/bcflow/adjust.py](../../../src/bcflow/adjust.py)
- Không thay đổi bất kỳ logic khoa học hay thứ tự tính toán nào.
- Trong `_finish_variable()` (và truyền `post_methods` từ `_finish_target()`): bổ sung `"method": method` và `"post": list(post_methods)` vào dict kết quả trả về cho mỗi biến.

### 5.4 [src/bcflow/writers.py](../../../src/bcflow/writers.py)
- Định nghĩa `_OPTIONAL_ARTIFACTS: tuple[str, ...] = ("adj", "evaluation", "change_signal", "hist_eval", "qa", "config")` và sentinel `_UNSET = object()`.
- Công khai 3 helper Mức B (tự tạo thư mục cha `target.parent.mkdir(parents=True, exist_ok=True)`, không bọc `try/except`, tái sử dụng trực tiếp nội bộ để tránh lặp code):
  ```python
  def write_station_csv(da: xr.DataArray, path: str | Path) -> Path:
      """Write a 2-D (time, station) DataArray straight to one CSV file."""

  def write_evaluation_csv(df: pd.DataFrame, path: str | Path) -> Path:
      """Write a before/after evaluation table straight to one CSV file."""

  def write_hist_eval_csv(ds: xr.Dataset, path: str | Path) -> Path:
      """Write obs/raw/corrected historical evaluation series to one long CSV file."""
  ```
  - `write_station_csv` tái sử dụng `_write_csv()`.
  - `_write_hist_eval()` tái sử dụng `write_hist_eval_csv()`.
  - `write_result()` tái sử dụng `write_evaluation_csv()`.
- Thêm `_prepare_run_dir(base: Path, layout: OutputLayout) -> Path`:
  - `layout == "run_dir"`: gọi `_new_run_dir(base)`.
  - `layout == "flat"`: nếu `base.exists()` và `not base.is_dir()` → ném `FileExistsError(f"Output path exists and is not a directory: {base}")`; gọi `base.mkdir(parents=True, exist_ok=True)` và trả về `base`. **Không** xóa thư mục cũ, **không** tạo `.bcflow-writing`; các file đầu ra cùng tên sẽ được ghi đè tại chỗ.
- Cập nhật `write_result()`:
  - Thêm tham số keyword-only `method: str | None = None` và `post: Sequence[str] = ()`.
  - Xác định tên file cơ sở: `stem = method_output_stem(method, post) if method else "scen"`.
  - Ghi `<stem>.<ext>` cho cả trạm và lưới (cập nhật `_write_grid()` nhận `stem: str = "scen"`).
  - Các artifact phụ (`adj`, `evaluation`, `change_signal`, `hist_eval`) giữ nguyên cơ chế bỏ qua khi tham số tương ứng là `None`.
- Cập nhật `write_manifest()`:
  - Thêm tham số keyword-only `qa_path: Path | None | object = _UNSET` và `artifacts: Sequence[str] | None = None`.
  - Nếu `qa_path is _UNSET`, giữ `"qa": "qa.json"`; ngược lại dùng `rel(qa_path)`.
  - Chỉ thêm khóa gốc `"artifacts": list(artifacts)` khi `artifacts is not None`.
  - Trên từng biến thành công, thêm `"method": written["method"]` nếu giá trị khác `None`.
- Cập nhật `write_run()`:
  - Lấy `selected = set(output_cfg.resolved_artifacts())`.
  - `run_dir = _prepare_run_dir(Path(output_cfg.path), output_cfg.layout)`.
  - Chỉ ghi `config.json` khi `config is not None` và `"config" in selected`.
  - Với mỗi biến thành công:
    - Nếu `output_cfg.formats is not None`, dùng `[str(f) for f in output_cfg.formats]`; ngược lại tự phân giải theo dữ liệu đầu vào của biến (`["netcdf"]` nếu `res.get("grid") is not None` else `["csv"]`).
    - Chỉ truyền `adj`, `evaluation`, `change_signal`, `hist_eval` khi tên artifact tương ứng nằm trong `selected` (ngược lại truyền `None`).
    - Truyền `method=res.get("method")` và `post=res.get("post") or ()`.
  - Chỉ gọi `write_qa(run_dir, out["qa"])` khi `"qa" in selected`; nếu tắt thì truyền `qa_path=None` cho `write_manifest()`. (Không ảnh hưởng `out["qa"]` trả về trong bộ nhớ cho CLI `--json` và `service.run_config_file()`.)
  - Truyền `artifacts=output_cfg.resolved_artifacts()` cho `write_manifest()`.
- Cập nhật docstring đầu tệp `writers.py` cho khớp bố cục `0.6.0`.

### 5.5 [src/bcflow/\_\_init\_\_.py](../../../src/bcflow/__init__.py)
- Lazy-export qua `_EXPORT_MODULES`, `TYPE_CHECKING`, và `__all__`:
  - `write_station_csv`
  - `write_evaluation_csv`
  - `write_hist_eval_csv`
- Giữ `import bcflow` thuần stdlib (không import `writers` ở top level).

### 5.6 [src/bcflow/service.py](../../../src/bcflow/service.py)
- Cập nhật `_check_output_path(cfg)`:
  - Nếu `out_path = Path(cfg.output.path)` đã tồn tại và `not out_path.is_dir()` → ném `ValueError(f"Output path exists and is not a directory: {out_path}")`.
  - Chỉ gọi `check_netcdf_path(out_path / v)` khi:
    - `"netcdf" in cfg.resolved_output_formats()`, **hoặc**
    - `"adj" in cfg.output.resolved_artifacts()` và phương pháp của biến thuộc họ `train_adjust`.
  - Khi chạy trạm với mặc định (`formats=None` → `["csv"]`, `artifacts=["evaluation"]`), bỏ qua hoàn toàn `check_netcdf_path()`.

### 5.7 [app/ui/results.py](../../../app/ui/results.py)
- Trong `_render_qa()`: khi `manifest.get("qa") is None`, nếu `isinstance(manifest.get("artifacts"), list)` và `"qa" not in manifest["artifacts"]`, hiển thị `st.info("QA output was not requested for this run (output.artifacts).", icon=":material/info:")` và không render bảng metric `Total checks: 0`.
- Trong `_render_evaluation()`: khi `not variables`, nếu `isinstance(manifest.get("artifacts"), list)` và `"evaluation" not in manifest["artifacts"]`, hiển thị `st.info("Evaluation was not requested for this run (output.artifacts).", icon=":material/info:")` thay cho thông báo mặc định.
- [src/bcflow/results.py](../../../src/bcflow/results.py) không cần đổi logic vì đã quét `root/manifest.json`, `root/run_*/manifest.json` và xử lý an toàn giá trị `null`.

---

## 6. Ràng buộc kiến trúc (`AGENTS.md`) & ma trận kiểm thử

### Ràng buộc bắt buộc
- **Không thêm `try/except`** ngoài 4 ranh giới core (các helper mới ở `discovery.py`, `config_schema.py`, `writers.py`, `service.py` không cần thêm `try/except`).
- Giữ `bcflow`, `bcflow.cli`, `bcflow.discovery` thuần stdlib (lazy import).
- Đặt tên hàm tiếng Anh `snake_case`, bắt đầu bằng động từ hành động rõ nghĩa.
- Trong `tests/`: dùng `pytest.raises(...)`, **không** dùng `try/except`.
- Không chạy `ruff check --fix` toàn repo (sẽ hỏng re-export và `os` monkeypatch).
- Chạy kiểm thử trong git worktree với `PYTHONPATH=src`.

### Ma trận kiểm thử
| Tệp test | Ca kiểm thử chính |
| --- | --- |
| `tests/test_discovery.py` | Kiểm `short_name` cho đủ 14 method, `list_methods()` có `"short_name"`, `method_output_stem()` không/có `post`, vẫn thuần stdlib |
| `tests/test_config_schema.py` | Mặc định `OutputConfig`: `formats is None`, `artifacts == ["evaluation"]`, `layout == "flat"`; `resolved_artifacts()` cho `"all"` và `[]`; từ chối `formats`/`artifacts` trùng lặp và giá trị lạ; `PipelineConfig.resolved_output_formats()` cho `stations:` (`["csv"]`), `grid:` (`["netcdf"]`), và tường minh |
| `tests/test_writers.py` | `get_args(OutputArtifact) == set(_OPTIONAL_ARTIFACTS)`; mặc định trạm chỉ tạo `manifest.json`, `<var>/<short_name>.csv`, `<var>/evaluation.csv` (0 `.nc`, 0 `qa.json`, 0 `config.json`, 0 `hist_eval.*`, 0 `change_signal.csv`); mặc định lưới tạo `<var>/<short_name>.nc` + `evaluation.csv`; `post: [extreme_values]` tạo `qdm_ev.csv`; `artifacts: "all"` tạo đủ 6 artifact; `artifacts: []` chỉ tạo `<var>/<short_name>.<ext>` + `manifest.json`; `layout="flat"` ghi đè tại chỗ không xóa file anh em; `layout="flat"` với `output.path` là file thường ném `FileExistsError`; `layout="run_dir"` giữ hành vi không ghi đè; Mức B `bcflow.write_station_csv()`, `write_evaluation_csv()`, `write_hist_eval_csv()` |
| `tests/test_service_cli.py` | Trạm mặc định bỏ qua `check_netcdf_path`; lưới mặc định, `formats=["netcdf"]`, và `artifacts=["adj"]` vẫn gọi `check_netcdf_path`; `output.path` là file thường trả lỗi `loc == ["output", "path"]`; `bcflow run` ghi đúng layout phẳng mặc định |
| `tests/test_results.py` | Đọc `manifest.json` phẳng mặc định (`qa: None`, `config: None`, `adj: None`, `change_signal: None`, `hist_eval: None`), `read_qa()` trả `[]`, `list_manifests()` tìm thấy run `flat` |
| `tests/test_web_results_ui.py` | Render run mặc định (`artifacts: ["evaluation"]`, `qa: None`) và run tối giản (`artifacts: []`, `evaluation: None`, `qa: None`) không exception, hiện đúng thông báo `st.info` cho từng mục không yêu cầu |

*(Các test hiện có đang giả định hành vi `0.5.0` như `scen.nc`, `run_*` hoặc đủ 6 artifact mặc định sẽ được rà và cập nhật tường minh sang `layout="run_dir"` / `artifacts="all"` nếu test đó thực sự kiểm tính năng cũ, hoặc cập nhật kỳ vọng sang mặc định `0.6.0`.)*

---

## 7. Ghi chú Phase 2 (tách PR riêng sau Phase 1)

`ModelConfig.scenarios: dict[str, str] | None = None` (đa kịch bản trong 1 lượt chạy, loại trừ lẫn nhau với `sim`, train 1× giữ trong RAM rồi gọi `adjust_trained()` cho từng kịch bản, `manifest.json` `schema_version: 2`) tiếp tục được tách khỏi Phase 1 để giữ diff Phase 1 gọn, dễ review chéo họ model và đo hiệu năng độc lập sau khi `0.6.0` ổn định.
