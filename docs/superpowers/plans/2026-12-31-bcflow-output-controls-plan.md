# Kế hoạch triển khai `bcflow` `0.6.0` — Kiểm soát đầu ra tối giản mặc định (CEO Multi-Model Plan)

- **Ngày:** 2026-12-31
- **Spec đã duyệt:** [2026-12-31-bcflow-output-controls-design.md](../specs/2026-12-31-bcflow-output-controls-design.md)
- **Quy tắc dự án:** [AGENTS.md](../../../AGENTS.md), [AGENTS-TUTORIAL.md](../../../AGENTS-TUTORIAL.md), [docs/AGM-TEAM.md](../../AGM-TEAM.md)
- **Nhánh & worktree:** `feat/output-controls` tại `.wt/bcflow--output-controls` (1 PR liền mạch, mục tiêu ~300–400 dòng code + test)
- **Môi trường Python:** `.venv-windows\Scripts\python.exe` trên Windows (hoặc `.venv/bin/python` riêng trên WSL; không dùng chung giữa hai OS)

> **Lưu ý môi trường thực thi:** Toàn bộ lệnh git/agm/test/lint bên dưới phải chạy từ một phiên `agy` / terminal có shell hoạt động (ví dụ `agy` native trên Windows, đúng lane `win` quản lý `BRANCHES.md`).

---

## 0. Checklist trước khi giao việc (Pre-dispatch CEO)

1. Kiểm tra trạng thái repo, hạn mức và sức khỏe hệ thống:
   ```powershell
   git status -sb
   git rev-parse HEAD
   agm quota --refresh
   agm quota --account wsl --refresh
   agm sys --check
   ```
2. Tạo git worktree tách biệt từ `main` (chỉ tạo nếu chưa tồn tại):
   ```powershell
   git worktree add .wt/bcflow--output-controls -b feat/output-controls main
   ```
3. Nếu checkout bật `BRANCHES.md`, giữ chỗ `wip` qua `agm branch set` (cấm sửa tay).
4. Chọn thợ chính dựa trên quota thực tế (`>= 30% LEFT`):
   - **Thợ chính đề xuất (bậc `vừa`):** `openai/gpt-6.3-astra` (Codex WSL) hoặc `gemini-4-hydrogen-medium` (`agy-gemini`) hoặc `claude-sonnet-5-5-medium` (`agy-3p`).
   - **Reviewer độc lập (khác họ model):**
     - Code do `openai/gpt-6.3-astra` viết → review bởi `claude-sonnet-5-5-high` hoặc `gemini-4-neon-high`.
     - Code do `gemini-4-hydrogen-medium` viết → review bởi `claude-sonnet-5-5-high` hoặc `openai/gpt-6.3-astra` (chỉ đọc).
     - Code do `claude-sonnet-5-5-medium` viết → review bởi `gemini-4-neon-high` hoặc `openai/gpt-6.3-astra` (chỉ đọc).
   - **Docs & release notes:** `gemini-4-hydrogen-low`.

---

## 1. Danh sách tác vụ theo thứ tự

### Task 1: `short_name` SSOT & `method_output_stem()`
- **Tệp sửa:** [src/bcflow/discovery.py](../../../src/bcflow/discovery.py), [tests/test_discovery.py](../../../tests/test_discovery.py)
- **Thay đổi:**
  1. Giữ thuần stdlib.
  2. Thêm trường `short_name: str` vào `MethodMeta` cho đủ 14 method theo bảng SSOT trong [spec §3](../specs/2026-12-31-bcflow-output-controls-design.md).
  3. Đưa `"short_name": m.short_name` vào `list_methods()`.
  4. Thêm `method_output_stem(method: str, post: Sequence[str] = ()) -> str`.
- **Test:** Kiểm `short_name` đủ 14 method, `list_methods()` có `"short_name"`, `method_output_stem()` không/có `post`, và test thuần stdlib vẫn xanh.

### Task 2: Mở rộng `OutputConfig` & `PipelineConfig.resolved_output_formats()`
- **Tệp sửa:** [src/bcflow/config_schema.py](../../../src/bcflow/config_schema.py), [tests/test_config_schema.py](../../../tests/test_config_schema.py)
- **Thay đổi:**
  1. Thêm `OutputArtifact` và `OutputLayout = Literal["flat", "run_dir"]`.
  2. Cập nhật `OutputConfig`: `formats: list[OutputFormat] | None = Field(default=None, min_length=1)`, `artifacts: list[OutputArtifact] | Literal["all"] = Field(default_factory=lambda: ["evaluation"])`, `layout: OutputLayout = "flat"`.
  3. Validator từ chối giá trị trùng lặp trong `formats` (nếu khác `None`) và `artifacts` (nếu là `list`); thêm `resolved_artifacts() -> list[OutputArtifact]`.
  4. Thêm `PipelineConfig.resolved_output_formats() -> list[OutputFormat]` (`stations:` → `["csv"]`, `grid:` → `["netcdf"]` khi `formats is None`).
- **Test:** Mặc định mới, `"all"`, `[]`, từ chối trùng lặp & tên lạ, `resolved_output_formats()` cho cả trạm/lưới/tường minh.

### Task 3: Writer mặc định phẳng/tối giản, tên file thuật toán & helper Mức B
- **Tệp sửa:** [src/bcflow/adjust.py](../../../src/bcflow/adjust.py), [src/bcflow/writers.py](../../../src/bcflow/writers.py), [src/bcflow/\_\_init\_\_.py](../../../src/bcflow/__init__.py), [tests/test_writers.py](../../../tests/test_writers.py)
- **Thay đổi:**
  1. `adjust.py`: bổ sung `"method": method` và `"post": list(post_methods)` vào dict kết quả của `_finish_variable()` (không đổi logic khoa học).
  2. `writers.py`:
     - Thêm `_OPTIONAL_ARTIFACTS`, `_UNSET`.
     - Công khai `write_station_csv()`, `write_evaluation_csv()`, `write_hist_eval_csv()`; refactor `_write_hist_eval()` và `write_result()` tái sử dụng chung.
     - Thêm `_prepare_run_dir(base, layout)` (`flat` ghi thẳng & ghi đè tại chỗ, kiểm `base.exists() and not base.is_dir()` → `FileExistsError`, **không** `shutil.rmtree`; `run_dir` gọi `_new_run_dir`).
     - Cập nhật `write_result()` và `_write_grid()` nhận `method`/`post`/`stem`, fallback `"scen"` khi không truyền `method`.
     - Cập nhật `write_manifest()` (`qa_path=_UNSET`, `artifacts=None` chỉ ghi khóa `"artifacts"` khi truyền vào, ghi `"method"` trên từng biến nếu có).
     - Cập nhật `write_run()` tự phân giải `formats=None` theo từng biến (`grid is not None` → `["netcdf"]` else `["csv"]`), lọc đủ 6 artifact theo `output_cfg.resolved_artifacts()`, truyền `method`/`post`/`qa_path`/`artifacts`.
     - Cập nhật docstring đầu tệp `writers.py`.
  3. `__init__.py`: lazy-export `write_station_csv`, `write_evaluation_csv`, `write_hist_eval_csv` (giữ thuần stdlib).
- **Test:** Bao phủ đầy đủ ma trận trong [spec §6](../specs/2026-12-31-bcflow-output-controls-design.md).

### Task 4: Kiểm tra đường dẫn có điều kiện ở `service.py` & xác minh `results.py`
- **Tệp sửa:** [src/bcflow/service.py](../../../src/bcflow/service.py), [tests/test_service_cli.py](../../../tests/test_service_cli.py), [tests/test_results.py](../../../tests/test_results.py)
- **Thay đổi:**
  1. Cập nhật `_check_output_path(cfg)`:
     - Từ chối bằng `ValueError` khi `output.path` đã tồn tại nhưng không phải thư mục.
     - Chỉ gọi `check_netcdf_path()` khi `"netcdf" in cfg.resolved_output_formats()` **hoặc** (`"adj" in cfg.output.resolved_artifacts()` và phương pháp của biến thuộc họ `train_adjust`).
  2. Kiểm tra [src/bcflow/results.py](../../../src/bcflow/results.py) hoạt động đúng với layout `flat` và `qa: None` (không sửa nếu không cần).
- **Test:** Trạm mặc định bỏ qua `check_netcdf_path`, các trường hợp có `.nc`/`adj` vẫn kiểm tra, `output.path` là file thường trả `loc == ["output", "path"]`, CLI `bcflow run` ghi đúng bố cục phẳng mới, `results.py` đọc được run phẳng tối giản.

### Task 5: Cập nhật thông báo UI Streamlit khi tắt `evaluation` / `qa`
- **Tệp sửa:** [app/ui/results.py](../../../app/ui/results.py), [tests/test_web_results_ui.py](../../../tests/test_web_results_ui.py)
- **Thay đổi:**
  1. `_render_qa()`: khi `manifest.get("qa") is None` và `isinstance(manifest.get("artifacts"), list)` và `"qa" not in manifest["artifacts"]`, hiện `st.info("QA output was not requested for this run (output.artifacts).", icon=":material/info:")` thay vì render `Total checks: 0`.
  2. `_render_evaluation()`: khi `not variables` và `isinstance(manifest.get("artifacts"), list)` và `"evaluation" not in manifest["artifacts"]`, hiện `st.info("Evaluation was not requested for this run (output.artifacts).", icon=":material/info:")`.
- **Test:** Render run mặc định (`artifacts: ["evaluation"]`, `qa: None`) và run tối giản (`artifacts: []`, `qa: None`, `evaluation: None`) không exception, đúng thông báo `st.info`.

### Task 6: Rà soát & cập nhật toàn bộ test bị ảnh hưởng bởi mặc định `0.6.0`
- **Phạm vi:** Tìm mọi tham chiếu `scen.nc`, `scen.csv`, `run_*`, `adj.nc`, `qa.json`, `config.json`, `hist_eval` trong `tests/` (bao gồm `tests/test_writers.py`, `tests/test_service_cli.py`, `tests/test_parallel_grid.py`, `tests/test_web_app.py`, v.v.).
- **Nguyên tắc:**
  - Test kiểm **hành vi mặc định** → cập nhật kỳ vọng sang `0.6.0` (`layout="flat"`, tên file theo thuật toán, tự khớp định dạng đầu vào, chỉ `evaluation.csv` + `manifest.json`).
  - Test kiểm **tính năng tùy chọn** (như `test_runs_never_overwrite_each_other`, `test_write_run_writes_every_variable_qa_and_manifest`) → truyền tường minh `layout="run_dir"` hoặc `artifacts="all"`, đồng thời bổ sung test mới `test_flat_layout_overwrites_in_place`.

### Task 7: Review chéo họ model, docs & nâng version `0.6.0`
1. Chạy đầy đủ cổng tất định (Mục 2) trên `.wt/bcflow--output-controls`.
2. Giao Reviewer độc lập (khác họ model với thợ viết code) duyệt diff + test + SHA cuối, ghi `.agents/reviews/output-controls-1.md`.
3. Giao `gemini-4-hydrogen-low` cập nhật docs & version (`0.6.0`):
   - `pyproject.toml`, `src/bcflow/_version.py` (nếu có hardcode), `CHANGELOG.md`, `README.md`, `HUONG_DAN_SU_DUNG.md`, `docs/user-guide/*`.
   - Cài lại editable offline sau khi tăng version:
     ```powershell
     uv pip install --python .venv-windows\Scripts\python.exe --no-deps --offline --reinstall-package bcflow --editable .
     ```
4. Merge `--no-ff` vào `main` và chạy lại toàn bộ cổng kiểm thử sau merge (chỉ commit/tag/push khi người dùng duyệt).

---

## 2. Lệnh kiểm chứng bắt buộc & tiêu chí đạt

Chạy trong `.wt/bcflow--output-controls`:

```powershell
$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'
$env:PYTHONPATH = 'src'
.venv-windows\Scripts\python.exe -m pytest -q -p no:cacheprovider
uvx ruff check src app tests scripts
.venv-windows\Scripts\python.exe -B scripts/lint_harness.py
.venv-windows\Scripts\python.exe -B scripts/check_guardrails.py
```

- **Chú ý Windows:** chạy ngoài sandbox cho `test_guardrail_examples.py`, `test_web_app.py`, `test_web_config.py`.
- **Cấm tuyệt đối:** `ruff check --fix` toàn repo.
- **Tiêu chí đạt:** 100% pytest pass (0 failed), Ruff 0 lỗi, `lint_harness.py` 0 lỗi, `check_guardrails.py` 0 lỗi, `bcflow`/`bcflow.cli`/`bcflow.discovery` vẫn thuần stdlib, review chéo họ model đạt 0 blocker.

---

## 3. Các bẫy kỹ thuật cần tránh (Pitfalls)

1. **Tuyệt đối không `shutil.rmtree(output.path)` ở chế độ `flat`:** Streamlit lưu trạng thái tiến trình tại `outputs/.web-jobs/`; ghi đè chỉ ghi lại từng file đầu ra của lượt chạy.
2. **Giữ `bcflow`, `bcflow.cli`, `bcflow.discovery` thuần stdlib:** `tests/test_discovery.py` chặn mọi import nặng (`numpy`, `pandas`, `xarray`, `xsdba`).
3. **Tương thích lời gọi trực tiếp `write_manifest()`:** giữ sentinel `_UNSET` cho `qa_path` và mặc định `artifacts=None` để không phá vỡ các caller/test cũ không đi qua `write_run()`.
4. **Không tự sửa `src/bcflow/adjust.py` ngoài việc đính kèm metadata `method`/`post`:** tránh đụng vào luồng tính toán 1.675 dòng đã ổn định.
5. **Tên test cũ giả định không ghi đè:** `test_runs_never_overwrite_each_other` phải truyền rõ `layout="run_dir"`, và thêm test riêng kiểm chứng `layout="flat"` ghi đè tại chỗ nhưng giữ nguyên file không liên quan.
6. **Không thêm `try/except` trong `tests/` hoặc tầng thuần logic:** tuân thủ đúng 4 ranh giới trong [AGENTS.md](../../../AGENTS.md).
