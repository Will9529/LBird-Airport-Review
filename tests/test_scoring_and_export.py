from datetime import datetime, timedelta, timezone
from pathlib import Path

from lbird.exporter import export_all, validate_data_dir
from lbird.models import SubProbeResult, TelegramResult, WebHealthResult
from lbird.scoring import build_monthly_report, compute_weighted_score, evaluate_target


def test_weighted_score_and_status_transitions():
    assert compute_weighted_score({"S": 90, "P": 80, "N": 85, "C": 95, "R": 90}) == 87.25

    entry = {"slug": "sample-a", "name": "Sample A", "website": "https://example.org", "priceMonthly": 0}
    now = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)

    # Normal run
    rec1, st1 = evaluate_target(
        entry,
        WebHealthResult(url="https://example.org", ok=True, dns_ok=True, tls_ok=True, http_status=200, ttfb_ms=60.0),
        TelegramResult(),
        SubProbeResult(probed=True, mode="tcp_passive", node_count=20, sample_count=10, reachable_count=10, uptime_pct=100.0, latency_ms=55.0, loss_pct=0.0),
        "",
        {},
        now=now,
    )
    assert rec1["status"] == "normal"
    assert len(rec1["history"]["score"]) >= 2

    # 3 consecutive failures -> risk
    st = st1
    for day in range(1, 4):
        rec_f, st = evaluate_target(
            entry,
            WebHealthResult(url="https://example.org", ok=False, dns_ok=False, tls_ok=False, error="dns_failed"),
            TelegramResult(),
            SubProbeResult(probed=True, mode="tcp_passive", node_count=0, sample_count=10, reachable_count=0, uptime_pct=0.0, latency_ms=400.0, loss_pct=100.0),
            "",
            st,
            now=now + timedelta(days=day),
        )
    assert rec_f["status"] == "risk"
    assert st["consecutive_failures"] == 3


def test_directory_only_uses_catalog_baseline_without_fake_history():
    entry = {
        "slug": "catalog-only",
        "name": "Catalog Only",
        "website": "#",
        "priceMonthly": 15.0,
        "nodes": 52,
        "externalRating": 4.3,
        "benchUptime": 100.0,
        "benchLatencyMs": 37.0,
        "benchSpeedMbps": 764.8,
    }
    t0 = datetime(2026, 11, 25, 6, 0, tzinfo=timezone.utc)
    rec1, st1 = evaluate_target(entry, WebHealthResult(url="#"), TelegramResult(), SubProbeResult(), "", {}, now=t0)
    assert rec1["dataTier"] == "directory_only"
    assert rec1["probeMeta"]["healthStatus"] == "skipped"
    assert rec1["score"] == 92.7
    assert rec1["historyPoints"] == 0
    assert rec1["slotHistory"] == []
    assert rec1["history"]["score"] == []
    assert st1["slots"] == {}
    assert st1["daily"] == {}
    assert st1["total_probes"] == 0

    # Legacy polluted state from the old code must be cleaned up, not carried forward.
    legacy_state = {
        "first_seen": "2026-11-24",
        "daily": {"2026-11-24": {"score": 92.7, "uptime": 100.0, "speed": 764.8, "latency": 37.0, "loss": 0.0}},
        "slots": {
            "2026-11-24#normal": {
                "key": "2026-11-24#normal", "slot": "normal", "uptime": 100.0,
                "ttfbMs": None, "latency": 37.0, "score": 92.7, "health": "skipped",
            }
        },
    }
    rec2, st2 = evaluate_target(entry, WebHealthResult(url="#"), TelegramResult(), SubProbeResult(), "", legacy_state, now=t0 + timedelta(hours=7))
    assert rec2["slotHistory"] == []
    assert rec2["history"]["score"] == []
    assert rec2["historyPoints"] == 0
    assert st2["slots"] == {}
    assert st2["daily"] == {}


def test_legacy_skipped_slots_are_dropped_when_real_probe_starts():
    legacy_state = {
        "first_seen": "2026-12-17",
        "total_probes": 9,
        "daily": {
            "2026-12-17": {"score": 92.7, "uptime": 100.0, "speed": 764.8, "latency": 37.0, "loss": 0.0},
            "2026-12-18": {"score": 92.7, "uptime": 100.0, "speed": 764.8, "latency": 37.0, "loss": 0.0},
            "2026-12-19": {"score": 87.4, "uptime": 99.0, "speed": 210.0, "latency": 110.15, "loss": 0.5},
        },
        "slots": {
            "2026-12-17#normal": {
                "key": "2026-12-17#normal", "slot": "normal", "uptime": 100.0,
                "ttfbMs": None, "latency": 37.0, "score": 92.7, "health": "skipped",
            },
            "2026-12-18#peak": {
                "key": "2026-12-18#peak", "slot": "peak", "uptime": 100.0,
                "ttfbMs": None, "latency": 37.0, "score": 92.7, "health": "skipped",
            },
            "2026-12-19#peak": {
                "key": "2026-12-19#peak", "slot": "peak", "uptime": 99.0,
                "ttfbMs": 110.15, "latency": 110.15, "score": 87.4, "health": "ok",
            },
        },
    }
    entry = {"slug": "speedworld", "name": "SpeedWorld", "website": "https://speedworld.example.org", "priceMonthly": 15.0}
    web_ok = WebHealthResult(
        url="https://speedworld.example.org", ok=True, http_status=200, ttfb_ms=101.24, dns_ok=True, tls_ok=True
    )
    now = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)
    rec, st = evaluate_target(entry, web_ok, TelegramResult(), SubProbeResult(), "", legacy_state, now=now)

    assert [s["key"] for s in rec["slotHistory"]] == ["2026-12-19#peak", "2026-12-20#normal"]
    assert all(s["health"] == "ok" for s in rec["slotHistory"])
    assert rec["historyPoints"] == 2
    assert rec["history"]["score"] == [87.4, rec["score"]]
    assert sorted(st["daily"]) == ["2026-12-19", "2026-12-20"]
    assert sorted(st["slots"]) == ["2026-12-19#peak", "2026-12-20#normal"]
    assert st["total_probes"] == 10


def test_name_change_keeps_former_names_across_runs():
    entry = {"slug": "rename-test", "name": "山水云", "website": "https://rename.example.org", "priceMonthly": 15.0}
    web_ok = WebHealthResult(url="https://rename.example.org", ok=True, http_status=200, ttfb_ms=100.0, dns_ok=True, tls_ok=True)
    t0 = datetime(2026, 12, 20, 6, 0, tzinfo=timezone.utc)
    rec1, st1 = evaluate_target(entry, web_ok, TelegramResult(), SubProbeResult(), "", {}, now=t0)
    assert rec1["formerNames"] == []

    renamed = {**entry, "name": "Now加速"}
    rec2, st2 = evaluate_target(renamed, web_ok, TelegramResult(), SubProbeResult(), "", st1, now=t0 + timedelta(hours=7))
    assert rec2["name"] == "Now加速"
    assert rec2["formerNames"] == ["山水云"]
    assert st2["last_name"] == "Now加速"
    assert st2["former_names"] == ["山水云"]

    # Flipping back must not list the current display name as a former name.
    rec3, st3 = evaluate_target(entry, web_ok, TelegramResult(), SubProbeResult(), "", st2, now=t0 + timedelta(days=1))
    assert rec3["formerNames"] == ["Now加速"]

    # Case/space-only variants are not meaningful renames.
    formatted = {"slug": "format-test", "name": "BHcloud/蜂巢", "website": "https://format.example.org", "priceMonthly": 15.0}
    rec4, st4 = evaluate_target(formatted, web_ok, TelegramResult(), SubProbeResult(), "", {"last_name": "BHcloud / 蜂巢"}, now=t0)
    assert rec4["formerNames"] == []


def test_export_and_secret_leak_validator(tmp_path: Path):
    now = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    airports = [
        {
            "slug": "safe-oss",
            "name": "Safe OSS",
            "status": "normal",
            "dataTier": "sub_probed",
            "score": 88.5,
            "scores": {"S": 90, "P": 85, "N": 88, "C": 92, "R": 88},
            "nodes": 12,
            "plans": [],
            "routes": ["BGP"],
            "regions": ["香港"],
            "clients": ["Clash Verge"],
            "streaming": [],
            "summary": "test",
            "website": "https://github.com/test/repo",
            "history": {"score": [88.5, 88.5], "uptime": [99, 99], "speed": [120, 120], "latency": [45, 45], "loss": [0, 0]},
        }
    ]
    report = build_monthly_report(airports, now)
    export_all(tmp_path, airports, [], [], report, {"targets": {"safe-oss": {"total_probes": 10}}}, now)
    assert validate_data_dir(tmp_path) == []

    # Inject a forbidden URI leak and confirm validator catches it
    (tmp_path / "airports.json").write_text('[{"summary": "trojan://secret@1.2.3.4:443"}]', encoding="utf-8")
    errs = validate_data_dir(tmp_path)
    assert any("secret_leak_detected" in e for e in errs)
