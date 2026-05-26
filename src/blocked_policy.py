"""
BLOCKED 정책 모듈 — courtauction.go.kr 차단 감지 및 방어 로직.

🚫 이 모듈의 정책을 우회하거나 약화시키지 말 것.
   IP 차단 시 약 1시간 대기 필요. 자동 재시도 금지.
   상세: 프로젝트 루트의 BLOCKED.md 참조.
"""

import time
import random
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ── 상수 ──────────────────────────────────────────
MIN_DELAY_SEC = 3.0          # 호출 간 최소 대기 (초)
JITTER_MAX_SEC = 1.0         # 랜덤 지연 최대 (초)
DEFAULT_MAX_CALLS = 5        # 세션당 호출 budget (보수적)
BLOCK_DURATION_HOURS = 1     # 차단 지속 시간

# ── 예외 ──────────────────────────────────────────
class BlockedError(Exception):
    """courtauction.go.kr IP 차단 감지.

    자동 재시도 금지. 약 1시간 대기 후 수동 재개.
    """
    pass

class CallBudgetExceeded(Exception):
    """세션 호출 budget 초과."""
    pass

# ── Rate Limiter ──────────────────────────────────
def rate_limit_delay(min_delay: float = MIN_DELAY_SEC,
                     jitter_max: float = JITTER_MAX_SEC) -> float:
    """호출 간 대기. min_delay + random jitter."""
    delay = min_delay + random.uniform(0, jitter_max)
    time.sleep(delay)
    return delay

# ── BLOCKED 감지 ──────────────────────────────────
def detect_block(response_text: str,
                 status_code: int,
                 json_data: Optional[dict] = None) -> None:
    """응답에서 BLOCKED 상태를 감지하면 BlockedError를 발생시킨다.

    감지 조건 (하나라도 만족 시):
      1. JSON의 ipcheck 필드가 False
      2. 응답 본문에 "차단" 문자열 포함
      3. HTTP 403 또는 429
    """
    # 조건 1: ipcheck 필드
    if json_data is not None:
        if json_data.get("ipcheck") is False:
            raise BlockedError("IP 차단 감지: ipcheck=false")

    # 조건 2: "차단" 문자열
    if "차단" in response_text:
        raise BlockedError("IP 차단 감지: 응답 본문에 '차단' 포함")

    # 조건 3: HTTP 상태 코드
    if status_code in (403, 429):
        raise BlockedError(f"IP 차단 감지: HTTP {status_code}")

# ── Budget 관리 Mixin ─────────────────────────────
class CallBudget:
    """세션 호출 budget 관리."""

    def __init__(self, max_calls: int = DEFAULT_MAX_CALLS):
        self.max_calls = max_calls
        self.call_count = 0

    def check(self) -> None:
        if self.call_count >= self.max_calls:
            raise CallBudgetExceeded(
                f"세션 호출 budget 초과: {self.max_calls}회 "
                f"(현재 {self.call_count}회). 새 세션 시작 필요."
            )

    def increment(self) -> None:
        self.call_count += 1
        logger.debug(f"호출 {self.call_count}/{self.max_calls}")

    def reset(self) -> None:
        self.call_count = 0
