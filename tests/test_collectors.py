from datetime import datetime, timezone

from lbird.collectors.catalog_collector import (
    CatalogMerger,
    clean_airport_name,
    extract_alias_keys,
    is_valid_airport_name,
    make_slug,
    normalize_brand_key,
    parse_everett_jsonc,
    parse_jichangyyds_markdown,
    parse_markdown_table,
    parse_monthly_price,
    sanitize_website_url,
)
from lbird.collectors.github_discovery_collector import is_likely_airport_directory_repo
from lbird.collectors.news_collector import parse_feed_xml
from lbird.collectors.risk_feed_collector import parse_jichangx_markdown
from lbird.collectors.telegram_collector import parse_telegram_preview_html
from lbird.http_client import is_safe_public_url


def test_catalog_merger_remembers_former_names_without_case_noise():
    merger = CatalogMerger()
    first = merger.add_or_merge({"slug": "ap-rename-test", "name": "山水云", "website": "#", "priceMonthly": 15.0}, validate_name=True)
    second = merger.add_or_merge({"slug": "ap-rename-test", "name": "Now加速", "website": "#", "priceMonthly": 15.0}, validate_name=True)
    assert first is second
    assert second["name"] == "Now加速"
    assert second["formerNames"] == ["山水云"]

    # A formatting-only difference (case/space) must not be recorded.
    merger.add_or_merge({"slug": "ap-format-test", "name": "BHcloud/蜂巢", "website": "#", "priceMonthly": 15.0}, validate_name=True)
    formatted = merger.add_or_merge({"slug": "ap-format-test", "name": "BHcloud / 蜂巢", "website": "#", "priceMonthly": 15.0}, validate_name=True)
    assert not formatted.get("formerNames")


def test_ssrf_guard_blocks_private_and_metadata_urls():
    assert is_safe_public_url("https://github.com/Will9529")
    assert not is_safe_public_url("http://127.0.0.1:8080/admin")
    assert not is_safe_public_url("http://169.254.169.254/latest/meta-data/")
    assert not is_safe_public_url("http://10.0.0.5/internal")
    assert not is_safe_public_url("file:///etc/passwd")
    assert not is_safe_public_url("http://localhost:3000")


def test_telegram_preview_coupon_and_activity_extraction():
    html = """
    <div class="tgme_widget_message">
      <time datetime="2026-11-20T10:00:00+00:00"></time>
      <div class="tgme_widget_message_text">双十一活动开启，优惠码: BIRD88，全场 88 折！</div>
    </div>
    <div class="tgme_widget_message">
      <time datetime="2026-11-23T12:00:00+00:00"></time>
      <div class="tgme_widget_message_text">昨晚香港节点短暂维护，现已恢复。</div>
    </div>
    """
    now = datetime(2026, 11, 24, 0, 0, tzinfo=timezone.utc)
    res = parse_telegram_preview_html(html, "test_chan", "test-slug", now=now)
    assert res.reachable is True
    assert res.last_post_days_ago == 0
    assert res.outage_mentions == 1
    assert len(res.deals) == 1
    assert res.deals[0]["code"] == "BIRD88"
    assert res.deals[0]["airportSlug"] == "test-slug"


def test_atom_news_parser():
    atom = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <title>v1.19.0</title>
        <updated>2026-11-22T08:00:00Z</updated>
        <link href="https://github.com/MetaCubeX/mihomo/releases/tag/v1.19.0" />
        <content type="html">&lt;p&gt;Fix DNS leak and improve performance.&lt;/p&gt;</content>
      </entry>
    </feed>
    """
    items = parse_feed_xml(atom, "内核动态")
    assert len(items) == 1
    assert items[0].date == "2026/11/22"
    assert items[0].category == "内核动态"
    assert "Fix DNS leak" in items[0].summary


def test_slug_and_url_sanitization():
    assert make_slug("Forest") == "forest"
    assert make_slug("青风云网").startswith("ap-")
    assert sanitize_website_url("https://go.uukk.de/forest") == "#"
    assert sanitize_website_url("https://www.jichangyyds.com/brands/edgenova/") == "#"
    assert sanitize_website_url("https://example.org/panel?aff=123&lang=zh") == "https://example.org/panel?lang=zh"


def test_parse_jichangyyds_markdown_and_ratings():
    md = """
| 机场品牌 | 最低月付 | 优惠码 | 券后 | 编辑评分 | 节点数 |
| --- | ---: | --- | ---: | ---: | ---: |
| [测试云](https://www.jichangyyds.com/brands/ceshi/) | ¥18 | `TEST88` | ¥15.84 | 4.2 | 45 |

| 机场品牌 | 可用/总节点 | 香港中位速度 | 香港中位延迟 | 测试入口 | 数据来源 |
| --- | ---: | ---: | ---: | --- | --- |
| [测试云](https://www.jichangyyds.com/brands/ceshi/) | 44/45 | 80.0 MB/s | 42 ms | A | 本站实测 |

| # | 机场品牌 | 套餐 | 流量 | 价格 | 每 GB |
| ---: | --- | --- | --- | ---: | ---: |
| 1 | [测试云](https://www.jichangyyds.com/brands/ceshi/) | 标准版 | 200GB | ¥18/月 | ¥0.09 |
"""
    entries, deals = parse_jichangyyds_markdown(md)
    assert len(entries) == 1
    e = entries[0]
    assert e["nodes"] == 45
    assert e["externalRating"] == 4.2
    assert e["benchSpeedMbps"] == 640.0
    assert e["benchLatencyMs"] == 42.0
    assert e["benchUptime"] == 97.78
    assert len(e["plans"]) == 1
    assert len(deals) == 1 and deals[0]["code"] == "TEST88"


def test_parse_monthly_price_does_not_divide_monthly_with_annual_mention():
    assert parse_monthly_price("¥25/月，支持年付8折") == 25.0
    assert parse_monthly_price("月付 ¥19.9 起，支持季付/年付") == 19.9
    assert parse_monthly_price("¥120/年") == 10.0
    assert parse_monthly_price("年付 ¥180") == 15.0
    assert parse_monthly_price("¥18 起，支持年付") == 18.0


def test_parse_everett_jsonc_and_jichangx_risk():
    jsonc = """// comment line
    {
      "no_aff": [
        {"name": "AmyTelecom", "url": "https://go.uukk.de/amytele", "coupon": "SAVE10", "lineType": "IEPL专线", "pricing": "¥240/年起", "tags": ["稳定"]}
      ],
      "defunct": [
        {"name": "DeadNet", "defunctDate": "2026-11-18", "lineType": "中转", "pricingWas": "¥9.9/月"}
      ]
    }"""
    entries, deals = parse_everett_jsonc(jsonc)
    assert len(entries) == 2
    assert entries[0]["priceMonthly"] == 20.0
    assert entries[0]["website"] == "#"
    assert entries[1]["is_risk_entry"] is True
    assert len(deals) == 1 and deals[0]["code"] == "SAVE10"

    risk_md = """| 名字 | 类型 | 警告级别 | 年份 | 最后更新 | 来源 |
| ---- | ---- | ---- | ---- | ---- | ---- |
| ~~快帆云~~ | 机场 | 跑路 | 2025 | 02.26.2024 | [反馈](https://github.com/x) |"""
    r_map, r_entries = parse_jichangx_markdown(risk_md)
    assert len(r_entries) == 1
    assert r_entries[0]["name"] == "快帆云"
    assert "跑路" in r_map[r_entries[0]["slug"]]


def test_clean_airport_name_strips_anchor_links_emojis_and_notes():
    assert clean_airport_name("[飞鸟云](#feiniaoyun)") == "飞鸟云"
    assert clean_airport_name("[果冻加速](#果冻加速)") == "果冻加速"
    assert clean_airport_name("🛫 便宜机场") == "便宜机场"
    assert clean_airport_name("Kycloud（需注意交易所可能扣除 1U 手续费，到账金额需与订单一致）") == "Kycloud"
    assert clean_airport_name("海獭（约8.33元/月，25元/季，50G/月）") == "海獭"
    assert clean_airport_name("忍者云(限老用户)") == "忍者云"
    assert clean_airport_name("sogo云 / Sogo云") == "Sogo云"
    assert clean_airport_name("Foo&Friends.") == "Foo&Friends"
    assert clean_airport_name("1. 极连云") == "极连云"
    assert clean_airport_name("69云") == "69云"


def test_is_valid_airport_name_rejects_keywords_sentences_and_multibrand():
    # Reject non-airport keywords, clients, protocols, streaming, multi-brand, sentences
    for bad in (
        "TAG 国际站、Kycloud",
        "Clash Verge",
        "Shadowrocket",
        "小火箭机场",
        "小飞机",
        "科学上网",
        "稳定梯子",
        "便宜机场推荐",
        "VLESS",
        "IEPL专线",
        "ChatGPT",
        "Netflix",
        "支付宝",
        "基础版",
        "¥15/月",
        "100GB",
        "2026",
        "云梯",
        "适用人群：新手",
    ):
        assert not is_valid_airport_name(bad), f"Expected noise name to be rejected: {bad}"

    # Accept genuine airport brands (including meme-named ones with real domains/prices)
    for good in (
        "极连云",
        "FlowerCloud",
        "U1S1",
        "69云",
        "魔戒机场",
        "赔钱机场",
        "一分机场",
        "海獭（约8.33元/月，25元/季，50G/月）",
        "[飞鸟云](#feiniaoyun)",
    ):
        assert is_valid_airport_name(good), f"Expected real airport to be accepted: {good}"

    # Literal brand "便宜机场" is only allowed when backed by a real non-competitor URL
    assert not is_valid_airport_name("便宜机场", has_real_url=False)
    assert is_valid_airport_name("🛫 便宜机场", has_real_url=True)


def test_make_slug_avoids_mixed_cjk_generic_collisions():
    assert make_slug("喵喵VPN").startswith("ap-")
    assert make_slug("快雷GO").startswith("ap-")
    assert make_slug("极速Cloud").startswith("ap-")
    assert make_slug("速鹰666").startswith("ap-")
    assert make_slug("69云").startswith("ap-")
    assert make_slug("喵喵VPN") != make_slug("豆豆VPN")
    assert make_slug("快雷GO") != make_slug("风行GO")
    assert make_slug("[飞鸟云](#feiniaoyun)") == make_slug("飞鸟云")
    # Pure ASCII and distinctive mixed slugs stay stable
    assert make_slug("Forest") == "forest"
    assert make_slug("Sogo云") == "sogo"
    assert make_slug("KTM机场") == "ktm"


def test_markdown_table_rejects_scenario_client_and_plan_tables():
    noisy_md = """
### 场景推荐
| 使用场景 | 推荐机场 | 选择重点 |
| --- | --- | --- |
| 重度 AI | TAG 国际站、Kycloud | 原生 IP |
| 低价入门 | Kycloud（需注意交易所可能扣除 1U 手续费，到账金额需与订单一致） | 支持支付宝 |

### 常见客户端
| 客户端名称 | 支持平台 | 下载链接 |
| --- | --- | --- |
| Clash Verge | Win/Mac | https://example.org/clash |
| Shadowrocket | iOS | https://example.org/sr |

### 套餐对比
| 套餐名称 | 流量 | 价格 |
| --- | --- | --- |
| 基础版 | 100GB | ¥15/月 |
| 旗舰版 | 500GB | ¥45/月 |

### 真实机场目录
| 机场名称 | 月付价格 | 线路类型 | 官网链接 |
| --- | --- | --- | --- |
| [飞鸟云](#feiniaoyun) | ¥10/月 | IEPL专线 | https://feiniaoyun.top/ |
| 🛫 便宜机场 | ¥15/月 | BGP | https://便宜机场.co |
| 小火箭机场 | ¥15/月 | BGP | https://jichanghaobang.com/review/sr |
| 龙猫云 | ¥15/月 | IPLC | https://inv06.lmaff01.cc/ |
"""
    rows = parse_markdown_table(noisy_md, strict=True)
    names = [r["name"] for r in rows]
    assert names == ["飞鸟云", "便宜机场", "龙猫云"]
    assert sanitize_website_url("https://jichanghaobang.com/review/lingmao/") == "#"
    assert sanitize_website_url("https://zutizi.com/cotota") == "#"
    assert sanitize_website_url("https://2027tizi.top/brands/echo/") == "#"
    assert sanitize_website_url("https://yifenjichang.net/go/breeze/") == "#"


def test_multi_alias_brand_and_risk_deduplication():
    assert normalize_brand_key("微风网络") == normalize_brand_key("微风")
    assert normalize_brand_key("灵猫网络") == normalize_brand_key("灵猫")
    assert normalize_brand_key("魔戒机场") == normalize_brand_key("魔戒")
    assert normalize_brand_key("边界云加速器") == normalize_brand_key("[边界云](#边界云)")
    assert normalize_brand_key("NiceCloud") == normalize_brand_key("Nice加速专线机场")
    assert normalize_brand_key("KTM机场") == normalize_brand_key("KTM Cloud")
    assert normalize_brand_key("次元雲") == normalize_brand_key("次元云")
    assert normalize_brand_key("花云") == normalize_brand_key("FlowerCloud")
    assert normalize_brand_key("边缘节点") == normalize_brand_key("edgenova")
    # Ensure distinct CJK brands with different price tiers do NOT falsely collide
    assert normalize_brand_key("极速Cloud") != normalize_brand_key("极速机场")
    assert normalize_brand_key("极速云") != normalize_brand_key("极速机场")

    assert "fccloud" in extract_alias_keys("SFCloud / FCCloud")
    assert "dlercloud" in extract_alias_keys("洞墙（DlerCloud）")

    merger = CatalogMerger()
    merger.add_or_merge({"name": "[飞鸟云](#feiniaoyun)", "website": "#", "priceMonthly": 15.0})
    merger.add_or_merge({"name": "飞鸟云", "website": "https://feiniaoyun.top/", "priceMonthly": 10.0, "priceExplicit": True})
    merger.add_or_merge({"name": "边缘节点", "website": "https://evervip01.edgenovaaff.com/", "priceMonthly": 15.0})
    merger.add_or_merge({"name": "edgenova", "website": "#", "priceMonthly": 15.0, "nodes": 42})
    merger.add_or_merge({"name": "SFCloud / FCCloud", "website": "#", "priceMonthly": 15.0})
    merger.add_or_merge({"name": "FCCloud", "website": "#", "priceMonthly": 10.0, "is_risk_entry": True, "risk_reason": "社区公开风险清单记录：跑路（2025）。"})
    merger.add_or_merge({"name": "sogo云 / Sogo云", "website": "#", "priceMonthly": 15.0})
    merger.add_or_merge({"name": "Sogo云", "website": "#", "priceMonthly": 15.9, "is_risk_entry": True, "risk_reason": "已下架"})
    merger.add_or_merge({"name": "NiceCloud", "website": "#", "priceMonthly": 12.0})
    merger.add_or_merge({"name": "Nice加速专线机场", "website": "#", "priceMonthly": 12.0})
    merger.add_or_merge({"name": "KTM机场", "website": "#", "priceMonthly": 15.0})
    merger.add_or_merge({"name": "KTM Cloud", "website": "#", "priceMonthly": 15.0})

    assert len(merger.entries) == 6
    by_norm = {normalize_brand_key(e["name"]): e for e in merger.entries}
    assert by_norm["飞鸟云"]["website"] == "https://feiniaoyun.top/"
    assert by_norm["飞鸟云"]["priceMonthly"] == 10.0
    assert by_norm["edgenova"]["nodes"] == 42
    assert by_norm["edgenova"]["website"] == "https://evervip01.edgenovaaff.com/"
    assert by_norm["fccloud"]["is_risk_entry"] is True
    assert by_norm["sogo云"]["is_risk_entry"] is True

    # Ensure OSS sample repos and distinct CJK brands NEVER falsely merge together
    oss_merger = CatalogMerger()
    oss_merger.add_or_merge({"slug": "nomorewalls-oss", "name": "NoMoreWalls 开源样本", "public_subscription_url": "https://a", "website": "https://github.com/peasoft/NoMoreWalls"}, validate_name=False)
    oss_merger.add_or_merge({"slug": "pawdroid-free-oss", "name": "Pawdroid 开源样本", "public_subscription_url": "https://b", "website": "https://github.com/Pawdroid/Free-servers"}, validate_name=False)
    oss_merger.add_or_merge({"slug": "barry-v2ray-oss", "name": "Barry-V2ray 开源样本", "public_subscription_url": "https://c", "website": "https://github.com/barry-far/V2ray-Config"}, validate_name=False)
    oss_merger.add_or_merge({"name": "极速机场", "website": "#", "priceMonthly": 1.0})
    oss_merger.add_or_merge({"name": "极速Cloud", "website": "#", "priceMonthly": 30.0})
    assert len(oss_merger.entries) == 5

    assert is_likely_airport_directory_repo("someone/airport-recommendation-2026", "2026 机场推荐") is True
    assert is_likely_airport_directory_repo("MetaCubeX/mihomo", "Another Mihomo Kernel") is False
    assert is_likely_airport_directory_repo("Will9529/LBird-Airport-Review", "机场测评") is False
