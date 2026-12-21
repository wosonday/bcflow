# Chỉ dẫn làm việc với đội agent (phiên bản 4.2: Quy trình 4 vai trò + Shared Memory + Ponytail + OpenCode Free + Codex + Agy + agm)

> **Thứ tự ưu tiên (cao xuống thấp):** `AGENTS.md` / `CLAUDE.md` của dự án **>** `AGENTS-TUTORIAL.md` (quy tắc cứng, quyền & cổng) **>** [docs/AGM-TEAM.md](docs/AGM-TEAM.md) (mặc định 4 vai trò Windows/WSL) **>** [HERDR-CORE-BOT.md](HERDR-CORE-BOT.md) (hạ tầng `agm`/`hc`). Chi tiết từng công cụ nằm ở [docs/README.md](docs/README.md).
>
> **Ba chế độ vận hành rõ ràng (không dẫm chân nhau):**
> 1. **Mặc định — 4 vai trò Windows + Ubuntu-D ([docs/AGM-TEAM.md](docs/AGM-TEAM.md)):** **Opus** (`claude-opus-5-5` / `agy-3p` `claude-opus-5-5-high`) hoặc **`agy` Orchestrator** (`gemini-pro-orchestrator-argon` / `gemini-pro-orchestrator-neon` / `gemini-pro-orchestrator`) điều phối chính theo yêu cầu người dùng; **Codex Windows** (`openai/gpt-6.3-astra`) tích hợp, kiểm Windows/CI, giữ `BRANCHES.md` (`win`) và điều phối 1 luồng khi cần san tải quota; Codex WSL & `agy` effort `medium` lập trình bậc `vừa`/`mạnh`; Agy WSL rà độc lập (`Codex` chỉ đọc làm dự phòng khác họ); OpenCode Free (`opencode/deepseek-v4.1-flash-free`) làm `explore` và `worker-fast` (1–2 tệp lá có test).
> 2. **Tùy chọn — Direct Mode ([docs/DIRECT-MODE.md](docs/DIRECT-MODE.md)):** dự án nhỏ/học chỉ gồm người dùng + `agy` + `gemini-api` (giữ nguyên toàn bộ cổng tất định Lớp 1–6).
> 3. **Tùy chọn — Đa lane lớn ([BOT-CEO.md](BOT-CEO.md) + [docs/COPILOT-GIT.md](docs/COPILOT-GIT.md)):** khi có >1 mảng nghiệp vụ chạy song song; Claude Code làm BOT-CEO từng lane (duy nhất publish `published/`) và 1 phiên `copilot-git` merge tuần tự trên `main`.

---

## 1. Kiến trúc & Vai trò (Mặc định 4 vai trò)

```text
      HERDR / herdr-core (hc) + agm 0.12.0 (daemon, TUI, sổ sách, quota, MCP --role/--skills)
                                          │
                           Shared Memory (.agents/memory/)
                                          │
             ĐIỀU PHỐI (Opus hoặc agy Orchestrator theo yêu cầu · Codex Win tích hợp/kiểm Win/điều phối dự phòng)
             [Chế độ đa lane lớn: Claude BOT-CEO điều phối + copilot-git merge]
                                          │
          ┌───────────────────────────────┼───────────────────────────────┐
          ▼                               ▼                               ▼
   Codex WSL (Dev)                Agy (Dev medium / Review)       OpenCode Free
   - openai/gpt-6.3-astra         - Mid/Strong: effort medium     - explore (chỉ đọc)
   - wsl_agent.sh (secrets)       - Review: hydrogen/neon-high    - worker-fast (tệp lá)
   - Reviewer dự phòng khác họ    - Coord/Co-Arch: Opus/Orch Win  - Ponytail rút gọn
                                  - Docs: hydrogen-low/medium     - Chỉ dùng skill Brief giao
          └───────────────────────────────┼───────────────────────────────┘
                                          ▼
        CỔNG TẤT ĐỊNH (Lớp 1–6: Lint + check_guardrails.py + Test / Bombadil / TLA+ / Lean 4)
                                          ▼
        REVIEWER ĐỘC LẬP (Lớp 7: Agy WSL → Agy Win → Codex chỉ đọc → Claude Opus)
                                          ▼
        DOCS & BÁO CÁO (agy Hydrogen Low/Medium) → TÍCH HỢP (Codex Win hoặc copilot-git)
                                          ▼
        PUBLISH .agents/memory/published/ (Điều phối viên / Claude CEO; chỉ người dùng duyệt push/release)
```

### 1.1. Bảng vai trò & giới hạn quyền

| Cấp | Vai trò | Model / Công cụ | Quyền cốt lõi | Không được làm |
|---|---|---|---|---|
| 1 | **Điều phối & Tích hợp** | Theo yêu cầu người dùng: **Opus** (`claude-opus-5-5` / `agy-3p` `claude-opus-5-5-high` trên `win`) hoặc **`agy` Orchestrator** (`gemini-pro-orchestrator-argon`, `gemini-pro-orchestrator-neon`, `gemini-pro-orchestrator`); **Codex Windows** (`openai/gpt-6.3-astra`) tích hợp, kiểm Windows/CI, giữ `BRANCHES.md` (`win`) & điều phối 1 luồng khi cần san tải; đa lane: **Claude BOT-CEO** (`claude-opus-5-5` / `claude-fable-5-2`) + **`copilot-git`** (1 phiên) | Chia phạm vi (< ~400 dòng diff), giữ `BRANCHES.md` trên `win` (`agm branch set`), duyệt/publish `.agents/memory/published/` (chỉ 1 người giữ quyền theo phiên/task), tích hợp đúng `head` SHA & kiểm hậu merge | Sửa logic thay thợ đang chạy, bỏ qua Audit/Review, bật Extra Usage, tự `push`/`tag`/`deploy`; san tải quota không tự chuyển quyền publish CEO |
| 1–2 | **Antigravity (`agy`: `agy-gemini` + `agy-3p` + `agy-argon`)** | 2 lane `win`/`wsl`, nhóm hạn mức độc lập (chi tiết model tại [AGY-GEMINI-OPUS.md](docs/AGY-GEMINI-OPUS.md)): `win` tương tác (Opus High / `agy` Orchestrator điều phối hoặc Co-Arch, dev worktree); `wsl` headless (review chéo họ, dev Linux, docs) | Điều phối (khi người dùng chọn Opus/`agy` Orchestrator), triển khai bậc vừa/mạnh, rà độc lập khác họ model, **Propose / flag conflicts** vào `inbox/` & `.agents/reviews/` | Tự duyệt code cùng họ (`agy-3p` Claude ↔ `agy-gemini` Gemini ↔ Codex phải rà chéo); sửa `published/` khi không phải Điều phối viên/CEO hiện hành |
| 2 | **Codex WSL (Dev & Reviewer dự phòng)** | `openai/gpt-6.3-astra` (chạy native `gpt-6.3-astra` qua [`scripts/wsl_agent.sh`](scripts/wsl_agent.sh) `codex-impl` profile `secrets`, hoặc `codex` chỉ đọc `-p review`; **cấm `-s`/`--sandbox`**) | Lập trình bậc vừa/mạnh, fix sau 2 lần fail, chạy test Linux (ghi nhận số test skip và đối chiếu lại trên Windows); làm **Reviewer khác họ** khi Gemini hoặc `agy-3p`/Claude viết code | Tự duyệt code do Codex viết (đổi `win`↔`wsl` vẫn cùng họ); ghép `-s`/`--sandbox` làm tắt profile `secrets`; ghi trực tiếp `published/` |
| 2 | **Reviewer độc lập** | Mặc định **`agy` WSL** (`agy-gemini@wsl` hoặc `agy-3p@wsl` rà chéo khác họ; thứ tự fallback tại [OPENCODE-WORKERS-REVIEWER.md](docs/OPENCODE-WORKERS-REVIEWER.md)) → `agy` Win → **Codex chỉ đọc** → **Claude Opus** | Phiên mới chỉ đọc diff + task + log + caller/test; ghi `.agents/reviews/<ID>-<n>.md` kèm `class:` và tùy chọn `required_skills: <csv>` | Sửa mã sản phẩm; tự duyệt cùng họ model; dùng OpenCode Free làm Reviewer |
| 3 | **Docs & Báo cáo cuối** | `agy`: `gemini-4-hydrogen-low` (báo cáo/docs ngắn), `gemini-4-hydrogen-medium` (docs dài) | Cập nhật docs + `.agents/reports/<ID>.md` sau Reviewer | Sửa code nghiệp vụ |
| 3 | **OpenCode Free Worker & Explore** | `opencode/deepseek-v4.1-flash-free` (`explore`, `worker-fast`) | Tra caller/tóm tắt log (`explore`); sửa 1–2 tệp lá có lint/test sẵn (`worker-fast`), chỉ dùng skill trong Brief, ghi `skills_applied:` vào `.agents/log/<ID>.md` | Làm tác vụ `vừa`/`mạnh`, tự nạp skill ngoài Brief, lách CI, sửa `BRANCHES.md` / `published/` |
| 4 | **Audit (Lớp 1–6)** | **script/CI** (`agm gate run`, `scripts/check_guardrails.py`, ESLint/Ruff/Clippy, test, và opt-in Bombadil / TLA+ / Lean 4) | Kiểm tất định 0 token trước Reviewer | Sửa mã sản phẩm hoặc để LLM tự chứng nhận pass thay công cụ |

*Công cụ bổ trợ tách quota:* **`gemini-api`** ([docs/GEMINI-API-CLI.md](docs/GEMINI-API-CLI.md)) chạy trên `GEMINI_API_KEY` riêng để đọc PDF/ảnh chụp màn hình/log dài (`analyze`), `transcribe`, `image` và `deep-research` nền; kết quả chỉ tham khảo, không thay thế Audit/Reviewer. Nhánh thí nghiệm **NVIDIA nền** đã chuyển thành tùy chọn không bắt buộc ([docs/NVIDIA-BACKGROUND.md](docs/NVIDIA-BACKGROUND.md)).

### 1.2. Chính sách Ponytail theo Agent (SSOT)

Áp dụng [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) — mọi guide khác trỏ về bảng này, không chép lặp:

| Agent | Mức Ponytail | Lý do |
|---|---|---|
| **Điều phối / Kiến trúc (Claude CEO, Agy Co-Arch, Codex planning)** | `off` / `lite` | Không thu hẹp không gian thiết kế và đánh giá phương án |
| **Codex Dev/Reviewer & Agy Dev/Reviewer** | `full` | Giữ sửa đổi tối thiểu, kiểm complexity & reuse |
| **OpenCode Free Workers** | Quy tắc rút gọn (5 dòng bên dưới) | Giữ prompt ngắn, khóa chặt phạm vi |
| **Toàn hệ thống** | **Cấm `ultra` mặc định** | Không tự chất vấn hoặc thu hẹp yêu cầu đã được duyệt |

**Quy tắc rút gọn cho Workers (5 dòng — nhúng vào prompt worker):**
1. **Khóa phạm vi & skill:** Chỉ làm đúng Task Brief, chỉ sửa `files_allowed` và chỉ dùng đúng `skills:` / `skill_refs:` được giao.
2. **Tái sử dụng, không viết thừa:** Đọc tệp mục tiêu trước khi sửa; tái sử dụng helper sẵn có thay vì thêm wrapper dùng một lần, mã chết hay nhánh suy đoán.
3. **Ranh giới `try/except` & không tắt lint:** Tuân thủ [docs/ESLINT-CI-GUARDRAILS.md](docs/ESLINT-CI-GUARDRAILS.md) (chỉ bọc tại 4 biên core, cấm trong logic thuần và trong test; gate chặn mọi chỉ thị tắt lint/sửa config).
4. **Đặt tên hàm chuẩn tiếng Anh:** Động từ hành động đứng đầu, đúng quy ước ngôn ngữ, tránh viết tắt mơ hồ ([chi tiết](docs/ESLINT-CI-GUARDRAILS.md#22-function-naming-conventions-all-languages)).
5. **Báo cáo trung thực:** Ghi `.agents/log/<ID>.md` gồm thay đổi, `skills_applied:`, lệnh kiểm + số đếm PASS/FAIL và phần chưa kiểm.

*Xử lý `shortcut:` của Ponytail:* Cuối sprint chạy `/ponytail-debt` cùng `agm ratchet report` để chốt nợ kỹ thuật vào `.agents/memory/published/gotchas.md`.

### 1.3. Skill, Khóa quyền đọc & Bậc thợ (SNC)

- **Nguồn chuẩn duy nhất:** [docs/SKILL-ROUTING.md](docs/SKILL-ROUTING.md) (ma trận workflow, rubric SNC `0–6`, quy tắc chọn domain và khóa skill).
- **Chỉ Architect / CEO / Reviewer chỉ định skill cho worker:**
  - Architect / CEO phân giải `skills:` → `skill_refs:` bằng `agm skills resolve` trước khi giao việc (kiểm bằng `templates/check_brief.py` hoặc `[workflow].strict_brief = true`).
  - Khi Reviewer trả `CHƯA ĐẠT`, được ghi `required_skills: <csv>` trong `.agents/reviews/<ID>-<n>.md` để điều phối viên phân giải vào Brief vòng sửa.
  - **Khóa 2 chế độ runtime:** (a) **MCP (`agm >= 0.11.2`)** dùng `agm mcp --role worker --skills <csv>`; (b) **Headless (`opencode run` / `agy -p`)** khóa quyền `"*": deny` chỉ cho `read` đúng `files_allowed`, Brief, `refs:` và `skill_refs:`.
- **Ánh xạ bậc SNC → model ([bảng hợp đồng `harness:routing`](docs/OPENCODE-WORKERS-REVIEWER.md)):**
  - `nhanh` (`SNC 0–1`, `C = 0`, 1–2 tệp lá có lint/test) → OpenCode Free (`opencode/deepseek-v4.1-flash-free`).
  - `vừa` (`SNC 2–3`, `C ≤ 1`, 3–5 tệp) → `agy` (`agy-gemini` `gemini-4-hydrogen-medium` hoặc **`agy-3p` `claude-sonnet-5-5-medium`** trên `win`/`wsl`) hoặc Codex WSL (`openai/gpt-6.3-astra`).
  - `mạnh` (`SNC 4–6`, `C = 2` / `touches_hotspot: true`) → **Codex** (`openai/gpt-6.3-astra`) và **`agy`** (`agy-gemini` `gemini-4-hydrogen-medium` / `gemini-4-neon-medium` hoặc **`agy-3p` `claude-sonnet-5-5-medium` / `claude-opus-5-5-medium`** trên `win`/`wsl`); cấm giao `worker-fast`.
- **7 lớp kiểm chứng & công cụ chuẩn hóa quy tắc (Lint, Bombadil, TLA+, Lean 4):** xem SSOT tại [docs/VERIFICATION-LAYERS.md](docs/VERIFICATION-LAYERS.md) và [docs/ESLINT-CI-GUARDRAILS.md](docs/ESLINT-CI-GUARDRAILS.md).

---

## 2. Tra mã, Bộ nhớ dùng chung & Bàn giao chuẩn hóa

### 2.1. Tra mã (Ưu tiên Source/Git; `.ua/` là tùy chọn)

- **Mặc định:** Đọc trực tiếp mã nguồn, caller và test ở đúng worktree và SHA đang xét bằng Git / `rg` / IDE.
- **Tham khảo mã nguồn mở (OSS-First) cho tính năng chưa quen thuộc (`SNC N = 2`):**
  - Không tự viết code từ đầu khi xây tính năng hoặc kỹ thuật chưa quen thuộc (bỏ qua với bugfix/sửa nhỏ `≤ 3` tệp hoặc mẫu `N = 0` đã có sẵn trong repo).
  - Ở pha `discovery` / `system-design` / `planning`, Điều phối viên / Kiến trúc sư (Opus, Claude CEO, `agy` Orchestrator; có thể offload bước khảo sát sang `agy` hoặc `gemini-api` mà không gửi mã/bí mật nội bộ) tìm kiếm và so sánh **2–3 dự án mã nguồn mở uy tín trên GitHub** (kiến trúc, trade-off, ca biên, mức bảo trì, **tương thích license**), chọn tái sử dụng thư viện sẵn có hoặc học mẫu triển khai đã kiểm chứng thay vì tự nghĩ cách triển khai phức tạp rồi sửa lỗi vòng lặp, và ghi gọn quyết định vào `.agents/decisions/<ID>.md` hoặc trường `refs:` trong Task Brief trước khi giao việc.
  - Worker vẫn khóa phạm vi theo Brief, không tự lướt GitHub; mọi mã triển khai vẫn qua đầy đủ cổng tất định Lớp 1–6 và Reviewer độc lập Lớp 7.
- **Công cụ tùy chọn (không bắt buộc):**
  - **Understand-Anything (`.ua/`):** chỉ bật với codebase rất lớn khó lần luồng; luôn xác nhận lại bằng source ở SHA hiện hành. Workers không đọc thẳng `.ua/knowledge-graph.json`. Nếu dựng trong worktree, tuân thủ [bài học UA trong worktree](docs/WINDOWS-AGENT-RUNTIME.md#13-understand-anything-in-a-worktree-2026-12-07).
  - **Orca & Obsidian:** xem [hướng dẫn đối chiếu worktree và mở vault `.agents/memory`](docs/WINDOWS-AGENT-RUNTIME.md#12-orca-worktrees-and-the-obsidian-memory-vault).

### 2.2. Bộ nhớ dùng chung (`.agents/memory/`) & Phân quyền

```text
.agents/memory/
├── published/              # [CHỈ ĐIỀU PHỐI VIÊN / CLAUDE CEO PUBLISH] Tri thức chuẩn qua nhiều task
│   ├── decisions.md        # Quyết định kiến trúc (ADRs)
│   ├── invariants.md       # Bất biến (gắn enforced_by: lint|test|bombadil|tla+test|lean+test|review)
│   ├── gotchas.md          # Bẫy kỹ thuật, lỗi lặp lại (gắn checked: YYYY-MM-DD, status:)
│   └── experience.md       # (Tùy chọn) Bài học tiến hóa harness (EXP-xxx, TTL 30 ngày)
├── HANDOFF.md              # ≤ 30 dòng trạng thái dở dang cuối phiên
└── inbox/                  # [ĐỀ XUẤT & CỜ XUNG ĐỘT — XÓA NGAY SAU KHI XỬ LÝ]
    └── <ID>-<agent>.md     # type: proposal | conflict | pushdown
```

| Vai trò | Quyền | Đường dẫn được ghi |
|---|---|---|
| **Điều phối viên / CEO hiện hành (Opus hoặc `agy` Orchestrator theo yêu cầu; Codex Win khi được giao điều phối; Claude CEO ở chế độ đa lane)** | **Approve, publish, update** | `.agents/memory/published/**`, `.agents/memory/HANDOFF.md`, dọn `inbox/` (và `.ua/**` nếu repo bật UA) |
| **Codex WSL / Agy** | **Propose, review, flag conflicts** | `.agents/memory/inbox/<ID>-<agent>.md`, `.agents/reviews/<ID>-*.md`, `.agents/log/<ID>.md` |
| **Workers** | **Write task logs** | `.agents/log/<ID>.md` |

*Quy tắc 90/10:* Chỉ tạo tệp `inbox/` cho tri thức dùng lại qua nhiều task hoặc mâu thuẫn với `published/`. Hai môi trường `win` và `wsl` dùng chung `.agents/memory/` ([lane `win`/`wsl`](docs/WINDOWS-AGENT-RUNTIME.md#15-parallel-windows-and-wsl-lanes-win-and-wsl)).

### 2.3. Chuẩn hóa Bàn giao (Không forward lịch sử hội thoại)

Mọi bàn giao đi qua tệp `.agents/` (≤ 300 từ) + tin nhắn tín hiệu `agm send` (1–3 dòng):
- **Task Brief (`.agents/tasks/<ID>.md`):** `task_id`, `owner`, `tier`, `snc`, `phase`, `work_type`, `ponytail`, `skills`, `skill_refs`, `skill_reason` (nếu có), `files_allowed`, `refs`, `goal`, `out_of_scope`, `verify`, `Previous blockers` (khi sửa lại). Xem [mẫu Brief](docs/SKILL-ROUTING.md#5-task-brief-and-phase-changes).
- **Task Log (`.agents/log/<ID>.md`, chỉ thêm):** tóm tắt thay đổi (≤ 5 ý), tệp đổi, `skills_applied:`, lệnh kiểm + PASS/FAIL, phần chưa kiểm, tùy chọn `friction:` / `rework: <n>` (để `templates/ratchet_report.py --logs` tổng hợp), `Long-term finding` (nếu có).
- **Review Report (`.agents/reviews/<ID>-<n>.md`):** `Đối tượng: HEAD <sha>`, bằng chứng caller/test (hoặc link/lint với docs), `verdict` (`ĐẠT | CHƯA ĐẠT | CONFLICT`), từng Blocker kèm `file:line`, `class:`, hậu quả, cách sửa tối thiểu và tùy chọn `required_skills: <csv>`.
- **Chặn vòng lặp vô hạn:** Tối đa **2 vòng `CHƯA ĐẠT`** → vẫn lỗi thì **leo thang ngay về điều phối viên / người dùng**.

---

## 3. Kinh phí, Giao tiếp (`agm`) & Xoay vòng ngữ cảnh

### 3.1. Điều phối kinh phí AI

<a id="311-điều-phối-kinh-phí-ai"></a>

1. **Người dùng đặt trần và duyệt ngoại lệ; điều phối viên phân bổ** cho từng việc/lane, giữ dự phòng cho review/rework. Không tự bật **Extra Usage**, tăng trần hay dùng nguồn pay-as-you-go ngoài gói.
2. **Không đếm trùng hạn mức dùng chung:** nhiều lane chia sẻ cùng gói (Claude / Codex / `agy`) chỉ định 1 đầu mối theo dõi tổng đã dùng + dự phòng.
   - Dùng **OpenCode Free-Only** (`opencode/deepseek-v4.1-flash-free`) cho `explore` và tác vụ `nhanh` tệp lá (gói `opencode-go` đã hủy hẳn). Khi Free báo `429`/lỗi tool, dừng lượt, kiểm diff và chuyển sang `agy` effort `medium` hoặc `Codex` gốc trong ngân sách; tuyệt đối không bỏ hậu tố `-free`, và **không chạy Codex (`openai/*`) qua OpenCode**.
3. **Phân bổ đồng đều hạn mức trước mỗi đợt giao/review/nâng bậc:** chạy **`agm quota --refresh`** và **`agm quota --account wsl --refresh`** trên đủ mọi nhóm (`claude`, `codex`/`codex@wsl`, `agy-gemini`/`agy-gemini@wsl`, `agy-3p`/`agy-3p@wsl`, `agy-argon`/`agy-argon@wsl`), đồng thời giữ Extra Usage TẮT trên [OpenCode Console](https://opencode.ai/docs/zen/#free-models). Lọc quyền, nền tảng, SNC và tính độc lập họ model trước; với mỗi tài khoản thật lấy `% LEFT` thấp nhất giữa các cửa sổ áp dụng (không cộng hai client chung tài khoản; `stale`/thiếu coi là chưa rõ). Dưới **30%** ưu tiên san tải sang lane khác cùng model hoặc pool còn dư (san tải chỉ chuyển việc, không tự chuyển quyền CEO xuất bản); dưới **20%** giữ cho blocker.
4. **Ngưỡng ưu tiên & không bỏ review:** giữ phần còn lại cho việc ưu tiên và review/rework; **không bỏ review** để tiết kiệm chi phí. Cần tăng chi hỏi người dùng qua `agm send user --type QUESTION --task <ID> "..."`.
5. **Đối chiếu & an toàn dữ liệu:** không đưa khóa API hay ảnh chụp thanh toán vào repo; với `gemini-api` Free Tier không gửi `.env*` hay dữ liệu khách hàng thật.
6. **Không chạy Codex (`openai/*`) qua OpenCode:** xem lý do kỹ thuật và chính sách Free-Only tại [docs/CODEX-ENGINEERING.md](docs/CODEX-ENGINEERING.md#why-not-run-codex-via-opencode-openai) và [docs/WINDOWS-AGENT-RUNTIME.md](docs/WINDOWS-AGENT-RUNTIME.md#2-opencode-run-is-non-interactive).

### 3.2. Giao tiếp `agm`, `BRANCHES.md` & Xoay vòng ngữ cảnh

- **Tin nhắn & MCP (`agm 0.12.0`):** `agm send <đích> --type ASSIGN|REPORT|ERROR|QUESTION|BLOCKED|PASS|FAIL --task <ID> "<1–2 câu; xem tệp>"`. Quản lý/review dùng `agm mcp`; worker dùng `agm mcp --role worker --skills <csv>` (hoặc CLI `agm send`). Chi tiết tại [docs/AGM-0.4.0-GUIDE.md](docs/AGM-0.4.0-GUIDE.md).
- **Ghi `BRANCHES.md`:** chỉ trên lane **`win`** qua `agm branch set` / `agm_branch_update` (OS file lock `branches.lock`, cấm `mkdir` khóa tay; worker bị từ chối).
- **`agm spawn` thoát mã 3:** terminal đã mở nhưng chưa nhận brief (xem `agm inbox` mục `brief_failed`); không dọn worktree, không spawn lại.
- **Xoay vòng ngữ cảnh:** xem SSOT tại [docs/CONTEXT-ROTATION.md](docs/CONTEXT-ROTATION.md) (CEO/Codex High chủ động gọi `agm rotate` ở 50%, tối đa 55% để bàn giao; việc nặng chọn 40%; thợ OpenCode dùng `ctx_rotate = 70`; cấm tự kill Claude/Codex).
- **Kiểm git trước mỗi cổng:** `git status` sạch, `git diff --stat` khớp `files_allowed` + `.agents/log/<ID>.md`, commit bắt đầu bằng `<ID>:`, không chạm trái phép `published/` hoặc `.ua/`.

---

## 4. Cổng phát hành (đúng thứ tự)

1. **Commit trên worktree** (code + test + `.agents/log/<ID>.md` có `skills_applied:`).
2. **Audit tất định (Lớp 1–6):** chạy `agm gate run` (hoặc `agm workflow`) + `scripts/check_guardrails.py` (kèm `--check-test-try --check-try-boundary` với Python) + lint (`--max-warnings 0` / `-D warnings`) + typecheck + test 100% + công cụ opt-in nếu áp dụng (**Bombadil** cho UI stateful, **TLA+/TLC** cho thứ tự sự kiện/khóa, **Lean 4** cho chứng minh luật thuần; [docs/VERIFICATION-LAYERS.md §6](docs/VERIFICATION-LAYERS.md#6-verification--rule-formalization-tool-matrix-lint-bombadil-tla-lean-4)).
3. **Reviewer độc lập (Lớp 7):** đối chiếu diff/task/log tại đúng SHA, gắn `class:` cho mỗi Blocker (kiểm bằng `agm` `require_verdict` hoặc `templates/check_review.py`), tùy chọn ghi `required_skills: <csv>` nếu trả `CHƯA ĐẠT`. Tối đa 2 vòng `CHƯA ĐẠT`.
4. **Docs & Báo cáo cuối (nếu có thay đổi):** `agy` Hydrogen Low/Medium cập nhật docs + `.agents/reports/<ID>.md` và commit lấy `head` SHA cuối. Nếu đổi tệp ngoài `.agents/`, Reviewer duyệt lại SHA mới.
5. **Tích hợp trên `main`:** Codex Windows (chế độ mặc định 4 vai trò) hoặc `copilot-git` (chế độ đa lane) merge đúng `head` SHA, chạy lại Audit và dọn worktree/nhánh đã merge.
6. **Chốt tri thức:** duyệt `.agents/memory/inbox/` → publish vào `.agents/memory/published/` (xóa inbox), cập nhật `HANDOFF.md`.
7. **Phát hành:** chỉ người dùng phê duyệt `push`/`tag`/`deploy`.

*(Chi tiết guard `status: ready`, `require_verdict`, `audit_receipts` và `lane_receipts` của `agm 0.12.0` xem tại [docs/AGM-0.4.0-GUIDE.md §4.4](docs/AGM-0.4.0-GUIDE.md#44-bảo-vệ-status-ready).)*

---

## 5. Nhúng gọn vào dự án (`AGENTS.md` / `CLAUDE.md`)

**Không dán nguyên tài liệu này vào dự án.** Chép mẫu chuẩn ≤ 80 dòng từ [templates/AGENTS.md](templates/AGENTS.md) (khóa bởi `TPL001`).

## Nguồn tham khảo

- `agmag` (`agm` v0.12.0): https://github.com/wosonday/agmag/ · [docs/AGM-0.4.0-GUIDE.md](docs/AGM-0.4.0-GUIDE.md) · [docs/AGM-TEAM.md](docs/AGM-TEAM.md) · [BOT-CEO.md](BOT-CEO.md) · [HERDR-CORE-BOT.md](HERDR-CORE-BOT.md) · [docs/README.md](docs/README.md)
- Ponytail: https://github.com/DietrichGebert/ponytail
- herdr-core (`hc`): https://github.com/herdrdev/herdr-core
- Antithesis Bombadil: https://github.com/antithesishq/bombadil
- OpenCode Free & permissions: https://opencode.ai/docs/zen/#free-models · https://opencode.ai/docs/permissions
