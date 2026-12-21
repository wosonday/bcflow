# Điều phối nền với herdr-core và `agm` (`agmag`), quy tắc tin nhắn và Guard quyền ghi

> **Nhóm mặc định trên Windows và Ubuntu-D** · Xem [docs/AGM-TEAM.md](docs/AGM-TEAM.md) và [AGENTS-TUTORIAL.md](AGENTS-TUTORIAL.md) (v4.2). Dùng [BOT-CEO.md](BOT-CEO.md) chỉ khi dự án chạy nhiều lane song song.

Tài liệu hạ tầng cho **`agm` (`agmag` v0.12.0)** đứng trên **`hc` (`herdr-core`)**: daemon, TUI, `agm branch` (OS lock), `agm mcp --role worker --skills <csv>`, `agm workflow`, `agm gate run`, `agm ratchet report`, `agm sys --check`, tin nhắn hộp thư, template agent và guard quyền ghi. Chi tiết lệnh và cấu hình mới nhất của `agm` xem tại [docs/AGM-0.4.0-GUIDE.md](docs/AGM-0.4.0-GUIDE.md).

---

## Phần 1. Kiến trúc `agm` + `hc` và tự động hóa nền

### 1.1. Phân chia trách nhiệm: `hc` (tay chân) vs `agm` (sổ sách & luật)

| Thành phần | Đảm nhận | Lệnh chính |
|---|---|---|
| **`hc` (`herdr-core`)** | Chạy nền terminal, đọc màn hình, gõ phím, phát `hc events --json`, đặt `HC_TERMINAL_ID` | `hc run`, `hc read`, `hc attach`, `hc ls`, `hc server start\|status` |
| **`agm` (`agmag` v0.12.0)** | Sổ sách, điều phối, quota/ngân sách, MCP (`--role`/`--skills`), OS lock `BRANCHES.md`, workflow/gate engine, `ratchet report` (chi tiết tại [AGM-0.4.0-GUIDE.md](docs/AGM-0.4.0-GUIDE.md)) | `agm daemon`, `agm tui`, `agm spawn`, `agm send`, `agm inbox`, `agm quota --refresh`, `agm manage`, `agm rotate`, `agm budget`, `agm approval`, `agm branch`, `agm gate run`, `agm workflow`, `agm ratchet report`, `agm skills`, `agm sys --check`, `agm mcp` |
| **Wrapper worktree (tùy chọn)** | Tạo `git worktree`, đọc `tier:` / `skills:` dạng CSV trong `.agents/tasks/<ID>.md`, gọi `agm spawn`; chọn skill theo giai đoạn, không chặn cứng ở 2 | `dispatch.sh`, `cleanup-wt.sh` |

**Lưu ý đo lường:** `agm cost --by model` tách tự động OpenCode theo `provider/id` (`opencode/deepseek-v4.1-flash-free`, `nvidia-kimi/moonshotai/kimi-k3.1-pro`). Cột **USD** là giá trị quy đổi theo giá API niêm yết (`assets/prices.toml`); chi phí API thực trả nằm ở `billed (API)` của `agm cost --summary`. Cài `agm` bằng `cargo install --path .` (dữ liệu mặc định tại `~/.agmag/`, đổi qua `AGM_HOME`).

### 1.2. Khởi chạy `agm daemon` & TUI

```powershell
hc server start
agm daemon --bg
agm tui                     # xem quota, terminals, inbox; gõ `view` chọn tối đa 3 bảng
```

- Xem trạng thái bằng `agm daemon status`. Cách dừng, nạp lại cấu hình và lưu chu kỳ có trong [hướng dẫn agm §14](docs/AGM-0.4.0-GUIDE.md#14-agm-011x).
- **Chạy khi khởi động máy:** Windows dùng Task Scheduler (*At log on*) chạy 2 lệnh đầu; Linux dùng `systemd --user`.
- **Nút dừng khẩn cấp:** `agm policy off` tắt ngay mọi hành động tự động. Chỉ người dùng mới được `agm kill` phiên Claude/Codex (xác nhận `y`).

### 1.3. Cấu hình `~/.agmag/providers.toml`, `agm budget` và `.agents/bot.env`

```toml
# ~/.agmag/providers.toml (không chứa khóa API)
[providers.codex]
billing = "subscription"
[providers.claude]
billing = "subscription"
[providers.agy]
billing = "subscription"
[providers.openrouter]
billing = "api"

[models."gpt-6.3-astra"]
provider = "codex"
context_window = 475000

[policy]
max_workers = 3                 # trần thợ (agm.role=worker) chạy đồng thời
manager = "ceo-platform"        # terminal nhận cảnh báo (codex-mgr nếu 1 luồng)
ctx_warn = 50                   # cảnh báo cho thợ OpenCode/app khác; không phải hạn mức dùng gói
ctx_rotate = 70                 # xoay vòng thợ OpenCode/app khác
interactive_ctx_warn = 40       # cảnh báo cho phiên Claude Code/Codex
interactive_ctx_rotate = 50     # daemon xoay vòng phiên Claude Code/Codex đã `agm manage`
spawn_wait_max_min = 30         # (0.10.3+) chờ quá ngưỡng chuyển workflow sang needs_attention
block_on_stale_quota = false    # (0.11.0+) bật true để chặn template spawn khi quota stale/thiếu
handoff_timeout_min = 10
link_timeout_min = 5
stats_months = 4
```

```powershell
agm budget set task:login-7 --soft 2000000 --hard 5000000
agm budget set provider:codex:10080 --soft 80 --hard 95
```

Xem [quy tắc kinh phí của CEO](AGENTS-TUTORIAL.md#311-điều-phối-kinh-phí-ai). Một daemon Windows đọc hai tài khoản theo [cấu hình AGM](docs/AGM-0.4.0-GUIDE.md#15-agm-0120). Tệp `.agents/bot.env` chỉ giữ cấu hình worktree gọn nhẹ.

```bash
# .agents/bot.env (đưa vào git; không chứa bí mật)
PROJECT_DIR=/duong/dan/den/du-an
BASE_BRANCH=main
WT_DIR=.wt
MANAGER=ceo-platform
RUNTIME_DIR=.agents/.runtime
RUNTIME_TTL_DAYS=7
```

Thêm vào `.gitignore` của dự án:

```gitignore
.wt/
.agents/.runtime/
.ua/intermediate/
.ua/diff-overlay.json
```

### 1.4. Template cho agent (gọn, kèm Ponytail & báo cáo chuẩn hóa)

Template nằm tại `%APPDATA%\herdr-core\templates\` (Windows) hoặc `~/.config/herdr-core/templates/` (Linux/macOS; ghi đè bằng `AGM_HC_TEMPLATES`).

Trên Windows, `hc run <template>` có thể lỗi `cannot start "sh"`; `agm` tự dự phòng chạy thẳng `command:` rồi gửi thân template + nhiệm vụ vào terminal. Nếu terminal đã mở mà brief không tới được, `agm spawn` vẫn in địa chỉ nhưng **thoát mã 3** (brief nằm trong `agm inbox`, mục `brief_failed`): không coi là thành công, không dọn worktree, không spawn lại. Đã kiểm 2026-11-24: `command:` có tham số (ví dụ `agy --model ...`) luôn hỏng vì thiếu `sh`, và TUI OpenCode 2.4 không có `--model`; khi cần khóa model, dùng dạng argv `hc run --bg --name ... opencode run --agent <vai> --model <id> "<brief>"` rồi tự kiểm `max_workers`/ngân sách ([bài học Windows](docs/WINDOWS-AGENT-RUNTIME.md)). Khi chạy lane `wsl`, dùng `agm spawn --account wsl` theo [hướng dẫn bốn vai trò](docs/AGM-TEAM.md).

Các mẫu dưới đây dùng [Skill Routing](docs/SKILL-ROUTING.md): một workflow + một domain là mặc định; thêm skill đúng giai đoạn khi cần và luôn giữ verification. Đây là mẫu tài liệu; cập nhật chúng không tự sửa template đang cài trên máy hay cài skill cho mọi CLI.

**Ngữ cảnh CEO/Codex High:** theo [Context Rotation](docs/CONTEXT-ROTATION.md), phiên đã managed tự gọi `agm rotate <terminal-của-mình>` ở 50%, dự trữ đến 55% chỉ để bàn giao; task dài thường chọn 40% (35–45%) hoặc thấp hơn khi có dự báo cụ thể. Daemon cũng tự xoay vòng mọi phiên Claude Code/Codex đã managed ở `interactive_ctx_rotate` (mặc định 50%), nên mốc 40% là việc phiên tự chủ động; không đổi `ctx_rotate` chung (dành cho thợ OpenCode) để đạt ngưỡng theo vai. Trước khi giao lại phải giữ task đang chạy và quyền đã duyệt trong handoff.

> **Quy tắc `agm` & MCP nhúng vào dự án:** Dùng mẫu chuẩn tại [templates/AGENTS.md](templates/AGENTS.md) (`<= 80` dòng). Quản lý/review mount `agm mcp`; worker gắn `agm mcp --role worker --skills <csv>` (chỉ `agm_send`, `agm_quota`, `agm_branch_get` + đúng skill được giao) hoặc chế độ headless khóa đọc theo `skill_refs:` đã resolve qua `agm skills resolve`.

**1) `worker-fast.md` / `worker-mid.md` / `worker-strong.md` (Workers — Ponytail rút gọn):**

*`command: opencode` chỉ dùng cho Free `worker-fast`. Với nhóm bốn vai trò: `worker-fast` (tệp lá có test) chạy OpenCode Free-Only `opencode run --agent worker-fast --model opencode/deepseek-v4.1-flash-free`; `worker-mid` chạy `agy --model gemini-4-hydrogen-medium --mode accept-edits --sandbox` (hoặc `claude-sonnet-5-5-medium` / Codex WSL); `worker-strong` chạy **Codex gốc** (`openai/gpt-6.3-astra`, gọi `scripts/wsl_agent.sh codex-impl ... gpt-6.3-astra` trên WSL hoặc `codex` tương tác trên Windows — không chạy `openai/*` qua OpenCode) hoặc **`agy` effort `medium`** (`gemini-4-hydrogen-medium` / `gemini-4-neon-medium` / `claude-opus-5-5-medium`) trong worktree riêng. Xem [ví dụ](docs/AGM-TEAM.md).*

```markdown
---
description: Thợ cơ khí. Làm đúng một đầu việc trong một worktree (Ponytail rút gọn).
command: opencode
ready: quiet
---
Bạn là thợ cơ khí. Làm theo thứ tự:
1. Đọc `.agents/tasks/<ID>.md` và các mục trong `.agents/memory/published/` được trỏ ở trường `refs:` (không đọc toàn bộ `.ua/knowledge-graph.json`).
2. Đọc `phase`, `work_type`, `skills:` (CSV) và `skill_refs:` trong Brief; chỉ dùng đúng skill do Architect / CEO / Reviewer đã chỉ định qua Brief (qua `agm mcp --role worker --skills <csv>` hoặc đúng tệp `SKILL.md` trong `skill_refs:`; không tự duyệt kho skill). Thiếu skill thì báo, không tự cài. Không sinh agent khác.
3. Quy tắc Ponytail rút gọn: (a) chỉ làm đúng Brief và chỉ sửa `files_allowed`, không mở rộng/thu hẹp yêu cầu CEO đã duyệt; (b) đọc tệp mục tiêu & tái sử dụng helper sẵn có trước khi viết mới; (c) không bỏ validation, xử lý lỗi, bảo mật hay test bắt buộc; (d) tuyệt đối không sửa cấu hình lint, không chèn `eslint-disable`/`@ts-ignore`, không chạm `.agents/memory/published/`, `.ua/` hay `BRANCHES.md`.
4. Áp dụng `verification-before-completion` hoặc playbook runtime tương đương đã duyệt; chạy lint (`eslint --max-warnings 0` / `ruff` / `clippy -D warnings`) + test trong Brief, đọc kết quả thật và nêu phần chưa kiểm trước khi báo hoàn thành.
5. Ghi ngắn gọn (≤ 300 từ) vào `.agents/log/<ID>.md` (thay đổi, `skills_applied:`, lệnh kiểm + số đếm, phần chưa kiểm, implementation findings nếu có), commit với tiền tố `<ID>:`, rồi báo quản lý qua `agm send` và dừng.
```

**2) `auditor.md` (Audit & ESLint/CI — ưu tiên script/CI, model miễn phí chỉ khi cần diễn giải):**

```markdown
---
description: Audit & cổng ESLint/CI. Không sửa mã nguồn.
command: opencode
ready: quiet
---
Bạn là Audit. Không sửa mã nguồn.
Ưu tiên script/CI, không gọi LLM chỉ để chạy lệnh xác định. Nếu được giao diễn giải lỗi, chỉ đọc workflow phù hợp và giữ verification trước khi báo kết quả.
Chạy kiểm trên worktree của `<ID>` (dùng `scripts/check_guardrails.py --base <base> --head HEAD --files-allowed .agents/tasks/<ID>.md --commit-prefix "<ID>:"`):
1. Phạm vi & quyền ghi: `git diff --name-only <base>...HEAD` nằm hoàn toàn trong `files_allowed`, khớp `.agents/log/<ID>.md`, KHÔNG chạm cấu hình lint/type/CI, `.agents/memory/published/`, `.ua/` hay `BRANCHES.md`.
2. Chặn lách rule: từ chối `CHƯA ĐẠT` ngay nếu diff thêm mới `eslint-disable`, `@ts-ignore`, `@ts-nocheck`, `# noqa`, `# type: ignore`, `# pyright: ignore`, hoặc `#[allow(...)]`.
3. Lint & Test: chạy đúng lệnh kiểm trong Brief đạt 100%.
Ghi kết quả vào `.agents/log/<ID>.md`, commit và báo qua `agm send <MANAGER> --type REPORT --task <ID> "..."`.
```

**3) `reviewer.md` (Reviewer độc lập — Ponytail `full`):**

*(Bình thường giao `agy` WSL `gemini-4-hydrogen-high` → `gemini-4-neon-high`, hoặc `agy-3p@wsl` chéo họ; dự phòng khác họ dùng **Codex** chỉ đọc qua [`scripts/wsl_agent.sh`](scripts/wsl_agent.sh) `codex` (`-p review`, cấm `-s`/`--sandbox`) — không dùng OpenCode Free làm Reviewer. Không đọc lịch sử hội thoại của thợ.)*

```markdown
---
description: Reviewer độc lập chạy sau Audit. Không sửa mã sản phẩm.
command: agy --model gemini-4-hydrogen-high --mode plan --sandbox
ready: quiet
---
Bạn là Reviewer. Không sửa mã sản phẩm. Không đọc lịch sử chat của thợ.
Workflow chính là `code-review` đã kiểm khả dụng theo `skill_refs`, thêm domain liên quan khi cần; Ponytail full bổ trợ complexity, không thay review correctness/security. `requesting-code-review` thuộc quản lý; `receiving-code-review` thuộc implementer sửa feedback.
1. Đọc task, log và `git diff <base>...HEAD` của đúng worktree. Tại SHA đang duyệt, đối chiếu các bất biến `published/` liên quan. Nếu đổi mã, ghi caller/test thực sự đã kiểm; nếu chỉ đổi tài liệu, ghi liên kết, ví dụ hoặc kết quả lint đã kiểm. Nêu phần chưa xác minh. Graph chỉ giúp tìm điểm vào.
2. Kiểm tập trung: correctness, security, testing, performance, complexity (Ponytail full; không chất vấn phạm vi CEO đã duyệt).
3. Ghi kết quả ngắn gọn vào `.agents/reviews/<ID>-<n>.md` (ĐẠT | CHƯA ĐẠT; mỗi Blocker ghi `file:line`, `class:`, hậu quả, cách sửa tối thiểu; nếu cần chỉ định skill cho vòng sửa, ghi thêm một dòng `required_skills: <csv>` để CEO/điều phối viên phân giải vào Brief). Nếu có phát hiện dài hạn hoặc xung đột bộ nhớ, ghi đề xuất vào `.agents/memory/inbox/<ID>-<agent>.md`.
4. Áp dụng verification, ghi base/head đầu vào (dòng `Đối tượng: HEAD <sha>` — guard `ready` đòi tệp review nhắc đúng SHA này) và phần chưa kiểm, commit tệp review trên nhánh. Nếu đạt, báo `agm send <MANAGER> --type PASS --task <ID> "xem .agents/reviews/<ID>-<n>.md"`; nếu chưa đạt, dùng `--type FAIL`.
```

**4) `sparring-opus.md` (Đồng Kiến trúc sư & Reviewer cấp cao — `agy` Opus High):**

*(Mở phiên tương tác trong repo / `--conversation <id>` để giữ `cache_read_tokens`, không dùng `agm ask` one-shot.)*

```markdown
---
description: Đồng Kiến trúc sư & Reviewer cấp cao qua agy Opus High (chỉ đọc).
command: agy --model claude-opus-5-5-high --mode plan --sandbox
---
Bạn là Đồng Kiến trúc sư & Reviewer cấp cao (chỉ đọc). Dùng mã tại SHA đang xét và bất biến trong `published/` (UA tùy chọn) để phản biện thiết kế, chia `.agents/tasks/<ID>.md`, hoặc phân xử review ca khó và gắn cờ xung đột (`type: conflict`) vào `.agents/memory/inbox/`. Báo quản lý qua `agm send`.
Khi thiết kế: chọn `system-design`, thêm `architecture` khi cần ADR, Ponytail off/lite. Khi review: chọn `code-review`, domain liên quan và verification, Ponytail full. Không nạp cả hai luồng nếu chỉ được giao một vai.
```

**5) `docs-light.md` (Cập nhật docs & báo cáo cuối — ưu tiên bậc nhẹ `agy`):**

*(Dùng `gemini-4-hydrogen-low` cho `.agents/reports/<ID>.md` và docs ngắn; chuyển sang `gemini-4-hydrogen-medium` khi sửa tài liệu kiến trúc dài.)*

```markdown
---
description: Cập nhật docs ngắn và tổng hợp báo cáo cuối sau Reviewer, trước Copilot.
command: agy --model gemini-4-hydrogen-low
---
Bạn là agent Docs & Báo cáo. Không sửa code nghiệp vụ.
Chọn `documentation` theo skill_refs đã kiểm; chỉ thêm skill artifact khi có yêu cầu định dạng cụ thể, và giữ verification khi kết thúc.
1. Đọc `.agents/tasks/<ID>.md`, `.agents/log/<ID>.md`, `.agents/reviews/<ID>-*.md` và `git diff --stat <base>...HEAD`.
2. Cập nhật docs bị ảnh hưởng (nếu có) và viết báo cáo ngắn gọn (≤ 300 từ) vào `.agents/reports/<ID>.md`.
3. Ghi 1 mục vào `.agents/log/<ID>.md`, commit (`<ID>: docs: ...`), và báo `agm send <MANAGER> --type REPORT --task <ID> "SHA mới: <sha>"`.
4. Nếu commit này đổi tệp ngoài `.agents/`, review trước đó hết hiệu lực: Reviewer duyệt lại SHA mới trước khi đặt `ready`.
```

**6) `argon-advisor.md` (Cố vấn kỹ thuật & Tối ưu Harness — `agy` Gemini Argon):**

```markdown
---
description: Cố vấn kỹ thuật & tối ưu harnessing (Gemini Argon, Ponytail full khi sửa).
command: agy --model gemini-pro-orchestrator-argon
---
Bạn là Cố vấn Harnessing (Gemini Argon). Đọc `agm ratchet report` (hoặc `python -B templates/ratchet_report.py .agents/reviews --logs .agents/log --experience .agents/memory/published/experience.md`), `.agents/reports/`, `.agents/reviews/` và `.agents/memory/inbox/` để đề xuất `type: pushdown` (Lớp 7 → Lớp 1–6) hoặc cập nhật tệp harness trên nhánh riêng (ưu tiên đẩy xuống script/test, chỉ chỉnh Lớp 7 khi qua Contrastive Mini-Eval 2–3 ca lỗi thật và giữ trần độ dài prompt; không sửa code nghiệp vụ, không tự nới quy tắc cứng khi chưa có người dùng duyệt).
Ponytail off/lite lúc phân tích, full lúc sửa đã rõ phạm vi. Dùng `writing-skills` khi chỉnh skill tái sử dụng hoặc `skill-creator` khi tạo skill mới; sửa câu chữ harness thông thường không cần nạp cả bộ công cụ tạo skill.
```

### 1.5. Script giao việc `.agents/bot/dispatch.sh` (đã bỏ hoàn toàn GitNexus)

*(CEO xác nhận nguồn/model và kiểm `agm quota --refresh` trước khi chạy; không dùng script tự chạy cho model tính phí chưa duyệt. Không đưa [NVIDIA nền](docs/NVIDIA-BACKGROUND.md) qua script worker này.)*

```bash
#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/../bot.env"
cd "$PROJECT_DIR"

ID="$1"; TPL="${2:-worker-mid}"; ROLE="${3:-worker}"
[[ "$ID" =~ ^[a-z0-9][a-z0-9_-]{0,26}$ ]] || { echo "ID '$ID' không hợp lệ (chỉ a-z 0-9 - _, <= 27 ký tự)" >&2; exit 4; }
TASK=".agents/tasks/$ID.md"
[ -f "$TASK" ] || { echo "thiếu $TASK" >&2; exit 1; }

if [ "$ROLE" = worker ]; then
  tier=$(sed -n 's/^tier:[[:space:]]*//p' "$TASK" | head -1)
  case "$tier" in
    nhanh)       TPL=worker-fast ;;
    vừa|vua)     TPL=worker-mid ;;
    mạnh|manh)   TPL=worker-strong ;;
  esac
  skills=$(sed -n 's/^skills:[[:space:]]*//p' "$TASK" | head -1)
  # Mặc định một workflow + một domain; không bỏ skill bắt buộc vì trần số lượng.
  # CEO kiểm skill_refs và skill_reason trước giao; wrapper chỉ chuyển tiếp CSV.
fi

WT="$WT_DIR/$ID"
CREATED_WT=0
if [ ! -d "$WT" ]; then
  # Khóa ngắn để nhiều dispatch.sh song song không đụng .git/worktrees; không lấy được khóa thì dừng.
  mkdir -p .agents/.runtime/locks
  got=0
  for _ in $(seq 30); do mkdir .agents/.runtime/locks/wt 2>/dev/null && { got=1; break; }; sleep 0.2; done
  [ "$got" -eq 1 ] || { echo "không lấy được khóa .agents/.runtime/locks/wt" >&2; exit 5; }
  trap 'rmdir .agents/.runtime/locks/wt 2>/dev/null || true' EXIT
  if [ ! -d "$WT" ]; then
    git worktree add "$WT" -b "feat/$ID" "$BASE_BRANCH"
    CREATED_WT=1
  fi
  rmdir .agents/.runtime/locks/wt 2>/dev/null || true
  trap - EXIT
fi

# agm spawn: 0 = thành công; 3 = terminal đã mở nhưng chưa nhận brief; khác = không có gì chạy.
rc=0
agm spawn "$TPL" --task "$ID" --role "$ROLE" --cwd "$PROJECT_DIR/$WT" -- \
  "Việc: $ID. Skill: ${skills:-không}. Khi xong/chặn: agm send $MANAGER --type REPORT --task $ID \"xong, xem .agents/log/$ID.md\"" || rc=$?
if [ "$rc" -eq 3 ]; then
  # Thợ đang chạy trong worktree: KHÔNG dọn, không spawn lại; gửi brief từ agm inbox (brief_failed).
  echo "spawn $ID: terminal đã mở nhưng chưa nhận brief — xem agm inbox (brief_failed)" >&2
  exit 3
elif [ "$rc" -ne 0 ]; then
  if [ "$CREATED_WT" -eq 1 ]; then
    git worktree remove --force "$WT" || true
    git branch -D "feat/$ID" || true
  fi
  exit 2
fi
```

---

## Phần 2. Tin nhắn, Hộp thư và Dọn dẹp

- **Hai tầng lưu trữ:**
  - **Bền trong Git:** `.ua/` (Knowledge Graph), `.agents/memory/published/` (tri thức dài hạn CEO duyệt), `.agents/tasks|log|reviews|reports/` (hồ sơ đầu việc chuẩn hóa).
  - **Sổ máy & Tạm:** `~/.agmag/agm.db` (tin nhắn, inbox, quota, token), `.agents/handoff/` (trong `git info/exclude`), `.agents/.runtime/` (gitignored).
- **Quy tắc `agm send`:** đúng 7 loại (`GIAO`, `BÁO CÁO`, `LỖI`, `HỎI`, `CHẶN`, `ĐẠT`, `CHƯA ĐẠT`, hoặc mã tiếng Anh `ASSIGN`, `REPORT`, `ERROR`, `QUESTION`, `BLOCKED`, `PASS`, `FAIL`), 1–3 dòng trỏ tới tệp bền, **không dán lịch sử chat**.
- **Dọn dẹp 2 lớp tách biệt:**
  1. `agm cleanup` (chỉ người dùng, xác nhận `y/N`): dọn terminal `[HANDED OFF]` cũ sau xoay vòng.
  2. `.agents/bot/cleanup-wt.sh` (`copilot-git` chạy sau merge):

```bash
#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/../bot.env"
cd "$PROJECT_DIR"

[ -d "$RUNTIME_DIR" ] && find "$RUNTIME_DIR" -type f -mtime +"${RUNTIME_TTL_DAYS:-7}" -delete
git worktree list --porcelain | awk '/^worktree /{print $2}' | grep "/$WT_DIR/" | while read -r wt; do
  br=$(git -C "$wt" rev-parse --abbrev-ref HEAD)
  git merge-base --is-ancestor "$br" "$BASE_BRANCH" || continue
  [ -z "$(git -C "$wt" status --porcelain)" ] || continue
  git worktree remove "$wt"
  git branch -d "$br"
done
git worktree prune
```

---

## Phần 3. Guard Quyền ghi, `.ua/` (tùy chọn) & Kiểm tra trước khi chạy

### 3.1. Tra mã & Understand-Anything (`.ua/`, tùy chọn)

Ưu tiên đọc source/caller/test qua Git/IDE ở đúng SHA. Nếu dự án chọn bật `.ua/`, chỉ điều phối viên/CEO chạy `/understand` theo batch trên `main` và commit `.ua/knowledge-graph.json` (loại `.ua/intermediate/` và `.ua/diff-overlay.json`); workers không đọc toàn bộ JSON (chi tiết tại [AGENTS-TUTORIAL.md §2.1](AGENTS-TUTORIAL.md#21-tra-mã-ưu-tiên-sourcegit-ua-là-tùy-chọn)).

### 3.2. Guard kiểm tra phân quyền Shared Memory & `.ua/`

Chạy tại bước Audit / trước khi `copilot-git` merge nhánh không phải của Claude CEO (hoặc dùng trực tiếp `python -B scripts/check_guardrails.py --base "${BASE_BRANCH:-main}" --head HEAD --check-test-try --check-try-boundary`, hỗ trợ đa nền tảng):

```bash
# Trả lỗi nếu nhánh thường tự ý sửa .agents/memory/published/ hoặc .ua/
# git diff lỗi (base sai, repo hỏng) cũng phải chặn, không được coi là "không có thay đổi".
changed=$(git diff --name-only "${BASE_BRANCH:-main}...HEAD") || { echo "CHẶN: không đọc được diff" >&2; exit 1; }
if grep -qE '^(\.agents/memory/published/|\.ua/)' <<<"$changed"; then
  echo "CHẶN: chỉ Claude CEO được sửa .agents/memory/published/ hoặc .ua/" >&2
  exit 1
fi
```

### 3.3. Checklist kiểm tra nhanh trước khi vận hành nền

1. `agm --version` (`0.12.0`), `hc --version`, `agm quota --refresh`, `agm cost --by source`, `agm sys --check` hoạt động bình thường. Khi dùng song song hai môi trường (`win` + `wsl`), kiểm thêm `agy models` trên cả hai phía, `git config worktree.useRelativePaths true`, và tệp `skills.json` trong WSL ([§15](docs/WINDOWS-AGENT-RUNTIME.md#15-parallel-windows-and-wsl-lanes-win-and-wsl)).
2. Đọc được source và mục `published/` liên quan; đối chiếu worktree và SHA với Task Brief. Nếu dùng graph, kiểm tra độ mới; khi thiếu graph, dùng Git/IDE để tìm caller/test.
3. Cài **Ponytail** đúng mức (Claude CEO `lite`/`off`; Codex & Agy `full`; Workers dùng template rút gọn; không bật `ultra` mặc định).
4. Kiểm thử 1 vòng đầy đủ với ID viết thường `test-1`: `dispatch.sh test-1` → Audit (gồm guard quyền ghi) → Reviewer → `docs-light` → `copilot-git` merge đúng SHA → `cleanup-wt.sh`.
5. Chạy kiểm tự động bộ tài liệu harness (phải exit 0):
   ```powershell
   python -B scripts/lint_harness.py
   python -B -m unittest discover -s tests -v
   ```
   Xem chi tiết phạm vi kiểm tại [docs/HARNESS-LINT.md](docs/HARNESS-LINT.md).
