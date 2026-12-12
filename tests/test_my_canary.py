"""Test B1 tự viết: canary phải giữ nguyên bundle theo session (sticky) khi tăng tỉ lệ và khi abort."""

from lab.canary import StickyRouter

SESSIONS = [f"TCK-{i:04d}" for i in range(400)]


def _router():
    r = StickyRouter(salt="logix-test")
    r.set_percent(5)
    return r


def test_ramp_up_never_moves_open_sessions():
    """5% -> 25% -> 50%: session đang mở giữ nguyên cohort ban đầu.

    Nếu assign() bốc thăm lại theo tỉ lệ hiện tại, các session stable có bucket 5..49
    sẽ nhảy sang canary khi tăng tỉ lệ -> test này fail.
    """
    r = _router()
    first = {s: r.assign(s) for s in SESSIONS}
    movable = [s for s in SESSIONS if first[s] == "stable" and r.bucket(s) < 50]
    assert movable, "cần có session stable nằm trong vùng bucket sẽ được mở thêm"
    for pct in (25, 50):
        r.set_percent(pct)
        for _turn in range(3):  # nhiều lượt hội thoại trên cùng ticket
            assert all(r.assign(s) == first[s] for s in SESSIONS)


def test_new_sessions_follow_current_percent():
    r = _router()
    r.set_percent(50)
    new = [f"NEW-{i}" for i in range(400)]
    got = {s: r.assign(s) for s in new}
    assert all(got[s] == ("canary" if r.bucket(s) < 50 else "stable") for s in new)
    assert 0 < sum(v == "canary" for v in got.values()) < len(new)


def test_abort_drains_canary_and_routes_new_sessions_stable():
    r = _router()
    r.set_percent(25)
    got = {s: r.assign(s) for s in SESSIONS}
    expected_drain = sorted(s for s, c in got.items() if c == "canary")
    assert expected_drain

    drained = r.abort()
    assert drained == expected_drain                      # danh sách đã sắp xếp, đúng session canary
    assert r.canary_percent == 0 and r.aborted
    assert all(r.assign(s) == got[s] for s in SESSIONS)   # session cũ không bị đổi giữa chừng
    low_bucket_new = [f"AFTER-{i}" for i in range(200)]
    assert all(r.assign(s) == "stable" for s in low_bucket_new)  # session mới luôn về stable


def test_end_session_releases_assignment():
    r = _router()
    s = next(x for x in SESSIONS if r.bucket(x) < 5)
    assert r.assign(s) == "canary"
    r.end_session(s)
    r.abort()
    assert r.assign(s) == "stable"  # ticket mở lại sau khi đóng là session mới -> theo luật mới
