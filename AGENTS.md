# AGENTS.md — Quy tắc dự án `bias-correction` (`bcflow`)

Tài liệu gốc điều phối & kỹ năng: [AGENTS-TUTORIAL.md](AGENTS-TUTORIAL.md), [BOT-CEO.md](BOT-CEO.md), [docs/README.md](docs/README.md), [docs/SKILL-ROUTING.md](docs/SKILL-ROUTING.md). Bộ nhớ chuẩn của dự án nằm tại `.agents/memory/published/` (`decisions.md`, `invariants.md`, `gotchas.md`).

## 1. Kiến trúc & phạm vi

- `src/bcflow/`: pipeline khoa học, CLI (`bcflow`), registry (`discovery.py`/`methods.py`), API (`service.py`, `results.py`, `cell.py`). Giữ `bcflow`, `bcflow.cli`, `bcflow.discovery` thuần stdlib (lazy import `numpy`/`pandas`/`xarray`/`xsdba`).
- `app/`: giao diện Streamlit cục bộ (`app/services/`, `app/ui/`, `app/app_pages/`), giao tiếp backend qua CLI `--json` với bộ giải mã JSON nghiêm ngặt (`allow_nan=False`).
- Biên JSON (`src/bcflow/cli.py`, `src/bcflow/writers.py`): mọi giá trị `NaN`/`Inf` trong `QACheck`/NDJSON phải chuẩn hóa thành `null` qua `sanitize_json()` và `allow_nan=False`; giữ nguyên `NaN` trong dữ liệu khoa học (`evaluate.py`, NetCDF).

## 2. Quy tắc viết code, đặt tên hàm & `try/except` tối giản

- **Đặt tên hàm chuẩn tiếng Anh (`snake_case`):** bắt đầu bằng động từ hành động rõ mục đích (`load_`, `validate_`, `run_`, `write_`, `calculate_`; hàm boolean dùng `is_`, `has_`, `can_`, `should_`); tránh viết tắt mơ hồ hoặc tên chung chung (`handle_data`, `do_work`, `process1`); không lặp tên module/class, phản ánh đúng số ít/số nhiều và dùng nhất quán bộ động từ sẵn có trong repo.
- **Hạn chế `try/except` nhất có thể** — không bọc phòng thủ tràn lan gây code rác và che khuất lỗi thật.
- **Chỉ dùng `try/except` tại 4 ranh giới core quan trọng:**
  1. I/O & phân tích dữ liệu ngoài (`config_loader.py`, `config_schema.py`, `results.py`, `service.py`, `app/services/config.py`).
  2. Cô lập lỗi theo biến/target hoặc bước đánh giá (`pipeline.py`, `writers.py`, `adjust.py`).
  3. Tương tác OS/tiến trình/tín hiệu (`cli.py` `KeyboardInterrupt`, `resources.py` đọc cgroup/RAM, `app/services/runner.py`, `app/services/_io.py`).
  4. Phân giải chuỗi đơn vị ở biên (`units.py`, `loaders.py`) và hiển thị lỗi an toàn trên UI (`app/ui/*`).
- **Cấm `try/except`** trong tầng thuật toán/tính toán (`native.py`, `evaluate.py`, `preprocess.py`, `cell.py`, `regrid.py`, `grouping.py`, `timeaxis.py`, `extract.py`, `coverage.py`): dùng kiểm tra điều kiện, `.get()` và để lỗi nổ sớm.
- **Trong `tests/`:** luôn dùng `pytest.raises(...)` để kiểm tra ngoại lệ; không dùng `try/except` trừ subprocess thuần stdlib (`tests/test_discovery.py`), `pytest.skip` theo quyền OS (`tests/test_web_results.py`), hoặc race tiến trình `psutil.NoSuchProcess` (`tests/test_web_runner.py`).

## 3. Môi trường, kiểm thử & lint

- Python **3.14+**: Windows dùng `$env:UV_PROJECT_ENVIRONMENT = '.venv-windows'`; WSL/Linux dùng `.venv` riêng, không dùng chung virtualenv giữa hai OS.
- Chạy test trong git worktree bắt buộc đặt `PYTHONPATH=src` và đối chiếu `bcflow.__file__` / metadata. Sau khi tăng version, cài lại editable offline:
  `uv pip install --python .venv-windows\Scripts\python.exe --no-deps --offline --reinstall-package bcflow --editable .`
- Kiểm thử bắt buộc:
  - Backend/đích: `.venv-windows\Scripts\python.exe -m pytest -q -p no:cacheprovider` (chạy ngoài sandbox cho `test_guardrail_examples.py`, `test_web_app.py`, `test_web_config.py` trên Windows).
  - Lint code: `uvx ruff check src app tests scripts` (bắt buộc đạt **0 lỗi** theo `[tool.ruff.lint]` trong `pyproject.toml`) — **CẤM** chạy `ruff check --fix` toàn repo (sẽ xóa `os` dùng để monkeypatch ở `app/services/config.py` và làm gãy re-export).
  - Lint tài liệu harness: `.venv-windows\Scripts\python.exe -B scripts/lint_harness.py`.

## 4. Phối hợp đa agent & Git

- Làm việc trong git worktree theo nhánh tính năng, merge `--no-ff` vào `main`, chạy lại toàn bộ test sau merge.
- Review chéo họ model (code Gemini viết -> Codex review và ngược lại). Trên Windows, chạy `codex exec -s danger-full-access` với stdin đóng và timeout; không tự `agm kill` phiên Claude/Codex.
- Non-CEO không sửa `.agents/memory/published/` hay `.ua/`; kiểm tra `gitCommitHash` của `.ua/` trước khi tin cậy; không tự `commit`, `tag` hay `push` khi chưa được người dùng duyệt.
