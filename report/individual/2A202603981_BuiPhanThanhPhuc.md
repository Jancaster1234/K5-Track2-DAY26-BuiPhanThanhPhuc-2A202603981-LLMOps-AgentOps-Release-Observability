# Báo cáo cá nhân · Day26 Release gate — BuiPhanThanhPhuc-2A202603981

> Mọi nhận định dẫn bằng chứng của chính lần chạy: trace id, version/digest, metric trong report, dòng audit.

## 1. Thông tin

- Họ tên: Bùi Phan Thanh Phúc
- MSSV (trùng `student.yaml`): 2A202603981
- Email: thanhphuccrkh@gmail.com
- Link repository: https://github.com/Jancaster1234/K5-Track2-DAY26-BuiPhanThanhPhuc-2A202603981-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-df5ee0b5dc` (20 ticket: T003, T005, T010, T011, T012, T013, T019, T020, T021, T024, T028, T031, T036, T040, T047, T048, T054, T056, T058, T059; 12 ticket cần `lookup_order`). Dataset peak: `ds-3f033488fb`.
- Hệ điều hành / Python: Windows 10 Pro 19045 / Python 3.11

## 2. CP1 — Trace agent ADK

| Example | Trace | Trace id | Bằng chứng |
|---|---|---|---|
| 1 — hello world + tool | span `say_hello` nằm dưới `agent_run [hello_agent]` (session `demo-session`) | `0607787b18e5607d92e09dc060a1a4f5` | `submission/evidence/cp1-trace-example1.png` |
| 2 — `hello-agent-request` | tag `google-adk`, `cookbook`; metadata `example = named-trace`; `attributes.langfuse.trace.name = hello-agent-request` (session `demo-session-2`) | `9baaae3f4872e5f65d9c25910f227d59` | `submission/evidence/cp1-trace-named.png` |
| 3 — `research-pipeline` | span riêng `researcher` → `writer`, mỗi span có token usage; `writer` đọc `{research_facts}` từ session state (session `pipeline-session`) | `5f9f2b3bc76dfa973a97865a7822c992` | `submission/evidence/cp1-trace-pipeline.png` |
| 4 — `adk-request` | score `user-feedback` = 1 (NUMERIC, "The answer was helpful.") | `193b968f303c38ba254a4bbd73b1e0c2` | `submission/evidence/cp1-trace-score.png` |

- Vì sao Example 2 phải dùng `run_async()`: `propagate_attributes(...)` đặt tên trace/tag/metadata vào **OpenTelemetry context hiện tại** (Python `contextvars`); span chỉ nhận attribute nếu được tạo trong đúng context đó. `runner.run()` chỉ là wrapper đồng bộ: trong `google/adk/runners.py` nó tạo **thread mới** và gọi `asyncio.run(...)` với event loop riêng, rồi chuyển event qua `queue.Queue`. Thread mới mặc định có contextvars rỗng, nên ở các bản ADK cũ (bản cookbook dùng) span trong thread đó mất `trace_name`/`tags`/`metadata`, thậm chí tách thành trace rời. ADK 2.16 tôi dùng đã vá bằng `contextvars.copy_context().run(...)`, nhưng đó chỉ là **bản chụp** context lúc thread khởi động, phụ thuộc phiên bản và không có trong tài liệu chính thức. `run_async()` chạy ngay trong coroutine hiện tại, cùng context với khối `with`, nên mọi span con chắc chắn kế thừa attribute. Bằng chứng: trace Example 2 `9baaae3f4872e5f65d9c25910f227d59` có `attributes.langfuse.trace.name = hello-agent-request` trên mọi span, 2 tag và metadata `example = named-trace` (ảnh `cp1-trace-named.png`); trace Example 1 `0607787b18e5607d92e09dc060a1a4f5` (gọi `run()`, không có `propagate_attributes`) mang tên mặc định của ADK.

## 3. CP2 — Release unit và baseline

- Digest của v1: `sha256:417e8368e80dc27a` (`status`: `production -> v1 sha256:417e8368e80dc27a`).
- Trường nào nằm trong digest, trường nào không, vì sao:
  - **Trong digest:** `model`, `params` (temperature, max_tokens), `prompt`, `tools` — mọi thứ quyết định hành vi của trợ lý. `compute_digest` lấy riêng các trường này, chuẩn hóa thành JSON `sort_keys=True` (sắp xếp key ở mọi cấp lồng nhau, separators cố định) rồi SHA-256, lấy 16 hex đầu. Thứ tự phần tử trong list `tools` được giữ vì là nội dung.
  - **Ngoài digest:** `name`, `description`, `commit_message`… chỉ mô tả, không đổi hành vi. Nếu đưa vào, sửa một chữ trong mô tả sẽ tạo "version mới" giả, làm nhiễu lịch sử và rollback.
- Metric baseline v1 (`submission/reports/eval-v1-417e8368.json`):

| score | category | priority | escalate | json_valid | tool_error | p95 | cost/item |
|---|---|---|---|---|---|---|---|
| 75.0% | 95.0% | 70.0% | **60.0%** | 100% | 0% | 1084 ms | $0.000065 |

- Field yếu nhất: **`escalate` (60%, sai 8/20)**. Prompt v1 chỉ có câu "escalate là true hoặc false", không có luật **khi nào** cần chuyển cấp, nên model đoán. Lỗi gồm cả báo động giả (escalate=true cho ticket thường) lẫn bỏ sót (ticket P1 không escalate). Lọc Langfuse theo version `v1-417e8368` (`submission/evidence/cp2-langfuse-filter-v1.png`):

| Ticket | Trace id | Gold | Output v1 | Sai ở đâu |
|---|---|---|---|---|
| T036 | `6add376fcb2a852e552fe4fc75a33d20` | hoan_tien / P2 / escalate=false | `"priority": "P2", "escalate": true` | báo động giả: ticket hoàn tiền thông thường bị chuyển cấp |
| T012 | `d822bb3e90d887a4fcdc9dbc8fbd9a18` | hang_hong / P1 / escalate=true | `"priority": "P3", "escalate": false` | bỏ sót: khách dọa phản ánh báo chí nhưng không escalate (và priority sai) |

  Các ticket khác sai escalate: T010, T019, T024, T040, T054 (`cd23ff276714e69c1bfdae0933e52636`), T056. Run baseline: `eval-main-7c8e536c` (session id trên Langfuse), version `v1-417e8368`.
- Sửa `v1.yaml` sau khi đăng ký: thử đổi `temperature: 0.2 → 0.3` rồi `eval --label production` → CLI từ chối: *"File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:f749318531a3be89 khác sha256:417e8368e80dc27a trong registry. Version là bất biến"*. Đổi `description` thì digest không đổi và eval chạy bình thường. Sau đó đã hoàn tác. Đây là hành vi đúng: nếu cho sửa tại chỗ, "v1" không còn chỉ đúng thứ đã chạy, rollback về v1 sẽ khôi phục một cấu hình chưa từng được eval — đúng sự cố tháng trước của LogiX-VN. Thay đổi phải thành version mới; chỉ nhãn `production` là di động.

## 4. CP3 — Eval gate

- Lần INCONCLUSIVE (`submission/evidence/cp3-gate-inconclusive.txt`):
  - `python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10.json`
  - `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10.json` → **INCONCLUSIVE**, exit 2, lý do `candidate: n=10 < min_samples=15`. Không check chất lượng nào được tính, dù chính bundle này là production. Đáng chú ý: trên 10 ticket đầu, score của **chính v1** chỉ 70.0% (priority 50%) so với 75.0% trên 20 ticket — nếu gate tin mẫu nhỏ, nó sẽ FAIL chính bản production chỉ vì nhiễu chọn mẫu (score_drop 0.05 > 0.02). Đó là lý do thiếu bằng chứng phải ra INCONCLUSIVE chứ không được kết luận.
- Lần thử với bundle `scratch/v1-temp.yaml` (v1, chỉ đổi `temperature 0.2 → 0.9`; `submission/evidence/cp3-gate-scratch.txt`):
  - `python src/run.py eval --bundle scratch/v1-temp.yaml` → score 70.0% [cat 90%, pri 65%, esc 55%], json_valid 100%, p95 1084 ms.
  - `gate` với baseline → **FAIL**, exit 1. Chỉ hỏng `score_drop = 0.0500 > 0.02`; `json_valid_rate` 1.0, `tool_error_rate` 0, `p95_latency_ratio` 1.00, `cost_ratio` 1.00 đều đạt. Temperature cao làm mock LLM chọn sai nhiều hơn (`t_pen = (0.9−0.3)·0.2 = 0.12`) nhưng chưa đủ cao (>1.0) để hỏng JSON, nên chỉ thấy được qua so sánh với baseline.
- INCONCLUSIVE khác FAIL thế nào: FAIL = **có đủ bằng chứng** và bằng chứng nói bản này tệ hơn. INCONCLUSIVE = **chưa đủ bằng chứng** để kết luận (n=10 < 15, hoặc judge chỉ chấm 70% như lần PAUSED ở CP4). Không coi là PASS vì "không thấy lỗi" trên 10 mẫu hay 70% mẫu không có nghĩa là "không có lỗi": 6 ticket judge chưa chấm có thể chính là các ticket sai. Hành động đúng là tạm dừng và thu thêm bằng chứng (`paused`), không chặn hẳn, cũng không cho qua.
- Vì sao `score_drop` so với baseline: lần thử `scratch/` là ví dụ trực tiếp — score 70% có thể vẫn trên một ngưỡng tuyệt đối kiểu "≥ 70%", nhưng so với production đang chạy (75%) thì người dùng sẽ thấy chất lượng tụt 5 điểm. Ngưỡng tuyệt đối không biết production đang ở đâu, nên không bắt được "tụt vài điểm nhưng vẫn trên ngưỡng"; so với baseline thì mỗi release không được làm tệ hơn bản đang chạy.

## 5. CP4 — Candidate và phát hành

- Sửa trong `v2.yaml` (chỉ sửa `prompt`; giữ `logix-mini`, temperature 0.2, max_tokens 256, tool `lookup_order(order_id)`):
  1. **Luật escalate tường minh** (nhắm vào điểm yếu CP2): escalate = true **khi** ticket là P1 (khách VIP/doanh nghiệp, giá trị ≥ 10.000.000 đồng, hoặc dọa truyền thông), còn lại false. Luật dựa trên quan sát dữ liệu: T003 (VIP), T012 (dọa báo chí) đều P1 + escalate.
  2. **Luật P1/P2/P3** (field yếu thứ hai, 70%).
  3. Định nghĩa 5 category và 2 ví dụ input → JSON.
- Metric v1 → v2 (cùng dataset `ds-df5ee0b5dc`, report lần promote `submission/reports/rel-e76def7f2e-candidate.json`):

| Metric | v1 | v2 |
|---|---|---|
| score | 75.0% | **91.7%** (+16.7) |
| category / priority / escalate | 95.0% / 70.0% / 60.0% | 95.0% / 95.0% / **85.0%** |
| json_valid / tool_error | 100% / 0% | 100% / 0% |
| p95 latency | 1084 ms | 1214 ms |
| cost / item | $0.000065 | $0.000113 |

- Đánh đổi: prompt dài hơn → thêm input token. `cost_ratio = 1.74` (giới hạn 2.0, còn dư 0.26) và `p95_latency_ratio = 1.12` (giới hạn 1.3). Cost tăng 74% là đáng kể theo tỉ lệ nhưng tuyệt đối chỉ +$0.000048/ticket; không đổi model sang `logix-pro` vì giá ~16 lần và chậm hơn nhiều, chắc chắn vượt `cost_ratio_max`. Nếu thêm ví dụ nữa sẽ tiến sát ngưỡng cost 2.0, nên giữ 2 ví dụ.
- Release `paused` (`--judge-timeout 0.3`): **`rel-9317551fcd`** → INCONCLUSIVE, `judge_coverage = 0.700 < 0.9` ở cả baseline và candidate, production giữ v1. Đáng chú ý: trên 14 ticket đã chấm, candidate trông tốt hơn (90.5% vs 76.2%) nhưng gate vẫn không cho qua — 6 ticket chưa chấm có thể là ticket sai. Evidence: `submission/reports/rel-9317551fcd-{baseline,candidate,gate}.json`.
- Release `promoted`: **`rel-e76def7f2e`** → PASS, production → v2. Evidence: `submission/reports/rel-e76def7f2e-{baseline,candidate,gate}.json`.
- Link PR có check `eval-gate` xanh: https://github.com/Jancaster1234/K5-Track2-DAY26-BuiPhanThanhPhuc-2A202603981-LLMOps-AgentOps-Release-Observability/pull/1 (run Actions `48992972923`: baseline v1 → candidate v2, gate PASS; ảnh `submission/evidence/cp4-pr-green.png`)
- So sánh trace v1 và v2 trên cùng ticket (`submission/evidence/cp4-trace-v1-T036.png`, `submission/evidence/cp4-trace-v2-T036.png`): **T036** — v1 `6add376fcb2a852e552fe4fc75a33d20` trả `escalate: true` (sai), v2 `c46c9af4374e57f321dd8110a59d1fc2` trả `escalate: false` (đúng), `field_accuracy` 0.67 → 1.0. **T003** (khách VIP) — v1 `04f250a2c20385ed7351a05c415251c5` trả `priority: P3`, v2 `b9add132974dbc2219ea680058926c8c` trả `P1`. (Lọc Langfuse: version `v1-417e8368` vs `cand-4196d2e5`.)

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline** (giờ theo audit, UTC):

| Thời điểm | Sự kiện | Release id |
|---|---|---|
| ~15:41 | `make-fault` sinh `v3-hotfix.yaml` ("Giảm chi phí output token theo yêu cầu tài chính"), mở PR #2 → `eval-gate` **đỏ** (run `48993095295`, baseline v2) | — |
| 15:43:36 | `release` → gate FAIL → **blocked**, production giữ v2 | `rel-2d584ca627` |
| 15:43:46 | Sales ép → override `emergency-promotion-v1`, ticket `INC-2612` → **override-promoted**, production = v3 | `rel-82ea92f84c` |
| 15:43:54 | `eval --label production` (run `eval-main-0661ef63`, version `v3-e5de9995`) → score 0%, json_valid 0% | — |
| 15:43:58 | `rollback --to-version 2` → **rolled-back**, production = v2 | `rel-574e4ddd50` |

  Log đầy đủ: `submission/evidence/cp5-incident-log.txt`. Từ lúc override tới lúc rollback xong: ~12 giây (môi trường lab; ngoài đời là khoảng thời gian người dùng thật nhận output hỏng).

- **Thay đổi trong hotfix** (`python src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml`): chỉ `params` khác — `max_tokens: 256 → 40`. Digest `sha256:4196d2e52ca511b9 → sha256:e5de9995e37b1166`.
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  1. Trường bị đổi: `max_tokens = 40`. Một câu trả lời JSON đầy đủ (category, priority, escalate, summary) cần ~45–60 output token.
  2. Biểu hiện trong trace (lọc version `cand-e5de9995`): mọi generation có `finish_reason=length`, output dừng giữa chuỗi, ví dụ T003 `3fb860ca250667baaa4b2e137227f8d5`: `{"category": "giao_tre", "priority": "P1", "escalate": true, "summary": "[giao_tre/P1] Đơn LX571497 của tôi đặt giao tới` (thiếu `"}`), level WARNING "JSON không hợp lệ (finish_reason=length)", score `json_valid = 0`. Trace thứ hai: T005 `87ad97be5fb9c8471ffa1adf00a1e515`, output dừng ở `...Tôi chờ đơn LX776116 (tủ lạnh mi`. Sau override, trên production cùng hai ticket cho trace `daf90f5aff8f8035cf06349066ac3ab0` (T003) và `4515a1d2a1ea816787f1c21286554b5a` (T005), version `v3-e5de9995` — regression thấy rõ khi lọc theo version. Ảnh: `submission/evidence/cp5-trace-hotfix-1.png` (T003), `submission/evidence/cp5-trace-hotfix-2.png` (T005). Lưu ý phân loại bên trong thật ra đúng — lỗi nằm ở việc output bị cắt, không phải ở prompt.
  3. Gate (`submission/reports/rel-2d584ca627-gate.json`, cùng kết quả với CI của PR #2): `json_valid_rate = 0.0000 < 0.95` và `score_drop = 0.9167 > 0.02` (91.7% → 0%, vì JSON hỏng thì judge chấm sai cả 3 field). Các check khác "đẹp": `p95_latency_ratio 0.90`, `cost_ratio 0.885` — hotfix đúng là rẻ hơn 11.5%, đúng như commit message nói, nên chỉ nhìn cost sẽ tưởng tốt.
- **Nếu policy chỉ có ngưỡng tuyệt đối:** với lỗi này **vẫn bị bắt**, vì `json_valid_rate` 0% thấp hơn hẳn ngưỡng tuyệt đối 95%. Nhưng đó là vì lỗi quá nặng. Với lỗi kín hơn như lần thử CP3 (temperature 0.9: score 75% → 70%, json_valid vẫn 100%) thì ngưỡng tuyệt đối không bắt được, chỉ `score_drop` so với baseline bắt được. Không thể dựa vào việc lỗi lần sau cũng làm hỏng JSON.
- **Override:** `--override emergency-promotion-v1 --reason "Sales yêu cầu phát hành ngay tối nay để giảm chi phí output token; gate FAIL đã được ghi nhận, chấp nhận rủi ro và theo dõi production sát" --ticket INC-2612` (audit `rel-82ea92f84c`, trường `override` lưu đủ name/reason/ticket). Code từ chối override nếu tên không thuộc `allowed_overrides` hoặc thiếu reason/ticket (raise trước khi register/ghi audit). Đề xuất kiểm soát thêm: người duyệt override phải khác người tạo bundle (two-person rule); override có thời hạn và tự sinh nhiệm vụ rollback/review; giới hạn số override trong tuần và báo cáo hằng tuần; theo dõi production chặt hơn ngay sau override (như bước `eval --label production` đã làm) với rollback tự động nếu json_valid tụt.
- **Rollback:** `python src/run.py rollback --to-version 2 --reason "Hotfix v3 (max_tokens=40) cắt output, JSON hỏng 100%, score 0% trên production" --ticket INC-2612` (audit `rel-574e4ddd50`), mất **4.95 giây** tính cả khởi động Python và dời nhãn trên Langfuse. Chỉ cần registry còn v2 (digest + đường dẫn bundle) và quyền dời nhãn; không build, không deploy, không chạy lại eval, vì v2 là version bất biến đã được gate PASS. Rollback code phải revert commit, chạy CI, build, deploy lại — vài chục phút và có thể dính thay đổi khác.
- **Phòng ngừa:** (1) thêm check `truncation_rate` (tỉ lệ `finish_reason=length`) vào policy với ngưỡng gần 0, để lỗi max_tokens được gọi đúng tên; (2) lint bundle trước khi eval: cảnh báo khi `max_tokens` nhỏ hơn p99 output token của production; (3) bắt buộc PR thay đổi bundle phải có check `eval-gate` xanh mới merge (branch protection); (4) cấm phát hành ngoài giờ khi không có người trực, override phải có người duyệt thứ hai.
- Link PR có check `eval-gate` đỏ: https://github.com/Jancaster1234/K5-Track2-DAY26-BuiPhanThanhPhuc-2A202603981-LLMOps-AgentOps-Release-Observability/pull/2 (không merge; run Actions `48993095295`; ảnh `submission/evidence/cp5-pr-red.png`)

## 7. Bonus

- **B1 — Canary** (`tests/test_my_canary.py`, 4 test):
  - `test_ramp_up_never_moves_open_sessions`: 400 session gán ở 5%, tăng lên 25% rồi 50%, mỗi mức gọi `assign` 3 lượt → mọi session giữ nguyên cohort ban đầu. Đã kiểm bằng mutation: thay `assign` bằng bản "bốc thăm lại theo tỉ lệ hiện tại" thì test này **fail**.
  - `test_new_sessions_follow_current_percent`: session mới theo `bucket < percent`.
  - `test_abort_drains_canary_and_routes_new_sessions_stable`: `abort()` trả đúng danh sách session canary đã sắp xếp, `canary_percent = 0`, session cũ không đổi, session mới luôn về stable.
  - `test_end_session_releases_assignment`: ticket đóng rồi mở lại là session mới, theo luật hiện hành.
  - Vì sao hash ổn định theo session_id vẫn chưa đủ: hash cho `bucket` cố định, nhưng nếu mỗi lượt so `bucket < canary_percent` **hiện tại** thì một session bucket 12 là stable ở 5% và thành canary khi tăng lên 25% — ticket đổi bundle giữa hội thoại. Phải lưu cohort lần đầu và trả lại nó.
- **B2 — Drift** (`python src/run.py drift`, log `submission/evidence/b2-drift.txt`):
  - PSI = **1.2049 → drift** (> 0.2). Đóng góp lớn nhất: `hang_hong` 30% → 5%, `giao_tre` 40% → 57.5%, `khac` 0% → 10% (category chưa từng xuất hiện trong bộ thường).
  - Metric production (v2) trên peak (`ds-3f033488fb`, report `submission/reports/eval-v2-4196d2e5.json`): score vẫn 91.7%, nhưng cơ cấu đổi — category 95% → 90%, priority 95% → 90%, escalate 85% → 95%. Bundle không đổi mà metric từng field đổi, chỉ vì đầu vào đổi: so sánh metric giữa hai giai đoạn phải ghi rõ dataset, không quy cho bundle.
  - Ngưỡng cảnh báo đề xuất: tính PSI trên cửa sổ trượt đủ lớn (ví dụ ≥ 200 ticket/ngày, cỡ 20 dễ báo giả), chỉ cảnh báo khi PSI > 0.2 **liên tiếp 2–3 cửa sổ**; 0.1–0.2 chỉ ghi "watch" vào dashboard. Với mùa cao điểm đã biết trước (lễ, sale), dùng baseline theo mùa thay cho baseline thường. Khi drift, cảnh báo đi kèm việc chạy lại eval trên mẫu mới chứ không tự động rollback.

## 8. Khó khăn và cách xử lý

- CP1 (Gemini `gemini-3.5-flash`): không gặp 429/503. Script chạy một lần, tạo đúng 4 trace trong 22 giây (22:16:24–22:16:46 GMT+7), không span nào có level ERROR/WARNING.
- Key Langfuse dạng mới: Public Key hiện không bắt đầu bằng `pk-lf-` như tài liệu cũ nên tưởng chép nhầm; kiểm tra bằng `get_client().auth_check()` → OK.
- Langfuse Cloud đã gỡ API `GET /api/public/traces` (HTTP 410 từ 2026-11-16) khi tôi muốn kiểm tra số trace theo version; chuyển sang `GET /api/public/v2/observations?version=v1-417e8368` và đếm observation gốc (`isRootObservation`) → 70, khớp với bộ lọc trên giao diện (ảnh `cp2-langfuse-filter-v1.png`).
- GitHub Actions không chạy cho PR #1: repo là fork của repo đề bài, GitHub không chạy workflow `pull_request` trên fork cho tới khi chủ repo bấm bật trong tab Actions (API vẫn báo `enabled: true`). Chẩn đoán bằng `gh run list` (không có run) và `workflow_dispatch` thủ công (chạy được, PASS). Xử lý: bật workflow trong tab Actions, đóng/mở lại PR để phát lại sự kiện `reopened` → check chạy và xanh.
- Encoding Windows: in tiếng Việt ra console PowerShell/cp1252 lỗi `UnicodeEncodeError` khi chạy script phụ; xử lý bằng `PYTHONIOENCODING=utf-8` (CLI `run.py` đã tự `reconfigure` stdout sang UTF-8).
- Google ADK 2.x dùng `google.adk.workflow.Workflow(edges=...)` thay cho `SequentialAgent` trong cookbook cũ: đọc chữ ký trong package để biết `edges` nhận tuple chuỗi `(START, researcher, writer)`.

## 9. Tự đánh giá

- Điểm tự chấm theo `RUBRIC.md`: **C1 10/10, C2 15/15, C3 25/25, C4 20/20, C5 20/20, C6 10/10 → 100/100; bonus B1 5/5, B2 5/5.**
  - C1: đủ 4 trace đúng yêu cầu; riêng Example 2, giao diện Langfuse mới hiển thị tên observation gốc `invocation [hello_app]`, nên ảnh `cp1-trace-named.png` chụp tab Metadata để thấy cùng lúc tag, `example = named-trace` và `attributes.langfuse.trace.name = hello-agent-request`. Trace Example 1 không có thuộc tính trace name này — đúng là khác biệt do `propagate_attributes` + `run_async()`.
  - Các tiêu chí khác có đủ bằng chứng: 13/13 test công khai pass; report chạy lại khớp (mock deterministic); audit đủ `paused`, `promoted`, `blocked`, `override-promoted`, `rolled-back`; PR #1 xanh, PR #2 đỏ; production cuối là v2.
- Điều học được nhiều nhất: "gate đúng" không phải "điểm cao" mà là "đủ bằng chứng". Trên 10 ticket, chính v1 chỉ đạt 70% so với 75% trên 20 ticket — nếu tin mẫu nhỏ, gate sẽ FAIL cả bản đang chạy production; ngược lại lần PAUSED, candidate trông tốt hơn trên 14 ticket đã chấm nhưng vẫn không được cho qua. Thứ hai, một thay đổi nhìn rất hợp lý ("giảm chi phí output token", cost thật sự giảm 11.5%) lại làm hỏng 100% JSON — chỉ phát hiện được nhờ so với baseline và trace `finish_reason=length`, không phải nhờ review commit message. Cuối cùng, khi version bất biến và nhãn `production` di động, rollback chỉ là dời nhãn (4.95 giây), nên quy trình phát hành an toàn phụ thuộc vào registry + audit hơn là vào tốc độ deploy.

## 10. Tài liệu tham khảo

- Slide Day26 (§1–§5); Langfuse Cookbook "Observability for Google ADK"; tài liệu Langfuse Python SDK v4 (`propagate_attributes`, `create_trace_id`, `create_score`).
- Công cụ AI: Claude Code (Claude Opus 5.5) — hỗ trợ cài `compute_digest`, `decide`, `decide_and_record`, `canary.py`, `drift.py`, TODO CP1, viết `tests/test_my_canary.py`, gợi ý nội dung `v2.yaml` và soạn nháp báo cáo (kể cả phần tự đánh giá) từ số liệu các lần chạy. Tôi đã kiểm tra lại và chịu trách nhiệm với nội dung.
