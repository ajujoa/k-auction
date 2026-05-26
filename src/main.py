"""
k-auction — 대한민국 법원경매정보 매각공고 크롤링

진입점. 사용 예:
    python -m src.main notices --date 2026-05 --court B000210
    python -m src.main case --court B000210 --case 2024타경100001

🚫 모든 호출은 BLOCKED 정책을 자동 준수합니다.
   정책 상세: 프로젝트 루트 BLOCKED.md
"""

import argparse
import logging
import sys

from src.crawler import AuctionCrawler
from src.blocked_policy import BlockedError, CallBudgetExceeded

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("k-auction")


def cmd_notices(args):
    """매각공고 목록 조회."""
    with AuctionCrawler(max_calls=args.max_calls or 5) as crawler:
        result = crawler.search_notices(
            date=args.date,
            court_code=args.court,
            bid_type=args.bid_type or "date",
        )
        print(result)


def cmd_case(args):
    """사건번호 직접 조회."""
    with AuctionCrawler(max_calls=args.max_calls or 5) as crawler:
        result = crawler.search_case(
            court_code=args.court,
            case_number=args.case,
        )
        print(result)


def cmd_courts(args):
    """법원사무소 코드 조회."""
    with AuctionCrawler(max_calls=args.max_calls or 5) as crawler:
        result = crawler.get_court_codes()
        print(result)


def main():
    parser = argparse.ArgumentParser(
        description="k-auction — 법원경매정보 크롤러"
    )
    parser.add_argument(
        "--max-calls", type=int, default=5,
        help="세션당 최대 호출 수 (기본: 5)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # notices
    p_notices = subparsers.add_parser("notices", help="매각공고 목록")
    p_notices.add_argument("--date", required=True, help="YYYY-MM")
    p_notices.add_argument("--court", default="B000210")
    p_notices.add_argument("--bid-type", choices=["date", "period"], default="date")

    # case
    p_case = subparsers.add_parser("case", help="사건번호 조회")
    p_case.add_argument("--court", required=True)
    p_case.add_argument("--case", required=True)

    # courts
    subparsers.add_parser("courts", help="법원사무소 코드")

    args = parser.parse_args()

    try:
        commands = {
            "notices": cmd_notices,
            "case": cmd_case,
            "courts": cmd_courts,
        }
        commands[args.command](args)
    except BlockedError as e:
        logger.error(f"🚫 BLOCKED: {e}")
        logger.error("약 1시간 대기 후 재시도하거나 다른 IP로 접속하세요.")
        sys.exit(2)
    except CallBudgetExceeded as e:
        logger.error(f"Budget 초과: {e}")
        sys.exit(3)
    except Exception as e:
        logger.exception(f"오류: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
