from datetime import datetime, timezone, timedelta

# Kenya is UTC+3 (East Africa Time - EAT)
EAT = timezone(timedelta(hours=3))

def now_eat():
    """Get current time in Kenya (EAT)"""
    return datetime.now(EAT)

def format_eat(dt=None, fmt='%Y-%m-%d %H:%M:%S EAT'):
    """Format datetime in EAT"""
    if dt is None:
        dt = now_eat()
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=EAT)
    return dt.strftime(fmt)

def to_eat(dt):
    """Convert any datetime to EAT"""
    if dt is None:
        return now_eat()
    if dt.tzinfo is None:
        return dt.replace(tzinfo=EAT)
    return dt.astimezone(EAT)