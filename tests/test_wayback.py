import json

from conftest import FIXTURES
from policydrift.wayback import RateLimiter, Snapshot, merge_and_thin, parse_cdx, same_page, url_variants


def test_parse_cdx():
    rows = parse_cdx((FIXTURES / "cdx_sample.json").read_text())
    assert len(rows) == 3 and rows[0]["digest"] == "AAA"
    assert parse_cdx("") == [] and parse_cdx("[]") == []


def test_monthly_thinning_and_url_priority():
    old = parse_cdx((FIXTURES / "cdx_sample.json").read_text())
    new = [{"timestamp": "20180125000000", "original": "https://new.example.com/privacy", "digest": "N1"},
           {"timestamp": "20180415000000", "original": "https://new.example.com/privacy", "digest": "N2"}]
    snaps = merge_and_thin([("https://new.example.com/privacy", new), ("https://example.com/privacy", old)])
    assert [s.month for s in snaps] == ["201801", "201803", "201804"]
    assert snaps[0].digest == "N1"   # higher-priority URL wins the month
    assert snaps[1].digest == "CCC"  # only the old URL has March


def test_earliest_within_month_for_same_url():
    rows = parse_cdx((FIXTURES / "cdx_sample.json").read_text())
    snaps = merge_and_thin([("u", rows)])
    assert snaps[0].timestamp == "20180105120000"


def test_archive_url_uses_id_modifier():
    s = Snapshot("20200101000000", "https://example.com/privacy", "D", "u")
    assert s.archive_url == "https://web.archive.org/web/20200101000000id_/https://example.com/privacy"


def test_url_variants_and_same_page():
    v = url_variants("https://www.example.com/privacy/")
    assert "https://www.example.com/privacy" in v and "https://example.com/privacy/" in v
    assert same_page("https://www.example.com/privacy", "http://example.com/privacy/?hl=en")
    assert not same_page("https://example.com/privacy", "https://example.com/privacy-old")


def test_rate_limiter_spacing():
    import time
    rl = RateLimiter(0.05)
    t0 = time.monotonic()
    for _ in range(4):
        rl.wait()
    assert time.monotonic() - t0 >= 0.15


def test_cdx_uses_cache_offline(tmp_path):
    from policydrift.wayback import WaybackClient
    c = WaybackClient(cache_dir=tmp_path, offline=True)
    params_rows = [{"timestamp": "20200101000000", "original": "https://e.com/p", "statuscode": "200", "digest": "X", "mimetype": "text/html"}]
    # Prime the cache using the same key derivation as the client.
    import policydrift.wayback as wb
    params = {"url": "https://e.com/p", "output": "json", "fl": wb.FIELDS, "from": wb.settings.study_from,
              "filter": ["statuscode:200", "mimetype:text/html"], "collapse": "digest"}
    p = c._cdx_cache_path(params)
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(params_rows))
    assert c.cdx("https://e.com/p") == params_rows
    assert c.requests_made == 0


def test_rate_limiter_is_global_across_threads():
    import threading, time
    rl = RateLimiter(0.05)
    stamps = []
    def w():
        for _ in range(3):
            rl.wait(); stamps.append(time.monotonic())
    ts = [threading.Thread(target=w) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    stamps.sort()
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    assert min(gaps) >= 0.045


def test_penalize_pauses_everyone():
    import time
    rl = RateLimiter(0.01)
    rl.wait(); rl.penalize(0.2)
    t0 = time.monotonic(); rl.wait()
    assert time.monotonic() - t0 >= 0.15


def test_thin_yearly_latest_per_year_with_priority_and_fallbacks():
    from policydrift.wayback import thin_yearly
    a = [{"timestamp": t, "original": "a"} for t in ("20200105000000", "20201201000000", "20210301000000")]
    b = [{"timestamp": t, "original": "b"} for t in ("20201215000000", "20220601000000")]
    out = thin_yearly([("a", a), ("b", b)])
    assert [c[0].timestamp for c in out] == ["20201201000000", "20210301000000", "20220601000000"]
    assert [s.timestamp for s in out[0]] == ["20201201000000", "20200105000000", "20201215000000"]
