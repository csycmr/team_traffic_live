"""기존 인증 경로의 재시도·유료 요청 제한. 같은 호스트의 워커는 SQLite를 공유한다."""
import hashlib
import math
import os
import sqlite3
import tempfile
import time
from functools import wraps
from contextlib import closing
from pathlib import Path

from flask import current_app, jsonify, request


def _setting(name, default):
    value = int(current_app.config.get(name, os.getenv(name) or default))
    if value < 1:
        raise ValueError("요청 제한 설정은 양수여야 합니다.")
    return value


def enforce_rate_limit(scope):
    """성공·실패 모두 계산하며, IP 변경·기사 ID 변경으로 전체 한도를 우회하지 못한다."""
    prefix, defaults = {
        "password": ("PASSWORD", (5, 50, 900)),
        "paid": ("PAID_API", (10, 60, 60)),
    }[scope]
    try:
        per_ip = _setting(prefix + "_RATE_LIMIT_PER_IP", defaults[0])
        total = _setting(prefix + "_RATE_LIMIT_GLOBAL", defaults[1])
        window = _setting(prefix + "_RATE_WINDOW_SECONDS", defaults[2])
        database = current_app.config.get("API_RATE_LIMIT_DB") or os.getenv("API_RATE_LIMIT_DB")
        path = Path(database) if database else Path(tempfile.gettempdir()) / "traffic-live-rate-limits.sqlite3"
        path.parent.mkdir(parents=True, exist_ok=True)
        client = hashlib.sha256((request.remote_addr or "unknown").encode()).hexdigest()
        now = time.time()
        # BEGIN IMMEDIATE로 여러 스레드·워커의 검사와 기록을 하나로 묶는다.
        with closing(sqlite3.connect(path, timeout=2)) as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS request_events (scope TEXT, client TEXT, stamp REAL)")
            conn.execute("CREATE INDEX IF NOT EXISTS request_events_scope ON request_events(scope, stamp)")
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM request_events WHERE scope=? AND stamp<=?", (scope, now - window))
            count, oldest = conn.execute(
                "SELECT COUNT(*), MIN(stamp) FROM request_events WHERE scope=?", (scope,)
            ).fetchone()
            ip_count, ip_oldest = conn.execute(
                "SELECT COUNT(*), MIN(stamp) FROM request_events WHERE scope=? AND client=?", (scope, client)
            ).fetchone()
            waits = []
            if count >= total:
                waits.append(oldest + window - now)
            if ip_count >= per_ip:
                waits.append(ip_oldest + window - now)
            if waits:
                response = jsonify(error="요청 횟수 제한을 초과했습니다. 잠시 후 다시 시도해 주세요.")
                response.status_code = 429
                response.headers["Retry-After"] = str(max(1, math.ceil(max(waits))))
                response.headers["Cache-Control"] = "no-store"
                return response
            conn.execute("INSERT INTO request_events VALUES (?, ?, ?)", (scope, client, now))
    except (sqlite3.Error, OSError, ValueError):
        current_app.logger.exception("요청 제한 저장소·설정 오류")
        response = jsonify(error="요청 제한 확인이 불가능합니다. 잠시 후 다시 시도해 주세요.")
        response.status_code = 503  # 확인 실패 시 유료 호출·비밀번호 검증을 진행하지 않는다.
        response.headers["Cache-Control"] = "no-store"
        return response
    return None


def password_attempt_limit(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        blocked = enforce_rate_limit("password")
        return blocked if blocked is not None else fn(*args, **kwargs)
    return wrapper
