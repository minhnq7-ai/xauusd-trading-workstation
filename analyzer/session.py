"""Session timing logic — phiên Á/Âu/Mỹ theo giờ Việt Nam (UTC+7)."""
from dataclasses import dataclass
from datetime import datetime, time, timedelta, date
from typing import Optional
import pytz

VN_TZ = pytz.timezone('Asia/Ho_Chi_Minh')

@dataclass
class Session:
    name: str           # 'asian' | 'european' | 'us'
    display: str        # 'Phiên Á'
    emoji: str
    open:  time         # Thời điểm bắt đầu phiên → phân tích
    close: time         # Thời điểm kết thúc → huỷ limit orders

SESSIONS = [
    Session('asian',    'Phiên Á',  '🌏', time(8,  0), time(12, 0)),
    Session('european', 'Phiên Âu', '🇪🇺', time(15, 0), time(18, 0)),
    Session('us',       'Phiên Mỹ', '🇺🇸', time(19, 0), time(23, 0)),
]

def now_vn() -> datetime:
    return datetime.now(VN_TZ)

def get_session_by_name(name: str) -> Optional[Session]:
    return next((s for s in SESSIONS if s.name == name), None)

def current_session() -> Optional[Session]:
    t = now_vn().time()
    for s in SESSIONS:
        if s.open <= t < s.close:
            return s
    return None

def is_session_closing(buffer_seconds: int = 60) -> Optional[Session]:
    """Trả về session nếu đang trong khoảng buffer_seconds trước giờ đóng."""
    t = now_vn().time()
    for s in SESSIONS:
        close_dt = datetime.combine(date.today(), s.close)
        open_dt  = datetime.combine(date.today(), s.open)
        now_dt   = datetime.combine(date.today(), t)
        if open_dt <= now_dt < close_dt:
            secs_to_close = (close_dt - now_dt).total_seconds()
            if secs_to_close <= buffer_seconds:
                return s
    return None

def _is_market_day(d: date) -> bool:
    """Thứ 2–6 là ngày giao dịch. Thứ 7 (5), CN (6) nghỉ."""
    return d.weekday() < 5  # 0=Mon … 4=Fri

def next_session_open() -> tuple[Session, datetime]:
    """Trả về (session kế tiếp, datetime sẽ mở). Bỏ qua thứ 7 & CN."""
    now = now_vn()
    check_date = now.date()

    for _ in range(10):  # tìm tối đa 10 ngày tới
        if _is_market_day(check_date):
            for s in SESSIONS:
                session_dt = VN_TZ.localize(datetime.combine(check_date, s.open))
                if session_dt > now:
                    return s, session_dt
        # Sang ngày hôm sau
        check_date += timedelta(days=1)

    # Fallback an toàn (không bao giờ tới đây)
    s = SESSIONS[0]
    return s, VN_TZ.localize(datetime.combine(check_date, s.open))

def seconds_until(target: datetime) -> float:
    return max(0.0, (target - now_vn()).total_seconds())

def format_session_header(session: Session) -> str:
    t = now_vn().strftime('%H:%M %d/%m/%Y')
    return f"{session.emoji} *{session.display.upper()}* — `{t}`"
