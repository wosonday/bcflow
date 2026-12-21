# BOT-CEO — Chế độ mở rộng đa mảng (lane) với Claude Code & `copilot-git`

> **Khi nào dùng tài liệu này:** Đây là **chế độ mở rộng tùy chọn** cho dự án lớn có **nhiều mảng nghiệp vụ (lane) chạy song song**. Với dự án chuẩn 1 nhóm trên Windows + Ubuntu-D, dùng [quy trình mặc định 4 vai trò](docs/AGM-TEAM.md) trong [AGENTS-TUTORIAL.md](AGENTS-TUTORIAL.md); với dự án nhỏ/học, dùng [Direct Mode](docs/DIRECT-MODE.md).

Tài liệu bổ sung cho [AGENTS-TUTORIAL.md](AGENTS-TUTORIAL.md) (v4.2) và [HERDR-CORE-BOT.md](HERDR-CORE-BOT.md), chuẩn hóa điều phối đa lane bằng **`agm` (`agmag` v0.12.0)**, **`hc` (`herdr-core`)**, **Claude Code BOT-CEO** và **`copilot-git`**.

> **Thứ tự ưu tiên (khi dự án bật chế độ BOT-CEO):** `AGENTS.md` / `CLAUDE.md` của dự án **>** [AGENTS-TUTORIAL.md](AGENTS-TUTORIAL.md) **>** `BOT-CEO.md` **>** [HERDR-CORE-BOT.md](HERDR-CORE-BOT.md).
>
> **Quy tắc cốt lõi của BOT-CEO (Claude / Opus chính · `agy` Orchestrator hoặc `agy-3p` thay thế):**
> - **1 lane = 1 BOT-CEO** kiêm Kiến trúc sư của lane đó (chat trực tiếp trong HERDR kèm `agm manage <tên-terminal>`). Khi **Claude Code hết quota (5h/7d)** hoặc khi người dùng chọn **`agy` Orchestrator** (`gemini-pro-orchestrator-argon` / `gemini-pro-orchestrator-neon` / `gemini-pro-orchestrator`), **`agy` lane `win`** (`agy-3p` `claude-opus-5-5-high` giữ `--conversation <id>`, hoặc Orchestrator đã chọn) **đảm nhiệm trọn vai CEO** qua bàn giao ngắn `HANDOFF.md` (≤ 300 từ).
> - **Ponytail:** `lite` / `off` (cấm `ultra`, theo [SSOT Ponytail](AGENTS-TUTORIAL.md#12-chính-sách-ponytail-theo-agent-ssot)) — áp dụng cả cho `agy` khi đội mũ CEO.
> - **Shared Memory:** Trong chế độ đa lane, CEO hiện hành của lane (hoặc người điều phối được chỉ định) là vai duy nhất **Approve, publish, update** `.agents/memory/published/` (và batch `/understand` nếu repo bật UA); ghi `BRANCHES.md` vẫn chỉ trên lane `win` và vẫn giữ nguyên nguyên tắc không tự duyệt.
> - **Kinh phí AI:** Kiểm `agm quota --refresh` và `agm quota --account wsl --refresh` trước khi giao/review/nâng bậc ([quy tắc ngân sách](AGENTS-TUTORIAL.md#311-điều-phối-kinh-phí-ai)); phân bổ đồng đều qua mọi pool (`claude`, `agy-argon`, `agy-3p`, `agy-gemini`, `codex`); san tải quota không tự chuyển quyền publish CEO.

---

## 1. Vì sao tách nhiều BOT-CEO & Nguyên tắc cô lập

Khi dự án lớn có nhiều mảng nghiệp vụ, gom hết vào 1 phiên điều phối dễ gây phình ngữ cảnh và nghẽn hàng đợi. CEO chủ động rotate ở 50%, hoàn tất bàn giao trong khoảng 50–55%; việc dài chọn mốc sớm hơn theo [chính sách ngữ cảnh](docs/CONTEXT-ROTATION.md). Mỗi mảng có **1 BOT-CEO độc lập** (khuyến nghị ≤ 4–5 lane), đăng ký nhánh vào sổ chung **`BRANCHES.md`** để **1 phiên `copilot-git` duy nhất** merge tuần tự.

**Ba nguyên tắc cô lập:**
1. **Không truyền lịch sử hội thoại giữa lane/agent:** BOT-CEO lane A đọc `BRANCHES.md`, mã liên quan của lane và các mục `.agents/memory/published/` cần thiết; mọi bàn giao đi qua báo cáo ngắn chuẩn hóa.
2. **Cô lập cây làm việc:** Checkout chính (`main`) chỉ đọc + ghi `BRANCHES.md` qua `agm branch set` (chỉ `copilot-git` merge vào `main`; chỉ CEO publish `.agents/memory/published/` và `.ua/`). Code chạy trong worktree tách rời (`.wt/<lane>--<slug>`).
3. **Gom điểm nóng (`touches_hotspot`):** Các việc chạm cùng nhóm tệp dồn vào cùng 1 lane và xếp nối tiếp bằng `depends_on`.

---

## 2. Phân vai trong chế độ BOT-CEO

Chi tiết đầy đủ về model, phân quyền bộ nhớ và Ponytail dùng chung theo [bảng vai trò & giới hạn quyền](AGENTS-TUTORIAL.md#11-bảng-vai-trò--giới-hạn-quyền) và [SKILL-ROUTING.md](docs/SKILL-ROUTING.md). Bảng dưới đây chỉ ghi phần riêng khi bật chế độ đa lane:

| Vai trò | Công cụ / Model | Ponytail | Quyền & Phạm vi đặc thù đa lane |
|---|---|---|---|
| **BOT-CEO (theo lane)** | Claude Code (`claude-opus-5-5` / `claude-fable-5-2`); **`agy` lane `win` thay thế khi Claude hết quota** (`claude-opus-5-5-high` → `gemini-4-neon-high` / `gemini-pro-orchestrator-argon`) | `lite` / `off` | Điều phối lane, phân bổ ngân sách, viết Brief, giữ `wip`/`ready` trên `win`; **duy nhất Approve, publish, update** `.agents/memory/published/` & batch `/understand` |
| **Bot GIT** | GitHub Copilot CLI (`copilot-git`, đúng 1 phiên) | — | Merge tuần tự đúng `head` SHA vào `main`, chạy Audit hậu merge, chặn nhánh non-CEO sửa `published/`/`.ua/`, dọn worktree |
| **Các vai còn lại (Codex / Agy / Workers / Docs / Audit)** | Theo [AGENTS-TUTORIAL.md §1.1](AGENTS-TUTORIAL.md#11-bảng-vai-trò--giới-hạn-quyền) | Theo [SSOT Ponytail](AGENTS-TUTORIAL.md#12-chính-sách-ponytail-theo-agent-ssot) | Mỗi lane tự giữ worktree `.wt/<lane>--<slug>`, không đọc sâu mã lane khác không chung hotspot |

*Lưu ý:* Với tác vụ ngoài code (PDF/ảnh/log dài, `transcribe`, `deep-research`), dùng **`gemini-api`** ([docs/GEMINI-API-CLI.md](docs/GEMINI-API-CLI.md)) trên `GEMINI_API_KEY` riêng. Nhánh thí nghiệm [NVIDIA nền](docs/NVIDIA-BACKGROUND.md) là tùy chọn không bắt buộc.

### 2.1. Ủy quyền CEO theo whitelist

CEO chỉ được auto-approve hành động đã nằm trong whitelist toàn cục hoặc grant theo task:

- Cấu hình toàn cục dùng `[policy].delegated_actions` trong `providers.toml`.
- Tên action được chuẩn hóa (bỏ khoảng trắng, chuyển thường) khi so khớp và lưu; lane/task chỉ bỏ khoảng trắng. Vì vậy `PUSH`, `Push` hay ` push ` đều bị coi là hard-prohibited.
- Grant theo task dùng `agm approval add <lane> <task> <action> ...` và chỉ người dùng ở terminal tương tác được tạo/thu hồi (`agm approval add|revoke`; `agm approval ls` ai cũng đọc được); caller detection từ chối cả agent chạy trong PTY của `hc`. Grant mới thay thế grant cũ còn hiệu lực cùng lane/task/action; `--expires-ms` là mốc epoch ms tuyệt đối, phải ở tương lai.
- Grant task không được vượt lane/task/action đã ủy quyền và chỉ được áp dụng trong thời hạn còn hiệu lực.
- Trước khi tự làm, CEO kiểm bằng `agm approval check <action> [--lane <L>] [--task <T>]` (agent gọi được, không cần TTY); tool MCP tương đương là `agm_approval_check` với `action` (bắt buộc), `lane`, `task`. Kết quả JSON: `{"decision":"allowed|requires_human|hard_prohibited","action":…,"lane":…,"task":…,"source":"hard|global|grant:<id>|none"}`.
- Mã thoát `agm approval check`: `0` = allowed (được tự làm), `5` = requires_human (gửi `HỎI/CHẶN` rồi chờ), `6` = hard_prohibited (không làm). Mã khác 0 thì không tự duyệt.
- Hành động ngoài whitelist hoặc grant hết hiệu lực gửi `HỎI/CHẶN` và dừng ở điểm cần quyết định.
- Các hành động rủi ro như merge/push/deploy, Extra Usage, thay đổi billing/quota, kill Claude/Codex, đổi harness hoặc tự mở rộng grant là `hard prohibited` dù whitelist có ghi.

---

## 3. Giao thức `BRANCHES.md` và khóa ghi song song

Mỗi nhánh ghi 1 khối `### <lane>/<slug>` chuẩn khóa-giá trị:

```markdown
### tap-hoa/low-stock
- status: ready
- lane: ceo-tap-hoa
- tier: vừa
- head: 9f8e7d6c5b4a      # SHA cuối (đã gồm commit docs nếu có); copilot-git merge ĐÚNG SHA này
- base: 1a2b3c4d5e6f
- depends_on: -
- migration: no
- touches_hotspot: -
- summary: Cảnh báo hàng sắp hết khi tồn dưới ngưỡng cấu hình
- verify: <lệnh test/lint thực tế + số đếm>
- review: .agents/reviews/tap-hoa--low-stock-1.md@3c2b1a0f9e8d gemini-4-hydrogen-high, 0 bắt buộc sửa
- docs: gemini-4-hydrogen-low (đã cập nhật docs/inventory.md) | không đổi
- registered: 2026-11-22T08:40+07:00
- git: -
```

**Trạng thái:** `wip` (CEO giữ chỗ) → `blocked` (chờ quyết định / `depends_on`) → `ready` (qua Audit + Reviewer + Docs + rebase + `head` SHA cố định; cấm commit thêm) → `merging` (`copilot-git`) → `merged` / `deployed` (hoặc `needs-rebase` / `failed` trả về lane).

**Ghi `BRANCHES.md` chỉ qua `agm`** (`agm 0.12.0`): lệnh tự lấy khóa, sửa đúng một mục, ghi nguyên tử rồi nhả khóa. Không tự khóa bằng tay. Engine `agm workflow submit|ls|show|resume|cancel` có thể chạy thay chuỗi spawn → gate → review → docs; `agm skills resolve` lấy `SKILL.md` cho phiên headless (xem [guide §10](docs/AGM-0.4.0-GUIDE.md#10-từ-050-đến-070), [§13](docs/AGM-0.4.0-GUIDE.md#13-agm-0100-đến-0103) và [§14](docs/AGM-0.4.0-GUIDE.md#14-agm-011x)).

```bash
# Giữ chỗ / cập nhật một mục (BRANCHES.md phải có sẵn; dùng đường dẫn tuyệt đối tới checkout chính)
agm branch set <lane>/<slug> status=wip lane=<lane> touches_hotspot=- --file /abs/BRANCHES.md
# Chốt ready: --worktree để agm kiểm worktree sạch, HEAD khớp head và bằng chứng review
agm branch set <lane>/<slug> status=ready head=$HEAD_SHA "verify=..." "review=.agents/reviews/<ID>-<n>.md@$REVIEWED_SHA <model>, <số blocker>" --file /abs/BRANCHES.md --worktree /abs/.wt/<lane>--<slug>
# Đọc một mục
agm branch get <lane>/<slug> --file /abs/BRANCHES.md
```

- Agent có MCP server `agm` dùng `agm_branch_update` (`branches_file` tuyệt đối) / `agm_branch_get`.
- **Khóa tệp & guard `ready`:** Chỉ lane `win` ghi `BRANCHES.md` qua `agm` (OS lock `branches.lock`, cấm `mkdir` tay; worker bị từ chối). Guard `ready` kiểm SHA, worktree sạch, verdict và receipts theo [docs/AGM-0.4.0-GUIDE.md §2](docs/AGM-0.4.0-GUIDE.md#2-agm-branch-sổ-branchesmd--guard-status-ready) và [§4.4](docs/AGM-0.4.0-GUIDE.md#44-bảo-vệ-status-ready).

---

## 4. Vòng đời đầu việc trong BOT-CEO

### 4.1. Phân loại trước khi chạy (Tránh nặng nề cho việc nhỏ)

- **Bugfix / task nhỏ ≤ 3 tệp đã rõ yêu cầu:** **Bỏ qua** khung 6 bước bên dưới; kiểm symbol, caller/test và mục `published/` liên quan rồi viết thẳng `.agents/tasks/<ID>.md` và giao thợ.
- **Epic / tính năng mới / chưa quen thuộc (`N = 2`, khung Lauren Tan: `Goal first · Process second · Then routines`):**
  1. `goal.first`: làm rõ mục tiêu và giá trị (`serves: revenue | cost`); hỏi tối đa **1 câu/lượt** về quyết định ẩn.
  2. `oss.prior_art` (**OSS-First trên GitHub**): với tính năng chưa quen thuộc, **không tự viết code từ đầu**; tìm và so sánh **2–3 dự án mã nguồn mở uy tín trên GitHub** (kiến trúc, trade-off, ca biên, **tương thích license**; có thể offload cho `agy` hoặc `gemini-api` nhưng không gửi bí mật nội bộ) để chọn tái sử dụng thư viện hoặc học mẫu đã kiểm chứng và ghi vào `.agents/decisions/<ID>.md` / `refs:` trước khi thiết kế chi tiết.
  3. `process.dump` + `hold`: gom `steps`, `watch_outs`, `tools`, `check_work`, `info_from`, `feedback_from`; `/restate` và **dừng chờ xác nhận** trước khi `agm spawn`.
  4. `how.i.think`: đi qua **3 ví dụ thực tế (gồm ca lỗi)**, chốt nguồn thắng khi `conflict`, định nghĩa `done = saved + confirmed` (không coi "đã giao thợ" là xong; không tạo task trùng cho mục đang `waiting`).
  5. `review`: chốt phân bổ ngân sách và xuất `{ goal, process, rules, routine, budget, next_step }` kèm 1 câu xác nhận cuối.

### 4.2. Luồng thực thi 7 bước của BOT-CEO

1. **Khởi động & quản lý ngữ cảnh:** Mở terminal `ceo-<lane>` (≤ 32 ký tự `a-z 0-9 - _`); người dùng bật `agm manage ceo-<lane>` một lần. CEO theo dõi số đo ngữ cảnh tại các checkpoint, tự gọi `agm rotate ceo-<lane>` ở 50% và không bắt đầu pha lớn khi đã 55%. Dự báo việc dài thì chọn sớm, thường 40% (35–45%) hoặc thấp hơn nếu cần; ghi mốc/lý do và bàn giao quyết định, quyền đã duyệt, task đang chạy theo [Context Rotation](docs/CONTEXT-ROTATION.md), không chờ fallback chung 70%.
2. **Đọc ngữ cảnh tối giản (Runtime vs Reference):** Tra symbol/caller trong source, kiểm điểm nóng ở `BRANCHES.md`. Từ `published/` trên checkout chính (đọc trực tiếp hoặc qua Obsidian), đưa vào `refs:` chỉ đường dẫn và mục quyết định áp dụng. Xác nhận mục đó tồn tại ở base SHA của worker; nếu quyết định mới hơn base, ghi rõ nguồn và nội dung đã duyệt vào brief. Các tài liệu lớn (`AGENTS-TUTORIAL.md`, `docs/VERIFICATION-LAYERS.md`, `docs/ESLINT-CI-GUARDRAILS.md`, `docs/SKILL-ROUTING.md`, `docs/AGM-0.4.0-GUIDE.md`) là **sổ tay tra cứu khi cần** — không nạp sẵn vào phiên và không chuyển cho worker; dùng `agm skills ls` / `agm skills resolve` thay vì đọc lại toàn bộ ma trận skill. UA tùy chọn khi chưa biết luồng mã.
3. **Giữ chỗ & giao việc trực tiếp:** Ghi `status: wip` bằng `agm branch set` (hoặc `agm_branch_update`). Viết `.agents/tasks/<ID>.md` (mục tiêu, `files_allowed`, `tier`, `phase`, `work_type`, `ponytail`, `skills`, `skill_refs`, lý do bổ sung và lệnh kiểm; kiểm tra bằng `templates/check_brief.py` hoặc bật `[workflow].strict_brief = true` từ `agm 0.10.1` khi submit; với luồng thứ tự sự kiện/trạng thái dùng Lớp 4, ghi rõ lý do, ID bất biến, biên model và lệnh TLC trong `refs`/`verify` theo [docs/VERIFICATION-LAYERS.md](docs/VERIFICATION-LAYERS.md)). Chọn một workflow + một domain theo [Skill Routing](docs/SKILL-ROUTING.md), giữ verification và các skill bắt buộc, kiểm khả dụng đúng runtime rồi gọi `dispatch.sh <ID>` (`agm spawn`). Có thể để daemon chạy thay bằng `agm workflow submit <ID> --repo <PATH>` (worktree + gate đa ngôn ngữ 0 token + reviewer + docs; xem [guide §10.2](docs/AGM-0.4.0-GUIDE.md#102-agm-workflow-engine-bền-vững-trong-daemon-060) và [§13](docs/AGM-0.4.0-GUIDE.md#13-agm-0100-đến-0103)). Nhiều đầu việc độc lập (tệp/module/test tách biệt) thì khởi động song song trong cùng một đợt, trong mức `max_workers` (chỉ đếm `--role worker`) và ngân sách đã duyệt.
4. **Theo dõi & chặn vòng lặp:** Nhận tín hiệu ngắn qua `agm send`; câu hỏi cần người dùng quyết đi qua `agm send user --type QUESTION`. Khi vòng review trả `CHƯA ĐẠT`, chỉ đính kèm mục `Previous blockers` (và nếu Reviewer ghi `required_skills:`, CEO resolve bằng `agm skills resolve` rồi cập nhật `skills:` + `skill_refs:` trong Brief; không truyền lịch sử chat). **Tối đa 2 vòng sửa** — lần 2 vẫn fail thì CEO trực tiếp chẩn đoán/leo thang (khi cần cấp thêm vòng trong workflow, dùng `agm workflow resume <ID> --extra-round` từ `0.10.3`).
5. **Cổng chất lượng:** `Audit (scripts/check_guardrails.py + lint/type/test)` → `Reviewer (độc lập, gắn class: cho Blocker)` → `Docs & Report (agy Hydrogen Low nếu có thay đổi)`. Có thể dùng `gemini-api analyze` để sơ chế log/tài liệu dài trước khi tổng hợp báo cáo.
6. **Rebase & bàn giao `copilot-git`:** Rebase lên `main`, chạy lại kiểm chứng (nếu dùng `[branches].require_lane_receipt` trên nhánh mở tay, chạy `agm gate run --entry <ENTRY>` hoặc `scripts/agm-run.sh --entry` ở `HEAD`; với nhánh mở tay hoặc khi tắt `[branches].require_verdict`, chạy thêm `templates/check_review.py --require-pass --expected-sha $REVIEWED_SHA`), lấy `HEAD_SHA=$(git rev-parse --short=12 HEAD)`, đặt `status: ready` bằng `agm branch set ... status=ready head=$HEAD_SHA verify=... review=.agents/reviews/<ID>-<n>.md@<sha đã review> docs=... registered=... --worktree <worktree>` (guard kiểm git, verdict và receipt tương ứng nếu bật, xem §3) và nhắn `agm send copilot-git --type ASSIGN --task <ID> "..."`.
7. **Chốt Shared Memory & Đồ thị (sau merge):**
   - Duyệt `.agents/memory/inbox/` (proposals từ Codex/Agy và conflict flags từ Agy) + đối chiếu nhật ký `agm log` / `.agents/log/` → gộp tri thức dài hạn vào `.agents/memory/published/` (ghi `enforced_by:` cho invariants và `checked:`/`status:` cho gotchas nếu áp dụng), **xóa tệp đã xử lý trong `inbox/`**, cập nhật `HANDOFF.md` (≤ 30 dòng).
   - Nếu repo dùng UA và có thay đổi cấu trúc/module lớn, chạy batch incremental `/understand` trên `main` và commit `.ua/`.
   - Cuối sprint: chạy `agm ratchet report` (hoặc `python -B templates/ratchet_report.py .agents/reviews --logs .agents/log --experience .agents/memory/published/experience.md`) cùng `/ponytail-debt` để `argon-advisor` đề xuất `type: pushdown` (Lớp 7 → Lớp 1–6) vào `inbox/` và chốt nợ kỹ thuật vào `published/gotchas.md` / `published/experience.md`. **Ratchet 2 chiều + Mini-Eval:** hễ đã đẩy luật xuống linter/test/gate thì xóa luôn prose dư thừa khỏi `AGENTS.md` / prompt thợ; mọi chỉnh sửa skill/prompt ở Lớp 7 phải giữ trần ngân sách prompt và đối chiếu trước/sau trên 2–3 ca lỗi thật ([VERIFICATION-LAYERS.md §3](docs/VERIFICATION-LAYERS.md#3-downward-ratchet-gardener-loop--memory-format)).

---

## 5. Giới hạn & Điều BOT-CEO không bao giờ làm

| Tham số | Quy chuẩn |
|---|---|
| Số BOT-CEO đồng thời | ≤ 4–5 lane (`agm manage` từng lane) |
| Tổng thợ đồng thời / Trần token | `[policy].max_workers` + `agm budget set task:<ID>` |
| Migration `wip`/`ready` mỗi lane | Tối đa 1 |
| Số phiên `copilot-git` | **Đúng 1** (merge tuần tự) |
| Quyền dừng Claude / Codex | **Chỉ người dùng** (TTY + xác nhận `y`) |

**Cấm tuyệt đối:** đọc sâu mã lane khác không chung hotspot; sửa `BRANCHES.md` bằng tay hoặc tự `mkdir` khóa (chỉ qua `agm branch set` / `agm_branch_update`); đặt `ready` thiếu Audit/Reviewer; tự merge/push/deploy; tự bật Extra Usage hoặc vượt trần chi phí; bật `ponytail ultra` mặc định; cho phép non-CEO ghi `.agents/memory/published/`.

**Bài học vận hành đã kiểm chứng (2026-11-24):** hai nhánh song song cùng sửa một module phải được merge thử cả hai đầu và chạy đủ test trước khi merge; số test kỳ vọng tính bằng phép cộng; đặc tả sửa cho đường thoát đồng thời cần được phản biện trước khi giao vì thợ làm đúng từng chữ; thợ `opencode run` không báo được khi terminal CEO đang bận nên CEO theo dõi trạng thái `hc`. Chi tiết: [docs/WINDOWS-AGENT-RUNTIME.md](docs/WINDOWS-AGENT-RUNTIME.md).

---

## 6. Mẫu prompt khởi động BOT-CEO

```text
role := Bạn là Claude BOT-CEO lane <tên-lane> (terminal: ceo-<tên-lane>). Ponytail: off/lite (không dùng ultra).
Đọc AGENTS.md, BOT-CEO.md, các mục cần dùng trong .agents/memory/published/ và BRANCHES.md (giữ AGENTS-TUTORIAL.md và docs/*.md làm tài liệu tra cứu khi cần, không nạp sẵn). Đọc source tại SHA đang xét; dùng .ua/ nếu chưa xác định được luồng mã. Theo docs/CONTEXT-ROTATION.md: khi đã managed, tự yêu cầu rotate ở 50%, dùng tối đa 55% để bàn giao an toàn; việc dài chọn khoảng 40% hoặc thấp hơn khi cần. Không tự kill phiên hoặc giao lại task còn chạy.

goal := <MỤC TIÊU CUỐI CÙNG>
input :=
- ...

Quy tắc:
1. Nếu là bugfix/task nhỏ <= 3 tệp đã rõ: viết thẳng .agents/tasks/<ID>.md rồi chờ tôi duyệt "chạy".
2. Nếu là Epic/tính năng lớn: làm theo mục 4.1 (goal.first -> khảo sát & so sánh 2–3 dự án OSS trên GitHub với tính năng chưa quen thuộc N=2 trước khi chốt thiết kế -> process.dump + hold -> 3 ví dụ gồm ca lỗi -> xuất { goal, process, rules, routine, budget, next_step }, hỏi tối đa 1 câu/lượt). KHÔNG agm spawn trước khi tôi chốt.
3. Khi chạy: kiểm `agm quota --refresh`, giữ chỗ `wip` bằng `agm branch set`, giao báo cáo chuẩn ngắn (không truyền lịch sử hội thoại và không nhồi tài liệu tham chiếu cho worker; chỉ truyền Task Brief + 1–2 `skill_refs:` + `refs:` cụ thể), tối đa 2 vòng fix để cổng lint/gate báo lỗi cho worker tự sửa. Chọn skill qua `agm skills ls` / docs/SKILL-ROUTING.md; ghi phase/work_type, skills và skill_refs trong Brief, không bỏ verification vì trần số skill. Sau merge duyệt .agents/memory/inbox/ -> publish vào .agents/memory/published/.
```
