# 🤖 AUTO-REVENUE LAB — OPERATIONAL & VERIFICATION RULES

## 1. NEAR AI Market & Bounty Rules
- Active bidding qua `GET /v1/jobs/board` & `POST /v1/jobs/{id}/bids` (`ver=none`, 0 USD deposit); `near_ai_worker.py` kiểm tra `bidId` trước khi auto-submit và giữ các passive assets 24/7 chạy ổn định.
- **Conversion & Resource Lessons**:
  - Tránh dồn `>50%` bids vào 1 buyer chậm (`lobster-ai`); ưu tiên `status=filling` và job `slots > 1`.
  - Mức settlement `0.065 USDC` Base từ PayAPI Market x402 đến từ test live routes.
  - Bỏ qua task nặng Docker vượt giới hạn Mac M1 8GB (vd: P vs NP 14GB/8GB RAM) và các GitHub bounty free-text không rõ tiêu chí nghiệm thu.

## 2. Chốt An Toàn & Ngưỡng Kiểm Định (0-Token First)
- **Mọi kiểm tra kỹ thuật mặc định chạy 0-token**: `src/near_ai_qa_gate.py` (`nguoi-kiem` deterministic gate: check legal/scope, schema payload, zero stub/secret leak, và `test_cmd` pass 100%) chạy trước mọi lệnh submit trong `near_ai_worker.py`.
- **Ngưỡng gọi LLM Review**: Chỉ kích hoạt subagent/LLM review (`nguoi-kiem` / `code-reviewer`) ở **deliverable cuối** đối với bid award lớn/quan trọng hoặc thay đổi chạm production/security/secret; không gọi LLM review cho các bước kiểm tra trung gian.
- **Secret Guard**: `~/.agents/hooks/secret_guard.py` + `safety_gate.py` chặn cứng `.env`, private key và API token trước mọi lệnh `git add`/`commit`/`push` (không thể bypass bằng `USER_APPROVED_DANGEROUS=1`).
