# `agm` 0.12.0 — Hướng dẫn vận hành hiện hành

> **Bản hiện hành:** **`agm` (`agmag`) v0.12.0** (schema SQLite **v15**). Tài liệu này chỉ giữ quy trình cài đặt, cấu hình và lệnh đang có hiệu lực. Toàn bộ lịch sử nâng cấp và các cơ chế cũ từ `0.4.0` đến `0.11.4` (khóa thư mục `mkdir` 60 s, `regate_after_docs` đã bỏ, chi tiết migration v6–v14) đã tách sang [archive/superpowers/agm-release-history.md](superpowers/agm-release-history.md).
>
> Thiết kế lịch sử gốc: [Phase 1](superpowers/plans/2026-11-22-agm-mcp-branch-phase1.md) · [Phase 2](superpowers/specs/2026-11-30-agm-phase2-workflow-design.md) · [Phase 3](superpowers/specs/2026-11-30-agm-phase3-skills-mcp-design.md) · [Phase 4](superpowers/specs/2026-11-30-agm-phase4-design.md#scope) · [Spec ready/lock](superpowers/specs/2026-12-08-agm-ready-verdict-and-lock-spec.md).

---

## 1. Cài đặt, Nâng cấp & Vòng đời Daemon

<a id="3-cài-đặt-hoặc-nâng-cấp"></a>
<a id="13-agm-0120-trên-windows-và-wsl"></a>
<a id="144-bản-0113"></a>
<a id="15-agm-0120"></a>

Trình tự nâng cấp: `agm daemon stop` → đóng `agm tui`/`agm board`/MCP client → sao lưu `providers.toml`, `daemon.json` và `agm.db` bằng SQLite backup API (kiểm `PRAGMA integrity_check` = `ok`, không ghép WAL/SHM giữa hai schema) → `cargo install --locked --path .` → `agm daemon --bg`. Xem thêm [lưu ý Windows](WINDOWS-AGENT-RUNTIME.md#14-upgrading-the-agm-daemon-on-windows).

```powershell
agm daemon stop
Get-Process agm -ErrorAction SilentlyContinue
cargo install --locked --path .
agm --version                   # agm 0.12.0
agm daemon --bg                 # tự nhớ interval tại AGM_HOME/daemon.json (mặc định 10 s)
agm daemon status --json
```

- **Khởi động lại nạp cấu hình:** `agm daemon restart [--timeout SECS] [--interval N]` (chỉ người dùng; từ chối `AGM_RUN_ID` và vai `worker`).
- **Tài khoản `win` + `wsl` (schema v15) trong `~/.agmag/providers.toml`:**

```toml
[accounts.win]
env = "windows"
tools = ["agy", "codex", "claude", "opencode"]

[accounts.wsl]
env = "wsl"
distro = "Ubuntu-D"
tools = ["agy", "codex"]
```

- Chạy **một daemon Windows** duy nhất quản lý DB chung. Kiểm tra bằng `agm daemon status --json`, `agm sys --check --json`, `agm scan --days 1`, `agm cost --by account`, `agm quota --refresh` và `agm quota --account wsl --refresh`. Quota tách riêng từng tài khoản và nhóm hạn mức: `codex`/`codex@wsl`, `agy-gemini`/`agy-gemini@wsl`, **`agy-3p`/`agy-3p@wsl`** (nhóm Claude độc lập trên `agy`), và `agy-argon`/`agy-argon@wsl`. Xem [quy trình 4 vai trò](AGM-TEAM.md).

---

## 2. `agm branch`: Sổ `BRANCHES.md` & Guard `status: ready`

<a id="44-bảo-vệ-status-ready"></a>
<a id="13-agm-0100-đến-0103"></a>
<a id="132-khóa-tệp-os-cho-branchesmd-0102"></a>

- **Khóa tệp cấp OS (`branches.lock`, `File::try_lock`):** kernel nhả khóa ngay lập tức (`0 s`) khi tiến trình chết; **cấm `mkdir`/`rmdir` khóa tay**. Lưu ý khóa Windows và WSL trên `/mnt/*` **không loại trừ nhau**: chỉ lane `win` ghi `BRANCHES.md`, lane `wsl` báo qua `agm.exe send`.
- **Ai được ghi:** terminal có `role = worker` bị từ chối. Tệp `BRANCHES.md` phải tồn tại sẵn (fail-closed, không tự tạo).

```powershell
# Đọc / giữ chỗ / chốt ready (luôn dùng đường dẫn tuyệt đối tới checkout chính)
agm branch get <lane>/<slug> --file D:\Project\repo\BRANCHES.md
agm branch set <lane>/<slug> status=wip lane=<lane> touches_hotspot=- --file D:\Project\repo\BRANCHES.md
agm branch set <lane>/<slug> status=ready head=$HEAD_SHA "verify=..." \
  "review=.agents/reviews/<ID>-<n>.md@$REVIEWED_SHA gemini-4-hydrogen-high, 0 blocker" \
  --worktree D:\Project\repo.wt\<slug> --file D:\Project\repo\BRANCHES.md
```

- **Guard `status: ready` (bắt buộc trên cả `status=ready` và khi đổi `head`/`review` của mục đã `ready`):**
  1. `head` là hex chữ thường 12–40 ký tự, có `--worktree`, worktree sạch, `HEAD` khớp `head`.
  2. `review=.agents/reviews/<ID>-<n>.md@<sha>` đã commit ở `HEAD`, nhắc 7 ký tự đầu `<sha>`, và từ `<sha>` tới `HEAD` không đổi tệp nào ngoài `.agents/`.
  3. Khi bật `[branches].require_verdict`: đọc tệp review, bắt buộc `ĐẠT`/`PASS` và Blocker `class:` hợp lệ.
  4. Nhánh chạy qua `agm workflow` đối chiếu thêm `audit_receipts` + `gate_sha` (mọi thay đổi ngoài `.agents/` phải đã chạy gate).
  5. Khi bật `[branches].require_lane_receipt` (mặc định `false`): nhánh mở tay không có lượt workflow cần biên nhận `lane_receipts` phủ `HEAD` tạo bằng `agm gate run --entry <ENTRY>`.

---

## 3. `agm mcp`: MCP Server, Lọc Vai Trò & Khóa Skill (`--skills`)

<a id="10-từ-050-đến-070"></a>
<a id="105-skills-over-mcp-070"></a>
<a id="11-agm-080-phase-4"></a>
<a id="143-bản-0112"></a>

- **Truyền tải:** JSON-RPC 2.0 đồng bộ qua stdin/stdout (stdout chỉ chứa JSON, log ra stderr). MCP luôn chạy với danh tính `agent` (không bao giờ dựng `Caller::User`; không có tool `kill`, `interrupt`, `manage`, `cleanup`, `reply`, `done`).
- **Đăng ký nhanh:**
  - Claude Code (quản lý/review): `claude mcp add -s user agm -- agm mcp`
  - OpenCode **quản lý/review**: `{"mcp":{"agm":{"type":"local","command":["agm","mcp"]}}}`
  - OpenCode **worker (khóa vai + khóa đúng skill trong Brief)**: `{"mcp":{"agm":{"type":"local","command":["agm","mcp","--role","worker","--skills","<csv>"]}}}`
- **10 tool MCP (`tools/list`):**
  - **Mở cho mọi vai (kể cả `worker`/`explore`/`auditor`/`audit`):** `agm_send`, `agm_quota`, `agm_branch_get`, cùng `resources/*` (`skill://<name>/SKILL.md`, `skill://index.json`) và `prompts/*`.
  - **Chỉ mở cho quản lý/review (ẩn và từ chối với vai bị hạn chế):** `agm_inbox`, `agm_ps`, `agm_spawn`, `agm_branch_update`, `agm_approval_check`, `agm_workflow_submit`, `agm_workflow_status`.
- **Khóa skill cho worker (`--skills a,b`):** chỉ phục vụ đúng các skill liệt kê cộng `agm-worker-protocol`; yêu cầu đọc skill ngoài danh sách trả lỗi như không tồn tại; tên ngoài danh mục thoát mã 2. Phiên headless không dùng MCP tra bằng `agm skills ls` / `agm skills resolve <csv>`.
- **Kỹ năng built-in (`[skills].builtin = true`):** `agm-worker-protocol`, `agm-reviewer-protocol`, `agm-branch-ready-protocol`. Cấu hình thư mục skill qua `[skills] paths = ["…"]` trong `providers.toml`.

---

## 4. `agm workflow`, `agm gate run`, `agm run` & `agm ratchet report`

<a id="102-agm-workflow-engine-bền-vững-trong-daemon-060"></a>
<a id="12-agm-090"></a>
<a id="12-agm-011x-đợt-3"></a>
<a id="14-agm-011x"></a>

### 4.1. Durable Workflow Engine (`agm workflow`)
- Lệnh: `agm workflow submit <ID> --repo <PATH> [...]`, `ls [--all]`, `show <ID> [--json]`, `resume <ID> [--extra-round]`, `cancel <ID>`.
- Trạng thái: `queued` → `spawning` → `working` → `reviewing` → `docs_updating` → `ready` (rẽ nhánh `paused` / `needs_attention`).
- Gate 0 token tự động kiểm: worktree sạch, chống bypass lint đa ngôn ngữ (TS/JS, Python kể cả `setup.cfg`/`tox.ini`, Rust gồm multiline `#[allow]`/`#[expect]`), bảo vệ config lint/type/CI (gồm `.mypy.ini`, `pyrightconfig.json`), phạm vi `files_allowed`, rồi chạy `gate_cmd` với `[workflow].gate_shell`.
- Kiểm brief khi submit: `[workflow].max_brief_skills` (mặc định `3`) luôn chạy; bật `[workflow].strict_brief = true` để kiểm đủ trường bắt buộc + SNC tier.

### 4.2. Cổng lane thủ công (`agm gate run`)
- **Chỉ chạy qua CLI** (không có MCP tool; từ chối `AGM_RUN_ID` và vai `worker`):
  ```bash
  agm gate run --worktree <WT> --base <REV> --gates "<CMD>" [--shell bash|pwsh|sh|cmd] [--entry <REPO/SLUG>] [--task <ID>]
  ```
- Chạy guard chống bypass/sửa config + các lệnh gate phân tách bằng `;`, xác nhận `HEAD` không đổi và worktree còn sạch, rồi ghi `lane_receipts` khi có `--entry`. Mã thoát: `0` đạt, `1` guard/gate lỗi, `2` lỗi đầu vào/quyền.

### 4.3. Lượt chạy headless (`agm run`) & Báo cáo Ratchet
- `agm run start|finish|ls|show|prompt|cancel|check`: quản lý lượt chạy headless (khi có `AGM_RUN_ID`, `agm send parent` ghi tin không gõ vào terminal đang bận; `ls`/`show` tự xuất JSON khi pipe). Dùng `--retake-of <id> --note "…"` để chạy tiếp.
- `agm ratchet report [DIR] [--threshold 2] [--json]`: bản Rust thuần (không cần DB/Python) tổng hợp Blocker `class:` trong `.agents/reviews/` cho vòng lặp Downward Ratchet ([VERIFICATION-LAYERS.md §3](VERIFICATION-LAYERS.md#3-downward-ratchet-gardener-loop--memory-format)).

---

## 5. Sức khoẻ máy, Ngân sách, Quota & Dọn dẹp

<a id="145-bản-0114"></a>

- **Kiểm sức khoẻ trước spawn:** `agm sys --check [--samples N] [--json]` (thoát `0` ok/warn, `7` khi RAM/đĩa vượt `[policy].spawn_max_ram_pct` / `spawn_min_free_disk_gb`; chỉ người dùng TTY có `agm spawn --ignore-health`).
- **Ngân sách & chặn provider:**
  ```powershell
  agm budget set task:<ID> --soft 2000000 --hard 5000000
  agm budget set provider:codex:10080 --soft 80 --hard 95 --action block
  agm budget set provider:agy-3p:10080 --soft 80 --hard 95 --action block
  agm budget set provider:agy-3p@wsl:10080 --soft 80 --hard 95 --action block
  ```
  - `[policy].block_on_stale_quota` (mặc định `false`): bật `true` để chặn template spawn khi quota stale/thiếu (không chặn phiên kế nhiệm Claude/Codex đã `agm manage`).
  - `[policy].provider_wait_max_min` (mặc định `0` = chờ vô hạn): đặt hạn chờ khi provider bị block cho rotation/workflow.
- **Ẩn/xóa quota cũ:** `[policy].quota_retire_days` (mặc định `14`, `0` = luôn hiện). Xóa hẳn dữ liệu quota của provider đã ngừng dùng bằng `agm budget rm <scope>` rồi **`agm quota forget <provider>`** (chỉ người dùng qua CLI). Gói đã hủy (vd OpenCode Go): đặt thêm `[policy].opencode_quota_poll_min = 0` để daemon thôi gọi `opencode api …/usage/limits`; hạn mức `agy`/Codex dùng `agy_quota_poll_min`/`codex_quota_poll_min`. Daemon và `agm tui` chỉ đọc `providers.toml` lúc khởi động: chạy `agm daemon restart` và mở lại TUI.
- **Ủy quyền hành động:** `[policy].delegated_actions` + `agm approval add|revoke|ls|check` (thoát `0` allowed, `5` requires_human, `6` hard_prohibited; chỉ người dùng TTY được tạo/thu hồi grant).
- **Tìm nhật ký & dọn tin:** `agm log --grep <TEXT>` (FTS5 trigram cho chuỗi ≥ 3 ký tự, không phân biệt hoa thường Unicode) và `agm messages prune --older-than 7d [--dry-run]`.
- **An toàn tiến trình:** Linux dùng `pidfd` trước khi gửi `SIGKILL`; Windows ẩn cửa sổ console tiến trình con (`CREATE_NO_WINDOW`). Không đường lệnh nào tự dừng phiên Claude Code hay Codex của người dùng (trừ đúng tiến trình con `codex app-server --stdio` do `fetch_usage` tự mở nếu bị treo).
