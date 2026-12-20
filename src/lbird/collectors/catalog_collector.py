from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import yaml

from lbird.http_client import PoliteHttpClient


AFF_SHORTENERS = {
    "go.uukk.de",
    "bit.ly",
    "tinyurl.com",
    "t.cn",
    "is.gd",
    "dwz.cn",
    "shorturl.at",
    "rebrand.ly",
}
REVIEW_HOST_STRIP = {
    "jichangyyds.com",
    "www.jichangyyds.com",
    "vpsknow.com",
    "www.vpsknow.com",
    "jichanghaobang.com",
    "www.jichanghaobang.com",
    "zutizi.com",
    "www.zutizi.com",
    "2027tizi.top",
    "www.2027tizi.top",
    "yifenjichang.net",
    "www.yifenjichang.net",
    "jichangcnweb.com",
    "www.jichangcnweb.com",
    "jctuijian.com",
    "www.jctuijian.com",
    "duyaoss.com",
    "www.duyaoss.com",
    "gate-rank.com",
    "www.gate-rank.com",
}
AFF_QUERY_KEYS = {"aff", "code", "ref", "invite", "invite_code", "from", "utm_source", "utm_medium", "utm_campaign"}
ROUTE_KEYWORDS = ("IEPL", "IPLC", "CN2", "BGP", "中转")
STREAMING_KEYWORDS = ("Netflix", "ChatGPT", "Disney+", "YouTube", "TikTok")
PRICE_MONTHLY_RE = re.compile(r"[¥￥]\s*(\d+(?:\.\d+)?)\s*(?:/\s*(月|年)|起)?", re.I)
EXPLICIT_MONTHLY_RE = re.compile(r"[¥￥]\s*(\d+(?:\.\d+)?)\s*/\s*月", re.I)
NODES_TEXT_RE = re.compile(r"(\d{1,4})\s*[+＋]?\s*(?:个|条)?\s*节点")
AVAIL_TOTAL_RE = re.compile(r"(\d{1,4})\s*/\s*(\d{1,4})")
SPEED_MBS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*MB/s", re.I)
LATENCY_MS_RE = re.compile(r"(\d+(?:\.\d+)?)\s*ms", re.I)
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
MD_ANY_LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\([^)]*\)")
HTML_TAG_RE = re.compile(r"<[^>]+>")
EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\uFE0F\u200D]+"
)
LEADING_LIST_PREFIX_RE = re.compile(
    r"^\s*(?:\d{1,3}\s*[.、)）]\s*|no\.?\s*\d{1,3}\s*|[#•·▪▸►→★☆]+\s*)",
    re.I,
)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

# Common Traditional -> Simplified character folding for brand deduplication
_TRAD_CHARS = (
    "雲網絡機場飛鳥貓龍魚漁鯊鯨鷹龜風電閃藍紅綠黃銀鐵鑽寶極樂夢邊遠達連過進動"
    "華國際專線門開關牆鏈點灣島環廣優價幣號碼輕語聽說論評測試驗證記錄總結統維護"
    "穩節氣靈隱獨獵歡歲歸殼財賠貝貨質費資購賣贈賞賽贊贏級紛紡納紐紗紙細紹終組"
    "結絕給絲經緊練織繪繞繩續纖纜獅獸豬雞鴨鵝鴿鴻鶴鷗鳳鴉鵬鵲廠廳庫廈廟應慶懷"
    "戲戰擇擊擋擠擬擴擺擾攝攜攤攪攬敵數整斷舊時曉曆暫書會術殺雜權條來楊傑構槍"
    "楓業標樞樣樹橋檢檔欄櫻歐漢沒沖決況泉澤潔淺漿澆濁濟渾湊湧湯準溝溫滄滅滬滯"
    "滲滾滿漂漆漏演漠漣漫漲漸潛潤潮潰澄激濃濕濤濫濱濾瀉瀏瀧瀨瀝瀟瀾灑灘災烏煙"
    "煩煉煥熱燃燈燒營燦燭爆爐爛爭爺爾牌牽犧狀猶獎獲獻璽瓊產畫異當疊瘋療發盜盡"
    "監盤盧眾睜瞞矚矯確礙礦礫礬禮稱積競筆筍築策籌簽簡算管箭箱範篇篩籠籤籬粵糧"
    "糰買貸貼貴貶貿賀賄賈賊賑賓賜賢賤賦賬賭賴賺贖趕趙趨躍蹤踴踐跡車軌軍軒軟較"
    "載輔輛輝輩輪輯輸輻轉轟辦辭辯農迅迎近返迪迫迭述迷追退送適逃逆選遜透逐遞途"
    "這通逛逝逞造逢逸逼遇遊運遍道違遙遣遭遮遲遷遺避邀邁還邏郵鄉鄭鄰醬釋釐針釣"
    "鈴銅銘銜銷鋒鋼錢錦錯錫鍵鍾鎮鏡鑄鑒長閉閏閒間閣閱闊闡隊階陸陳陽陰陣險隨隻"
    "雙離難霧露霸靜韓韻響頁頂項順須預頑頓頒領頭頻顆題額顏願顛類顧顯飄飯飲飾飽"
    "餅養餐餘館馬馭馳驅駁駐駕駝駛駭驗駿騎騙騷驟體髮鬆鬧鬱魂鯉鹽麗麥麵麻點黨齊"
    "齒齡龐"
)
_SIMP_CHARS = (
    "云网络机场飞鸟猫龙鱼渔鲨鲸鹰龟风电闪蓝红绿黄银铁钻宝极乐梦边远达连过进动"
    "华国际专线门开关墙链点湾岛环广优价币号码轻语听说论评测试验证记录总结统维护"
    "稳节气灵隐独猎欢岁归壳财赔贝货质费资购买赠赏赛赞赢级纷纺纳纽纱纸细绍终组"
    "结绝给丝经紧练织绘绕绳续纤缆狮兽猪鸡鸭鹅鸽鸿鹤鸥凤鸦鹏鹊厂厅库厦庙应庆怀"
    "戏战择击挡挤拟扩摆扰摄携摊搅揽敌数整断旧时晓历暂书会术杀杂权条来杨杰构枪"
    "枫业标枢样树桥检档栏樱欧汉没冲决况泉泽洁浅浆浇浊济浑凑涌汤准沟温沧灭沪滞"
    "渗滚满漂漆漏演漠涟漫涨渐潜润潮溃澄激浓湿涛滥滨滤泻浏泷濑沥潇澜洒滩灾乌烟"
    "烦炼焕热燃灯烧营灿烛爆炉烂争爷尔牌牵犠状犹奖获献玺琼产画异当叠疯疗发盗尽"
    "监盘卢众睁瞒瞩矫确碍矿砾矾礼称积竞笔笋筑策筹签简算管箭箱范篇筛笼签篱粤粮"
    "团买贷贴贵贬贸贺贿贾贼赈宾赐贤贱赋账赌赖赚赎赶赵趋跃踪踊践迹车轨军轩软较"
    "载辅辆辉辈轮辑输辐转轰办辞辩农迅迎近返迪迫迭述迷追退送适逃逆选逊透逐递途"
    "这通逛逝逞造逢逸逼遇游运遍道违遥遣遭遮迟迁遗避邀迈还逻邮乡郑邻酱释厘针钓"
    "铃铜铭衔销锋钢钱锦错锡键钟镇镜铸鉴长闭闰闲间阁阅阔阐队阶陆陈阳阴阵险随只"
    "双离难雾露霸静韩韵响页顶项顺须预顽顿颁领头频颗题额颜愿颠类顾显飘饭饮饰饱"
    "饼养餐余馆马驭驰驱驳驻驾驼驶骇验骏骑骗骚骤体发松闹郁魂鲤盐丽麦面麻点党齐"
    "齿龄庞"
)
# Build translation map safely (zip stops cleanly at equal lengths; fix 犠->牺)
_SIMP_CHARS = _SIMP_CHARS.replace("犠", "牺")
assert len(_TRAD_CHARS) == len(_SIMP_CHARS), "TRAD/SIMP table length mismatch"
TRAD_TO_SIMP_TABLE = str.maketrans(_TRAD_CHARS, _SIMP_CHARS)


def to_simplified(text: str) -> str:
    return (text or "").translate(TRAD_TO_SIMP_TABLE)


# Generic ASCII tokens that MUST NOT become standalone slugs when mixed with CJK
GENERIC_ASCII_SLUGS = {
    "vpn",
    "cloud",
    "go",
    "net",
    "network",
    "pro",
    "vip",
    "v2",
    "ss",
    "ssr",
    "app",
    "hub",
    "air",
    "top",
    "max",
    "plus",
    "mini",
    "free",
    "fast",
    "speed",
    "happy",
    "super",
    "one",
    "best",
    "new",
    "node",
    "nodes",
    "link",
    "line",
    "proxy",
    "cdn",
    "dns",
    "web",
    "sub",
    "bot",
    "api",
    "ios",
    "mac",
    "win",
    "pc",
    "ai",
    "tv",
    "cn",
    "hk",
    "jp",
    "sg",
    "us",
    "tw",
    "uk",
    "de",
    "airport",
}

# Parenthetical note cues: if inside (...) or （...） looks like a price/caveat/status note, strip it
PAREN_NOTE_CUES = (
    "需注意",
    "注意",
    "约",
    "元/",
    "/月",
    "/季",
    "/年",
    "月付",
    "季付",
    "年付",
    "手续费",
    "交易所",
    "到账",
    "限老用户",
    "限新用户",
    "暂停",
    "停止",
    "已跑路",
    "跑路",
    "疑似",
    "推荐",
    "适合",
    "实测",
    "直连",
    "专线",
    "中转",
    "支持",
    "不限",
    "官网",
    "优惠",
    "试用",
    "按量",
    "免费",
    "客户端",
    "套餐",
    "流量",
    "延迟",
    "速度",
    "节点",
    "老牌",
    "备用",
    "入口",
    "便宜",
    "稳定",
    "gb",
    "tb",
    "mbps",
    "usdt",
    "1u",
)
PAREN_BLOCK_RE = re.compile(r"\s*[（(]([^（）()]*)[）)]")

# Suffixes stripped to normalize brand keys:
# CJK suffixes can be stripped from any stem (>= 2 chars); ASCII suffixes only when remaining stem is pure ASCII (>= 2 chars).
CJK_BRAND_SUFFIXES = (
    "开源聚合样本",
    "开源样本",
    "免费节点",
    "加速专线机场",
    "专线机场",
    "加速器",
    "加速专线",
    "加速",
    "网络",
    "机场",
    "官网",
    "官方",
    "国际站",
    "航线",
    "班机",
    "节点",
)
ASCII_BRAND_SUFFIXES = ("network", "airport", "proxy", "cloud", "nodes", "node", "vpn", "net", "ssr", "v2ray")

# Verified bilingual / rebrand alias groups (all normalize to the first canonical key)
KNOWN_ALIAS_GROUPS: tuple[tuple[str, ...], ...] = (
    ("flowercloud", "花云", "flower"),
    ("edgenova", "边缘节点"),
    ("justmysocks", "搬瓦工官方jms", "搬瓦工jms", "jms"),
    ("westdata", "西部数据", "西数"),
    ("m78", "m78星云", "m78光之国"),
    ("immtelecom", "immtele"),
    ("amytelecom", "amytele"),
    ("tomatocloud", "番茄v2", "番茄云"),
    ("bigairport", "大机场"),
    ("dlercloud", "洞墙", "dler"),
    ("clm", "冲浪猫"),
    ("teacat", "茶猫"),
    ("bhcloud", "蜂巢"),
    ("v2club", "蓝岸"),
    ("白月光", "byg"),
    ("无忧链接", "worryfree"),
    ("可信云", "kosing"),
    ("速界", "speedworld"),
    ("xfltd", "养鸡场"),
    ("飞鸟云", "feiniaoyun"),
    ("一枝红杏", "yizhihongxing"),
)
ALIAS_CANONICAL_MAP: dict[str, str] = {}
for _grp in KNOWN_ALIAS_GROUPS:
    _canon = _grp[0]
    for _alias in _grp:
        ALIAS_CANONICAL_MAP[_alias] = _canon

# Hard-rejected non-airport keywords (clients, protocols, streaming, regions, payments, generic SEO/table words)
NOISE_EXACT_KEYS = {
    # Proxy clients & cores
    "clash",
    "clashverge",
    "clashvergerev",
    "clashmeta",
    "clashx",
    "clashxpro",
    "clashforwindows",
    "clashforandroid",
    "clashmi",
    "clashnyanpasu",
    "mihomo",
    "singbox",
    "v2ray",
    "v2rayn",
    "v2rayng",
    "v2rayu",
    "v2box",
    "shadowrocket",
    "小火箭",
    "小火箭机场",
    "quantumult",
    "quantumultx",
    "圈x",
    "stash",
    "loon",
    "surge",
    "nekobox",
    "nekoray",
    "hiddify",
    "karing",
    "flclash",
    "foxray",
    "streisand",
    "shadowsocks",
    "shadowsocksr",
    "passwall",
    "openclash",
    "nikki",
    "homeproxy",
    "daed",
    "matsuri",
    "sagernet",
    "kitsunebi",
    "pharos",
    "potatso",
    "oneclick",
    "小猫咪",
    "小飞机",
    # Protocols & route terms
    "ss",
    "ssr",
    "vmess",
    "vless",
    "trojan",
    "hysteria",
    "hysteria2",
    "hy2",
    "tuic",
    "anytls",
    "reality",
    "xtls",
    "wireguard",
    "openvpn",
    "ikev2",
    "naiveproxy",
    "juicity",
    "mieru",
    "iepl",
    "iplc",
    "cn2",
    "cn2gia",
    "bgp",
    "公网中转",
    "专线",
    "中转",
    "直连",
    "家宽",
    "住宅ip",
    "原生ip",
    "双isp",
    "bgp中转",
    "iepl专线",
    "iplc专线",
    "全专线",
    "高防",
    # Streaming / AI / websites
    "netflix",
    "disney",
    "disney+",
    "youtube",
    "tiktok",
    "chatgpt",
    "openai",
    "claude",
    "gemini",
    "copilot",
    "midjourney",
    "spotify",
    "hbo",
    "hulu",
    "bilibili",
    "b站",
    "telegram",
    "tg",
    "github",
    "google",
    "twitter",
    "instagram",
    "facebook",
    "whatsapp",
    "discord",
    "steam",
    # Payment & regions
    "支付宝",
    "微信",
    "微信支付",
    "alipay",
    "wechat",
    "usdt",
    "paypal",
    "stripe",
    "银联",
    "信用卡",
    "香港",
    "日本",
    "新加坡",
    "美国",
    "台湾",
    "韩国",
    "英国",
    "德国",
    "欧洲",
    "北美",
    "东南亚",
    "全球",
    # Generic proxy/SEO/table/plan words
    "科学上网",
    "翻墙",
    "梯子",
    "vpn",
    "免费vpn",
    "高速vpn",
    "稳定梯子",
    "好用梯子",
    "稳定机场",
    "便宜机场推荐",
    "高速机场",
    "优质机场",
    "性价比机场",
    "小众机场",
    "老牌机场",
    "一线机场",
    "二线机场",
    "三线机场",
    "高端机场",
    "贵族机场",
    "公益机场",
    "免费机场",
    "一元机场推荐",
    "按量机场",
    "不限时机场",
    "直连机场",
    "中转机场",
    "专线机场",
    "游戏机场",
    "流媒体机场",
    "ai机场",
    "chatgpt机场",
    "机场",
    "机场推荐",
    "机场评测",
    "机场测评",
    "机场排行",
    "机场榜单",
    "机场导航",
    "机场名称",
    "机场品牌",
    "推荐机场",
    "名称",
    "名字",
    "品牌",
    "服务商",
    "套餐",
    "套餐名称",
    "价格",
    "月付",
    "年付",
    "季付",
    "流量",
    "节点",
    "节点数",
    "线路",
    "协议",
    "客户端",
    "官网",
    "官网链接",
    "直达官网",
    "优惠码",
    "折扣",
    "评分",
    "状态",
    "场景",
    "使用场景",
    "人群",
    "适用人群",
    "特点",
    "亮点",
    "优势",
    "缺点",
    "简介",
    "说明",
    "备注",
    "链接",
    "地址",
    "入口",
    "订阅",
    "节点订阅",
    "免费节点",
    "开源节点",
    "自建节点",
    "自建vps",
    "搬瓦工",
    "vps",
    "云服务器",
    "代理",
    "代理ip",
    "节点池",
    "订阅转换",
    "不限流量",
    "不限设备",
    "按量付费",
    "免费试用",
    "流媒体解锁",
    "高速稳定",
    "基础版",
    "标准版",
    "进阶版",
    "专业版",
    "旗舰版",
    "轻量版",
    "入门版",
    "体验版",
    "企业版",
    "个人版",
    "团队版",
    "月付套餐",
    "季付套餐",
    "年付套餐",
    "不限时套餐",
    "按量套餐",
    "暂无",
    "无",
    "未知",
    "其他",
    "以上",
    "以下",
    "全部",
    "合计",
    "平均",
    "总计",
    "测试",
    "总结",
    "注意",
    "na",
    "n/a",
    "tbd",
    "none",
    "null",
    "true",
    "false",
    "unknown",
    "other",
    "all",
    "total",
    "summary",
    "note",
    "notes",
    "price",
    "plan",
    "plans",
    "free",
    "trial",
    "recommend",
    "recommended",
}

# Soft generic keywords: rejected unless backed by a verified non-competitor website URL
SOFT_NOISE_KEYS = {
    "云梯",
    "梯子",
    "翻墙",
    "专线",
    "快连",
    "代理",
    "加速器",
    "节点",
}

NOISE_PHRASE_SUBSTRINGS = (
    "需注意",
    "建议",
    "适合",
    "推荐指数",
    "推荐理由",
    "注意事项",
    "使用方法",
    "配置教程",
    "购买指南",
    "如何选择",
    "怎么选",
    "为什么",
    "点击",
    "查看",
    "详情",
    "了解更多",
    "暂不",
    "详见",
    "以官网为准",
    "不建议",
    "仅供参考",
    "测试中",
    "待补充",
    "排行榜",
    "榜单",
    "合集",
    "导航",
    "目录",
    "索引",
    "评测",
    "测评",
    "对比",
    "避坑",
    "跑路名单",
    "黑名单",
    "白名单",
    "手续费",
    "交易所",
    "到账金额",
)

SENTENCE_OR_MULTI_PUNCT_RE = re.compile(r"[。！？!?：:；;，,、]")
PRICE_OR_METRIC_RE = re.compile(
    r"^(?:[¥￥$]\s*\d+(?:\.\d+)?(?:\s*[/每]\s*.*|起|元)?|\d+(?:\.\d+)?\s*(?:元|rmb|usd|u|gb|tb|mb|g|t|m|ms|mbps|mb/s|kb/s|折|%|天|月|季|年|台|个|人|次)(?:\s*[/每]\s*.*)?)$",
    re.I,
)
PURE_NUM_OR_PUNCT_RE = re.compile(r"^[\d\s\-_./:+*%¥￥$#]+$")
NOISE_SEO_COMPOUND_RE = re.compile(
    r"^(?:最?便宜|最?好用|最?稳定|最?强|推荐|热门|靠谱|高速|低价|高性价比|免费|公益|小众|老牌|一线|二线|三线|高端|专业|外贸|跨境|流媒体|游戏|学习|办公|苹果|安卓|电脑|手机|windows|macos|ios|android|clash|v2ray|shadowrocket|小火箭|科学上网|翻墙)(?:的)?(?:机场|梯子|vpn|节点|代理|专线|加速器)(?:推荐|评测|测评|排行|合集|导航|榜单)?$",
    re.I,
)

# Non-airport markdown table header patterns
NON_AIRPORT_TABLE_HINTS = (
    "使用场景",
    "适用人群",
    "选择重点",
    "场景",
    "客户端",
    "软件名称",
    "协议名称",
    "套餐名称",
    "方案名称",
    "测速工具",
    "常见问题",
    "术语",
    "配置项",
    "更新日志",
    "版本",
    "步骤",
    "命令",
    "运营商",
)
GENERIC_NAME_COL_EXCLUDES = (
    "套餐",
    "协议",
    "软件",
    "客户端",
    "节点",
    "地区",
    "国家",
    "线路",
    "项目",
    "脚本",
    "工具",
    "方案",
    "场景",
    "版本",
    "优惠",
    "活动",
    "支付",
)


def _strip_noisy_parens(name: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        inner = (match.group(1) or "").strip()
        if not inner:
            return ""
        inner_low = inner.lower()
        if (
            len(inner) > 14
            or SENTENCE_OR_MULTI_PUNCT_RE.search(inner)
            or any(cue in inner_low for cue in PAREN_NOTE_CUES)
            or re.search(r"\d+\s*(?:元|u|gb|g|tb|月|季|年|折|%|ms)", inner_low)
        ):
            return ""
        return match.group(0)

    return PAREN_BLOCK_RE.sub(_repl, name)


def clean_airport_name(raw: str) -> str:
    """Clean raw markdown/table text into a canonical display airport name."""
    text = str(raw or "").strip()
    if not text:
        return ""
    # Replace markdown links [label](url or #anchor) -> label; strip markdown images ![alt](url)
    text = MD_ANY_LINK_RE.sub(lambda m: "" if m.group(1) == "!" else m.group(2), text)
    text = HTML_TAG_RE.sub(" ", text)
    text = EMOJI_RE.sub(" ", text)
    text = re.sub(r"[*`~]+", "", text)
    text = re.sub(r"(?:^|\s)_+|_+(?=\s|$)", " ", text)
    text = LEADING_LIST_PREFIX_RE.sub("", text)
    text = _strip_noisy_parens(text)
    text = re.sub(r"\s+", " ", text).strip()
    # Collapse duplicate slash forms like "sogo云 / Sogo云" -> "Sogo云" (skip price expressions like "¥15/月")
    if ("/" in text or "｜" in text or "|" in text) and not re.search(r"[¥￥$]\s*\d", text):
        parts = [p.strip() for p in re.split(r"\s*[/|｜]\s*", text) if p.strip()]
        if len(parts) >= 2:
            dedup_parts: list[str] = []
            seen_keys: set[str] = set()
            for p in parts:
                k = re.sub(r"[\s_\-]+", "", to_simplified(p).lower())
                if k and k not in seen_keys:
                    seen_keys.add(k)
                    dedup_parts.append(p)
                elif k in seen_keys and dedup_parts:
                    # Prefer better-cased variant (e.g. "Sogo云" over "sogo云")
                    for idx, existing_p in enumerate(dedup_parts):
                        if re.sub(r"[\s_\-]+", "", to_simplified(existing_p).lower()) == k:
                            if any(ch.isupper() for ch in p) and not any(ch.isupper() for ch in existing_p):
                                dedup_parts[idx] = p
                            break
            text = " / ".join(dedup_parts)
    # Trim dangling punctuation at edges (preserving internal & / + / -)
    text = text.strip(" \t\r\n.,;:：；、|/\\-–—·•・")
    return text[:80]


def normalize_brand_key(name: str) -> str:
    """Normalize an airport name into a simplified, suffix-stripped canonical brand key."""
    cleaned = clean_airport_name(name)
    if not cleaned:
        return ""
    s = to_simplified(cleaned).lower()
    s = re.sub(r"[\s\-_·•・.|｜/\\()（）【】[\]「」『』]+", "", s)
    if not s:
        return ""
    if s in ALIAS_CANONICAL_MAP:
        return ALIAS_CANONICAL_MAP[s]
    # Iteratively strip trailing brand suffixes safely
    changed = True
    while changed and len(s) >= 2:
        changed = False
        for suf in CJK_BRAND_SUFFIXES:
            if s.endswith(suf) and len(s) - len(suf) >= 2:
                s = s[: -len(suf)]
                changed = True
                break
        if changed:
            continue
        for suf in ASCII_BRAND_SUFFIXES:
            if s.endswith(suf):
                stem = s[: -len(suf)]
                # Only strip ASCII suffixes when stem is pure ASCII (>= 3 chars) so "极速Cloud" != "极速机场" and 2-letter acronyms stay distinct
                if len(stem) >= 3 and re.fullmatch(r"[a-z0-9]+", stem):
                    s = stem
                    changed = True
                    break
    return ALIAS_CANONICAL_MAP.get(s, s)


# Generic tokens that must never be emitted as standalone alias keys in bilingual splits
NON_ALIAS_GENERIC_KEYS = {
    "开源样本",
    "开源聚合样本",
    "开源聚合",
    "聚合样本",
    "开源",
    "加速",
    "加速器",
    "加速专线",
    "加速专线机场",
    "专线机场",
    "专线",
    "网络",
    "机场",
    "免费节点",
    "节点",
    "云机场",
    "官方",
    "官网",
    "国际站",
    "航线",
    "班机",
    "极速",
    "高速",
    "超级",
    "顶级",
    "快速",
    "稳定",
    "便宜",
    "免费",
}


def extract_alias_keys(name: str) -> set[str]:
    """Extract all normalized brand alias keys (full, slash parts, parenthetical, bilingual splits)."""
    cleaned = clean_airport_name(name)
    if not cleaned:
        return set()
    keys: set[str] = set()

    def _add_candidate(raw_part: str) -> None:
        part = raw_part.strip()
        if not part:
            return
        compact = re.sub(r"[\s\-_·•・.|｜/\\()（）【】[\]「」『』]+", "", to_simplified(part).lower())
        if (
            len(compact) >= 2
            and compact not in GENERIC_ASCII_SLUGS
            and compact not in NOISE_EXACT_KEYS
            and compact not in NON_ALIAS_GENERIC_KEYS
        ):
            keys.add(ALIAS_CANONICAL_MAP.get(compact, compact))
        norm = normalize_brand_key(part)
        if (
            len(norm) >= 2
            and norm not in GENERIC_ASCII_SLUGS
            and norm not in NOISE_EXACT_KEYS
            and norm not in NON_ALIAS_GENERIC_KEYS
        ):
            keys.add(norm)

    _add_candidate(cleaned)

    # Slash-separated aliases: "SFCloud / FCCloud", "冲浪猫/CLM", "BHcloud / 蜂巢"
    if re.search(r"[/|｜]", cleaned):
        for seg in re.split(r"\s*[/|｜]\s*", cleaned):
            _add_candidate(seg)

    # Parenthetical aliases: "洞墙（DlerCloud）", "Teacat（茶猫）", "光速云(Mitce)", "一枝红杏（Yizhihongxing）"
    parens = re.findall(r"[（(]([^（）()]+)[）)]", cleaned)
    if parens:
        outside = re.sub(r"[（(][^（）()]*[）)]", " ", cleaned).strip()
        _add_candidate(outside)
        for inner in parens:
            _add_candidate(inner)

    # Bilingual CJK + ASCII combo: "大机场 Big Airport", "白月光 BYG", "WESTDATA西数"
    # Skip splitting when the ASCII token is a generic word ("极速Cloud", "喵喵VPN", "快雷GO")
    # or the CJK part is purely a generic suffix ("NoMoreWalls 开源样本", "Nice加速专线机场").
    no_paren = re.sub(r"[（(][^（）()]*[）)]", " ", cleaned)
    if CJK_RE.search(no_paren) and re.search(r"[A-Za-z]", no_paren):
        cjk_only = "".join(re.findall(r"[\u4e00-\u9fff]+", no_paren))
        ascii_only = "".join(re.findall(r"[A-Za-z0-9]+", no_paren))
        ascii_low = ascii_only.lower()
        cjk_simp = to_simplified(cjk_only)
        ascii_is_brand = len(ascii_only) >= 3 and ascii_low not in GENERIC_ASCII_SLUGS and ascii_low not in NOISE_EXACT_KEYS
        cjk_norm = normalize_brand_key(cjk_simp)
        cjk_is_brand = (
            len(cjk_simp) >= 2
            and cjk_simp not in NON_ALIAS_GENERIC_KEYS
            and cjk_simp not in NOISE_EXACT_KEYS
            and cjk_simp not in SOFT_NOISE_KEYS
            and len(cjk_norm) >= 2
            and cjk_norm not in NON_ALIAS_GENERIC_KEYS
            and cjk_norm not in NOISE_EXACT_KEYS
            and cjk_norm not in SOFT_NOISE_KEYS
        )
        if ascii_is_brand:
            _add_candidate(ascii_only)
        if ascii_is_brand and cjk_is_brand:
            _add_candidate(cjk_simp)

    return keys


def is_valid_airport_name(name: str, *, has_real_url: bool = False, strict: bool = False) -> bool:
    """Return True if `name` looks like a genuine airport brand rather than a keyword, sentence, or multi-brand cell."""
    cleaned = clean_airport_name(name)
    if not cleaned:
        return False
    if len(cleaned) < 2 or len(cleaned) > 28:
        return False
    if len(cleaned.split()) > 4:
        return False
    if SENTENCE_OR_MULTI_PUNCT_RE.search(cleaned):
        return False
    if PURE_NUM_OR_PUNCT_RE.fullmatch(cleaned):
        return False
    if PRICE_OR_METRIC_RE.fullmatch(cleaned):
        return False

    simp_low = to_simplified(cleaned).lower()
    compact = re.sub(r"[\s\-_·•・.|｜/\\()（）【】[\]]+", "", simp_low)
    if len(compact) < 2:
        return False
    if compact in NOISE_EXACT_KEYS:
        return False
    if any(phrase in simp_low for phrase in NOISE_PHRASE_SUBSTRINGS):
        return False

    # Reject compound SEO keywords like "便宜机场推荐", "小火箭机场", "稳定梯子", "免费VPN"
    # Note: allow literal brand "便宜机场" ONLY when backed by a real domain (e.g. 便宜机场.co) and not strict SEO spam.
    if NOISE_SEO_COMPOUND_RE.fullmatch(compact):
        if not (has_real_url and compact in {"便宜机场"}):
            return False

    if not has_real_url and compact in SOFT_NOISE_KEYS:
        return False

    if strict:
        # Extra strict gate for untrusted GitHub auto-discovery tables
        if compact in SOFT_NOISE_KEYS:
            return False
        if re.search(r"(?:教程|指南|下载|安装|配置|订阅转换|节点池|测速|公益)", simp_low):
            return False

    return True


def make_slug(raw_name: str, raw_slug: str = "") -> str:
    explicit = (raw_slug or "").strip().lower()
    if explicit:
        ascii_explicit = re.sub(r"[^a-z0-9-_]", "-", explicit)
        ascii_explicit = re.sub(r"-{2,}", "-", ascii_explicit).strip("-")
        if len(ascii_explicit) >= 2 and re.search(r"[a-z0-9]", ascii_explicit):
            return ascii_explicit[:48]

    cleaned = clean_airport_name(raw_name) or (raw_name or "").strip()
    candidate = cleaned.lower()
    has_cjk = bool(CJK_RE.search(cleaned))
    ascii_slug = re.sub(r"[^a-z0-9-_]", "-", candidate)
    ascii_slug = re.sub(r"-{2,}", "-", ascii_slug).strip("-")

    # Avoid catastrophic slug collisions like "喵喵VPN"->"vpn", "快雷GO"->"go", "极速Cloud"->"cloud", "69云"->"69", "速鹰666"->"666"
    unsafe_mixed = has_cjk and (
        not ascii_slug
        or len(ascii_slug) <= 2
        or ascii_slug.isdigit()
        or ascii_slug in GENERIC_ASCII_SLUGS
    )
    if not unsafe_mixed and len(ascii_slug) >= 2 and re.search(r"[a-z0-9]", ascii_slug):
        return ascii_slug[:48]

    clean_name = re.sub(r"\s+", "", to_simplified(cleaned).lower())
    if not clean_name:
        return ""
    digest = hashlib.sha1(clean_name.encode("utf-8")).hexdigest()[:8]
    return f"ap-{digest}"


def normalize_slug(raw: str) -> str:
    return make_slug(raw, raw)


def extract_official_host(url: str) -> str:
    clean = sanitize_website_url(url)
    if not clean or clean == "#":
        return ""
    try:
        host = (urlparse(clean).hostname or "").lower()
    except Exception:
        return ""
    if not host or host in {"github.com", "raw.githubusercontent.com"} or host.endswith(".github.com"):
        return ""
    if host.startswith("www."):
        host = host[4:]
    return host


def sanitize_website_url(url: str) -> str:
    raw = (url or "").strip()
    if not raw.startswith(("http://", "https://")):
        return "#"
    try:
        parsed = urlparse(raw)
    except Exception:
        return "#"
    host = (parsed.hostname or "").lower()
    blocked_hosts = AFF_SHORTENERS | REVIEW_HOST_STRIP
    if not host or host in blocked_hosts or any(host.endswith("." + d) for d in blocked_hosts):
        return "#"
    clean_qs = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False) if k.lower() not in AFF_QUERY_KEYS]
    frag = "" if parsed.fragment.startswith("/register") else parsed.fragment
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, urlencode(clean_qs), frag))


def parse_monthly_price(pricing_text: str, default: float = 15.0) -> float:
    text = (pricing_text or "").strip()
    if not text:
        return default
    explicit_m = EXPLICIT_MONTHLY_RE.search(text)
    if explicit_m:
        return max(0.0, min(999.0, float(explicit_m.group(1))))
    m = PRICE_MONTHLY_RE.search(text)
    if not m:
        return default
    val = float(m.group(1))
    unit = (m.group(2) or "").strip()
    has_annual_hint = unit == "年" or (("/年" in text or "年付" in text) and "月付" not in text and "/月" not in text)
    if unit == "年" or (has_annual_hint and val >= 40.0):
        val = round(val / 12.0, 2)
    return max(0.0, min(999.0, val))


def parse_routes_from_text(text: str) -> list[str]:
    upper = (text or "").upper()
    routes = [r for r in ROUTE_KEYWORDS if r.upper() in upper]
    return routes or ["BGP"]


def parse_nodes_from_text(text: str) -> int:
    m = NODES_TEXT_RE.search(text or "")
    if m:
        return int(m.group(1))
    return 0


def parse_streaming_from_text(text: str) -> list[str]:
    lower = (text or "").lower()
    found = [s for s in STREAMING_KEYWORDS if s.lower() in lower]
    return found


def load_yaml_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def _strip_jsonc(raw_text: str) -> Any:
    cleaned = [ln for ln in raw_text.splitlines() if not ln.lstrip().startswith("//")]
    return json.loads("\n".join(cleaned))


def parse_markdown_table(text: str, *, strict: bool = False) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    lines = [ln.strip() for ln in text.splitlines()]
    if len(lines) < 3:
        return rows

    i = 0
    while i < len(lines) - 2:
        if not lines[i].startswith("|") or not lines[i + 1].startswith("|"):
            i += 1
            continue
        header_cols = [re.sub(r"[*`_]", "", c).strip().lower() for c in lines[i].strip("|").split("|")]
        sep_line = lines[i + 1]
        if not re.match(r"^\|[\s:|\-]+\|$", sep_line):
            i += 1
            continue

        def _find_col(*keys: str, excludes: tuple[str, ...] = ()) -> int:
            for idx, h in enumerate(header_cols):
                if excludes and any(ex in h for ex in excludes):
                    continue
                if any(k in h for k in keys):
                    return idx
            return -1

        # Gate 1: skip scenario / client / protocol / plan-tier / glossary tables
        has_non_airport_hint = any(any(hint in h for hint in NON_AIRPORT_TABLE_HINTS) for h in header_cols)
        explicit_airport_idx = _find_col("机场名称", "机场品牌", "机场名", "airport", "provider")
        if explicit_airport_idx == -1:
            # Match bare "机场" ONLY when not paired with scenario columns ("推荐机场" in "| 场景 | 推荐机场 | 选择重点 |")
            if not has_non_airport_hint:
                explicit_airport_idx = _find_col("机场")

        generic_name_idx = _find_col("名称", "名字", "品牌", "name", "服务商", excludes=GENERIC_NAME_COL_EXCLUDES)
        name_idx = explicit_airport_idx if explicit_airport_idx != -1 else generic_name_idx

        url_idx = _find_col("官网", "链接", "url", "website", "直达", "地址")
        price_idx = _find_col("价格", "月付", "套餐", "起价", "price", "起步", "最低")
        route_idx = _find_col("线路", "类型", "route", "line", "隧道", "专线")
        nodes_idx = _find_col("节点数", "nodes", "节点")
        rating_idx = _find_col("评分", "星级", "优惠码", "折扣")

        signal_cols = sum(1 for idx in (url_idx, price_idx, route_idx, nodes_idx, rating_idx) if idx != -1 and idx != name_idx)

        # Skip tables without valid airport-catalog headers
        skip_table = False
        if name_idx == -1:
            skip_table = True
        elif has_non_airport_hint and explicit_airport_idx == -1:
            skip_table = True
        elif explicit_airport_idx == -1 and signal_cols < 2:
            skip_table = True
        elif signal_cols < 1:
            skip_table = True

        j = i + 2
        table_rows: list[dict[str, Any]] = []
        while j < len(lines) and lines[j].startswith("|") and not re.match(r"^\|[\s:|\-]+\|$", lines[j]):
            if not skip_table:
                cols = [c.strip() for c in lines[j].strip("|").split("|")]
                if len(cols) == len(header_cols):
                    raw_name_cell = cols[name_idx]
                    link_in_name = MD_LINK_RE.search(raw_name_cell)
                    clean_name = clean_airport_name(link_in_name.group(1) if link_in_name else raw_name_cell)
                    raw_url = link_in_name.group(2) if link_in_name else ""
                    if url_idx != -1 and url_idx != name_idx:
                        link_in_url = MD_LINK_RE.search(cols[url_idx])
                        if link_in_url:
                            raw_url = link_in_url.group(2)
                        elif cols[url_idx].startswith(("http://", "https://")):
                            raw_url = cols[url_idx]

                    sanitized_url = sanitize_website_url(raw_url)
                    has_real_url = sanitized_url != "#"
                    if is_valid_airport_name(clean_name, has_real_url=has_real_url, strict=strict):
                        price_cell = cols[price_idx] if price_idx != -1 else ""
                        has_explicit_price = bool(PRICE_MONTHLY_RE.search(price_cell))
                        price_val = parse_monthly_price(price_cell) if price_idx != -1 else 15.0
                        route_str = cols[route_idx] if route_idx != -1 else ""
                        parsed_routes = parse_routes_from_text(route_str)
                        has_explicit_route = any(rk.upper() in route_str.upper() for rk in ROUTE_KEYWORDS)
                        nodes_val = 0
                        if nodes_idx != -1 and cols[nodes_idx].isdigit():
                            nodes_val = int(cols[nodes_idx])
                        elif price_idx != -1:
                            nodes_val = parse_nodes_from_text(price_cell + " " + route_str)

                        # In strict (untrusted discovery) mode, require at least one concrete metadata signal
                        if strict and not (has_real_url or has_explicit_price or nodes_val > 0 or has_explicit_route):
                            j += 1
                            continue

                        slug = make_slug(clean_name)
                        if slug:
                            table_rows.append(
                                {
                                    "slug": slug,
                                    "name": clean_name[:80],
                                    "website": sanitized_url,
                                    "rawSourceUrl": raw_url,
                                    "priceMonthly": price_val,
                                    "priceExplicit": has_explicit_price,
                                    "nodes": nodes_val,
                                    "routes": parsed_routes,
                                    "tags": ["目录收录", "公开索引"],
                                    "summary": f"来自公开开源目录索引（参考线路：{'/'.join(parsed_routes)}）。",
                                }
                            )
            j += 1

        # In strict discovery mode, require >= 3 valid rows per table so random 1-2 row boxes are ignored
        if not strict or len(table_rows) >= 3:
            rows.extend(table_rows)
        i = j
    return rows


def parse_jichangyyds_markdown(raw_text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse all tables in jichangyyds-net/jichang-tuijian-shice README and merge by brand."""
    by_key: dict[str, dict[str, Any]] = {}
    entries: list[dict[str, Any]] = []
    deals: list[dict[str, Any]] = []
    lines = [ln.strip() for ln in raw_text.splitlines()]

    def _ensure_brand(cell: str) -> tuple[str | None, dict[str, Any] | None]:
        m = MD_LINK_RE.search(cell)
        name = clean_airport_name(m.group(1) if m else cell)
        if not name or not is_valid_airport_name(name):
            return None, None
        aliases = extract_alias_keys(name) or {normalize_brand_key(name)}
        for k in aliases:
            if k in by_key:
                return k, by_key[k]
        slug = make_slug(name)
        if not slug:
            return None, None
        entry = {
            "slug": slug,
            "name": name[:80],
            "website": "#",
            "priceMonthly": 15.0,
            "nodes": 0,
            "routes": ["BGP"],
            "tags": ["目录收录", "公开索引"],
            "plans": [],
            "importMethods": [],
        }
        entries.append(entry)
        primary_key = normalize_brand_key(name) or slug
        for k in aliases | {primary_key, slug}:
            if k:
                by_key[k] = entry
        return primary_key, entry

    i = 0
    while i < len(lines) - 2:
        if not lines[i].startswith("|") or not lines[i + 1].startswith("|"):
            i += 1
            continue
        headers = [re.sub(r"[*`_]", "", c).strip() for c in lines[i].strip("|").split("|")]
        if not re.match(r"^\|[\s:|\-]+\|$", lines[i + 1]):
            i += 1
            continue

        j = i + 2
        while j < len(lines) and lines[j].startswith("|") and not re.match(r"^\|[\s:|\-]+\|$", lines[j]):
            cols = [c.strip() for c in lines[j].strip("|").split("|")]
            if len(cols) != len(headers):
                j += 1
                continue
            row = dict(zip(headers, cols))

            if "机场品牌" in row:
                _, entry = _ensure_brand(row["机场品牌"])
                if entry:
                    if "最低月付" in row:
                        entry["priceMonthly"] = parse_monthly_price(row["最低月付"], entry["priceMonthly"])
                        entry["priceExplicit"] = True
                    if "编辑评分" in row:
                        m_rat = re.search(r"(\d+(?:\.\d+)?)", row["编辑评分"])
                        if m_rat:
                            entry["externalRating"] = float(m_rat.group(1))
                    if "节点数" in row:
                        m_nd = re.search(r"(\d+)", row["节点数"])
                        if m_nd:
                            entry["nodes"] = max(entry["nodes"], int(m_nd.group(1)))
                    if "优惠码" in row:
                        code = row["优惠码"].strip("` ").strip()
                        if code and code not in ("—", "-", "无") and 3 <= len(code) <= 24:
                            deals.append(
                                {
                                    "airportSlug": entry["slug"],
                                    "code": code,
                                    "discount": f"券后参考 {row.get('券后', '见官网')}" if row.get("券后") not in (None, "—", "-") else "目录收录优惠码",
                                    "plans": "月付套餐",
                                    "dateRange": "以官网为准",
                                    "stackable": False,
                                    "refundable": False,
                                    "active": True,
                                }
                            )
                    if "可用/总节点" in row:
                        m_at = AVAIL_TOTAL_RE.search(row["可用/总节点"])
                        if m_at:
                            avail, total = int(m_at.group(1)), int(m_at.group(2))
                            entry["nodes"] = max(entry["nodes"], total)
                            if total > 0:
                                entry["benchUptime"] = round((avail / total) * 100.0, 2)
                    if "香港中位速度" in row:
                        m_sp = SPEED_MBS_RE.search(row["香港中位速度"])
                        if m_sp:
                            entry["benchSpeedMbps"] = round(float(m_sp.group(1)) * 8.0, 1)
                    if "香港中位延迟" in row:
                        m_lat = LATENCY_MS_RE.search(row["香港中位延迟"])
                        if m_lat:
                            entry["benchLatencyMs"] = float(m_lat.group(1))
                    if "套餐" in row and "流量" in row and "价格" in row:
                        if len(entry["plans"]) < 3:
                            entry["plans"].append(
                                {
                                    "name": row["套餐"][:30],
                                    "traffic": row["流量"][:24],
                                    "price": parse_monthly_price(row["价格"], entry["priceMonthly"]),
                                    "cycle": "月付",
                                    "devices": "详见官网",
                                }
                            )
                    if "订阅方式" in row:
                        sub_txt = row["订阅方式"]
                        if "订阅链接" in sub_txt and "暂不" not in sub_txt:
                            entry["importMethods"] = ["一键订阅", "Clash 托管"]
                        elif "客户端" in sub_txt:
                            entry["importMethods"] = ["官方客户端"]
            j += 1
        i = j

    for entry in entries:
        parts = [f"参考月付 ¥{entry['priceMonthly']:.1f}"]
        if entry["nodes"] > 0:
            parts.append(f"节点 {entry['nodes']} 个")
        if "benchSpeedMbps" in entry:
            parts.append(f"实测速率 {entry['benchSpeedMbps']} Mbps")
        if "benchLatencyMs" in entry:
            parts.append(f"延迟 {entry['benchLatencyMs']:.0f} ms")
        if "externalRating" in entry:
            parts.append(f"公开参考评分 {entry['externalRating']}/5")
        entry["summary"] = "公开目录与实测数据汇总：" + "，".join(parts) + "。"

    return entries, deals


def parse_everett_jsonc(
    raw_text: str,
    ratings_text: str = "",
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    doc = _strip_jsonc(raw_text)
    if not isinstance(doc, dict):
        return [], []

    ratings_map: dict[str, dict[str, Any]] = {}
    if ratings_text.strip():
        try:
            r_doc = _strip_jsonc(ratings_text)
            if isinstance(r_doc, dict) and isinstance(r_doc.get("airports"), dict):
                ratings_map = r_doc["airports"]
        except Exception:
            pass

    entries: list[dict[str, Any]] = []
    deals: list[dict[str, Any]] = []

    def _convert_active(item: dict[str, Any]) -> None:
        if not isinstance(item, dict):
            return
        raw_name = str(item.get("name") or "").strip()
        name = clean_airport_name(raw_name)
        raw_url = str(item.get("url") or "")
        sanitized_url = sanitize_website_url(raw_url)
        if not name or not is_valid_airport_name(name, has_real_url=(sanitized_url != "#")):
            return
        slug = make_slug(name)
        if not slug:
            return
        pricing = str(item.get("pricing") or "")
        line_type = str(item.get("lineType") or "")
        desc = str(item.get("description") or "")
        feats = [str(f) for f in (item.get("features") or [])]
        blob = " ".join([line_type, desc] + feats)

        tags = [str(t).strip() for t in (item.get("tags") or []) if str(t).strip()][:5]
        if "目录收录" not in tags:
            tags.append("目录收录")
        routes = parse_routes_from_text(blob)
        price = parse_monthly_price(pricing)
        nodes = parse_nodes_from_text(blob)
        streaming = parse_streaming_from_text(blob)
        trial = any("试用" in str(x) for x in (tags + feats))

        r_info = ratings_map.get(raw_name) or ratings_map.get(name) or {}
        stars = r_info.get("stars") if isinstance(r_info.get("stars"), (int, float)) else None
        r_status = str(r_info.get("status") or "").strip()
        r_reason = str(r_info.get("reason") or "").strip()
        r_conf = str(r_info.get("confidence") or "").strip()
        for bad_dom in ("vpsknow.com", "jichangyyds.com", "gate-rank.com", "jichanghaobang.com", "zutizi.com"):
            r_reason = r_reason.replace(bad_dom, "")
        r_reason = r_reason.strip(" ，。；;")

        summary_text = r_reason if r_reason else f"公开目录收录条目（参考月付 ¥{price:.1f}，线路 {'/'.join(routes)}）。"

        rec: dict[str, Any] = {
            "slug": slug,
            "name": name,
            "website": sanitized_url,
            "rawSourceUrl": raw_url,
            "priceMonthly": price,
            "priceExplicit": bool(PRICE_MONTHLY_RE.search(pricing)),
            "nodes": nodes,
            "trial": trial,
            "routes": routes,
            "tags": tags,
            "summary": summary_text,
        }
        if streaming:
            rec["streaming"] = streaming
        if stars is not None:
            rec["externalRating"] = float(stars)
        if stars is not None or r_status or r_reason:
            rec["ratingMeta"] = {
                "stars": float(stars) if stars is not None else None,
                "status": r_status,
                "confidence": r_conf,
                "reason": r_reason,
            }
        entries.append(rec)

        coupon = str(item.get("coupon") or "").strip()
        if coupon and 3 <= len(coupon) <= 24:
            deals.append(
                {
                    "airportSlug": slug,
                    "code": coupon,
                    "discount": "目录收录优惠码",
                    "plans": pricing or "详见官网",
                    "dateRange": "长期/以官网为准",
                    "stackable": False,
                    "refundable": False,
                    "active": True,
                }
            )

    cats = doc.get("categories")
    if isinstance(cats, dict):
        for lst in cats.values():
            if isinstance(lst, list):
                for it in lst:
                    _convert_active(it)

    for key in ("no_aff", "directory_only"):
        lst = doc.get(key)
        if isinstance(lst, list):
            for it in lst:
                _convert_active(it)

    defunct = doc.get("defunct")
    if isinstance(defunct, list):
        for it in defunct:
            if not isinstance(it, dict):
                continue
            name = clean_airport_name(str(it.get("name") or ""))
            if not name or not is_valid_airport_name(name):
                continue
            slug = make_slug(name)
            if not slug:
                continue
            d_date = str(it.get("defunctDate") or "").strip()
            entries.append(
                {
                    "slug": slug,
                    "name": name,
                    "website": "#",
                    "priceMonthly": parse_monthly_price(str(it.get("pricingWas") or ""), 10.0),
                    "founded": d_date[:7] if len(d_date) >= 7 else "2024-01",
                    "routes": parse_routes_from_text(str(it.get("lineType") or "")),
                    "tags": ["风险观察", "目录预警"],
                    "is_risk_entry": True,
                    "risk_reason": f"公开目录记录已下架/停止收录（{d_date or '历史'}）。",
                    "summary": f"公开目录记录已下架/停止收录（{d_date or '历史'}），仅供参考避坑。",
                }
            )

    return entries, deals


def _name_quality_score(name: str) -> tuple[int, int, int]:
    """Higher score = cleaner display name (no markdown, no slash, no parens, concise brand)."""
    n = (name or "").strip()
    penalty = 0
    if MD_ANY_LINK_RE.search(n):
        penalty -= 10
    if EMOJI_RE.search(n):
        penalty -= 5
    if "/" in n or "|" in n:
        penalty -= 3
    if "(" in n or "（" in n:
        penalty -= 2
    if "开源" in n:
        penalty += 2  # keep configured OSS sample display label intact
    # Prefer moderately concise names (2..14 chars)
    len_score = -abs(len(n) - 6)
    has_cjk = 1 if CJK_RE.search(n) else 0
    return (penalty, has_cjk, len_score)


_NAME_IDENTITY_RE = re.compile(r"[\s\-_/|｜()（）\[\]【】·•・.,，。:：]+")


def _former_name_key(name: str) -> str:
    return _NAME_IDENTITY_RE.sub("", clean_airport_name(str(name or ""))).lower()


def _remember_former_names(entry: dict[str, Any], *names: Any) -> None:
    """Keep aliases an airport used to appear under; never list the current display name."""
    current_key = _former_name_key(str(entry.get("name") or ""))
    existing = entry.get("formerNames") if isinstance(entry.get("formerNames"), list) else []
    out: list[str] = []
    seen: set[str] = set()

    def add(raw: Any) -> None:
        nm = clean_airport_name(str(raw or ""))
        key = _former_name_key(nm)
        if not nm or not key or key == current_key or key in seen:
            return
        seen.add(key)
        out.append(nm)

    for raw in existing:
        add(raw)
    for raw in names:
        if isinstance(raw, (list, tuple, set)):
            for item in raw:
                add(item)
        else:
            add(raw)
    if out:
        entry["formerNames"] = out[:12]
    elif "formerNames" in entry:
        entry.pop("formerNames", None)


def _merge_entry(target: dict[str, Any], incoming: dict[str, Any]) -> None:
    """Merge richer metadata from secondary directory/risk sources into existing entry."""
    inc_name = clean_airport_name(str(incoming.get("name") or ""))
    tgt_name = clean_airport_name(str(target.get("name") or ""))
    inc_formers = incoming.get("formerNames") if isinstance(incoming.get("formerNames"), list) else []
    if inc_name and tgt_name and not target.get("public_subscription_url"):
        if _name_quality_score(inc_name) > _name_quality_score(tgt_name):
            target["name"] = inc_name
            _remember_former_names(target, tgt_name, *inc_formers)
        else:
            _remember_former_names(target, inc_name, *inc_formers)
    elif tgt_name:
        target["name"] = tgt_name
        _remember_former_names(target, *inc_formers)
    elif inc_name:
        target["name"] = inc_name
        _remember_former_names(target, *inc_formers)

    if incoming.get("nodes", 0) > target.get("nodes", 0):
        target["nodes"] = incoming["nodes"]

    # Upgrade website from '#' to real sanitized official website
    tgt_web = sanitize_website_url(str(target.get("website") or "#"))
    inc_web = sanitize_website_url(str(incoming.get("website") or "#"))
    if tgt_web == "#" and inc_web != "#":
        target["website"] = inc_web

    # Upgrade default fallback price (15.0) if incoming has explicit price
    if incoming.get("priceExplicit") and not target.get("priceExplicit"):
        if incoming.get("priceMonthly") is not None:
            target["priceMonthly"] = incoming["priceMonthly"]
            target["priceExplicit"] = True

    for key in ("benchSpeedMbps", "benchLatencyMs", "benchUptime", "externalRating", "ratingMeta", "publicBench"):
        if key not in target and key in incoming:
            target[key] = incoming[key]
    if not target.get("rawSourceUrl") and incoming.get("rawSourceUrl"):
        target["rawSourceUrl"] = incoming["rawSourceUrl"]
    if len(incoming.get("plans") or []) > len(target.get("plans") or []):
        target["plans"] = incoming["plans"]
    if incoming.get("streaming"):
        target["streaming"] = list(dict.fromkeys((target.get("streaming") or []) + incoming["streaming"]))
    if not target.get("importMethods") and incoming.get("importMethods"):
        target["importMethods"] = incoming["importMethods"]
    if incoming.get("routes"):
        merged_routes = list(dict.fromkeys((target.get("routes") or []) + incoming["routes"]))
        target["routes"] = merged_routes
    if incoming.get("tags"):
        target["tags"] = list(dict.fromkeys((target.get("tags") or []) + incoming["tags"]))[:8]

    # Propagate risk warning so a known defunct/runaway airport never hides as a duplicate normal entry
    if incoming.get("is_risk_entry") and not target.get("public_subscription_url"):
        target["is_risk_entry"] = True
        if incoming.get("risk_reason") and not target.get("risk_reason"):
            target["risk_reason"] = incoming["risk_reason"]
        if incoming.get("summary") and ("跑路" in str(incoming["summary"]) or "下架" in str(incoming["summary"])):
            target["summary"] = incoming["summary"]
    elif "实测" in str(incoming.get("summary", "")) and "实测" not in str(target.get("summary", "")):
        target["summary"] = incoming["summary"]


class CatalogMerger:
    """Multi-key deduplicator indexing by slug, canonical brand/alias keys, and sanitized official host."""

    def __init__(
        self,
        deny_slugs: set[str] | None = None,
        deny_domains: set[str] | None = None,
        deny_names: set[str] | None = None,
    ) -> None:
        self.deny_slugs = deny_slugs or set()
        self.deny_domains = deny_domains or set()
        self.deny_names = deny_names or set()
        self.entries: list[dict[str, Any]] = []
        self.by_slug: dict[str, dict[str, Any]] = {}
        self.by_alias: dict[str, dict[str, Any]] = {}
        self.by_host: dict[str, dict[str, Any]] = {}

    def _index_item(self, item: dict[str, Any], extra_aliases: set[str] | None = None) -> None:
        slug = str(item.get("slug") or "")
        if slug:
            self.by_slug[slug] = item
        aliases = extract_alias_keys(str(item.get("name") or ""))
        for former in (item.get("formerNames") or []):
            aliases |= extract_alias_keys(str(former or ""))
        if extra_aliases:
            aliases |= extra_aliases
        for k in aliases:
            if k:
                self.by_alias[k] = item
        host = extract_official_host(str(item.get("website") or "#"))
        if host:
            self.by_host[host] = item

    def find_match(self, slug: str, aliases: set[str], host: str) -> dict[str, Any] | None:
        if slug and slug in self.by_slug:
            return self.by_slug[slug]
        for k in aliases:
            if k in self.by_alias:
                return self.by_alias[k]
        if host and host in self.by_host:
            return self.by_host[host]
        return None

    def add_or_merge(
        self,
        raw: dict[str, Any],
        *,
        max_targets: int | None = None,
        validate_name: bool = True,
        strict: bool = False,
    ) -> dict[str, Any] | None:
        if not isinstance(raw, dict):
            return None
        raw_name = str(raw.get("name") or "").strip()
        is_configured_oss = bool(raw.get("public_subscription_url"))
        name = raw_name if is_configured_oss else clean_airport_name(raw_name)
        if not name:
            return None

        website = sanitize_website_url(str(raw.get("website") or "#"))
        has_real_url = website != "#"
        if validate_name and not is_configured_oss:
            if not is_valid_airport_name(name, has_real_url=has_real_url, strict=strict):
                return None

        slug = make_slug(name, str(raw.get("slug") or ""))
        if not slug or slug in self.deny_slugs:
            return None

        aliases = extract_alias_keys(name)
        norm_key = normalize_brand_key(name)
        if norm_key:
            aliases.add(norm_key)
        if self.deny_names and (aliases & self.deny_names):
            return None

        host = extract_official_host(website)
        if host and any(host == d or host.endswith("." + d) for d in self.deny_domains):
            return None

        raw_copy = dict(raw)
        raw_copy["name"] = name
        raw_copy["slug"] = slug
        if not is_configured_oss:
            raw_copy["website"] = website

        existing = self.find_match(slug, aliases, host)
        if existing is not None:
            _merge_entry(existing, raw_copy)
            self._index_item(existing, extra_aliases=aliases)
            return existing

        if max_targets is not None and len(self.entries) >= max_targets:
            return None

        self.entries.append(raw_copy)
        self._index_item(raw_copy, extra_aliases=aliases)
        return raw_copy


def parse_qweqwe_csv(
    raw_text: str,
    source_name: str = "jichang-speedtest (CC BY 4.0)",
    license_name: str = "CC BY 4.0",
    tested_at: str = "2026-08",
) -> dict[str, dict[str, Any]]:
    import csv
    import io

    out: dict[str, dict[str, Any]] = {}
    reader = csv.DictReader(io.StringIO(raw_text or ""))
    for row in reader:
        brand = clean_airport_name(str(row.get("brand") or ""))
        if not brand:
            continue
        norm = normalize_brand_key(brand) or re.sub(r"[\s_\-]+", "", brand.lower())
        out[norm] = {
            "source": source_name,
            "license": license_name,
            "testedAt": str(row.get("tested_at_cst") or tested_at).strip(),
            "tool": str(row.get("tool") or "").strip(),
            "nodesDeclared": int(row["nodes_declared"]) if str(row.get("nodes_declared") or "").isdigit() else 0,
            "nodesObserved": int(row["nodes_in_table"]) if str(row.get("nodes_in_table") or "").isdigit() else 0,
            "protocolObserved": str(row.get("protocol_observed") or "").strip(),
            "note": str(row.get("data_note") or "").strip(),
        }
    return out


async def load_catalog(
    config_dir: Path,
    sources_cfg: dict[str, Any],
    http_client: PoliteHttpClient | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    airports_doc = load_yaml_file(config_dir / "airports.yaml")
    deny_doc = load_yaml_file(config_dir / "denylist.yaml")

    deny_slugs = {make_slug(str(s), str(s)) for s in (deny_doc.get("slugs") or []) if s}
    deny_domains = {str(d).strip().lower() for d in (deny_doc.get("domains") or []) if d}
    deny_names: set[str] = set()
    for n in deny_doc.get("names") or []:
        if n:
            deny_names |= extract_alias_keys(str(n))
            nk = normalize_brand_key(str(n))
            if nk:
                deny_names.add(nk)

    merger = CatalogMerger(deny_slugs=deny_slugs, deny_domains=deny_domains, deny_names=deny_names)
    extracted_deals: list[dict[str, Any]] = []

    for raw in airports_doc.get("airports") or []:
        merger.add_or_merge(raw, validate_name=False)

    if http_client is not None:
        for feed in sources_cfg.get("directory_feeds") or []:
            if not isinstance(feed, dict) or not feed.get("url"):
                continue
            resp = await http_client.get(str(feed["url"]), check_robots=False)
            if not resp.ok or not resp.text:
                continue
            fmt = str(feed.get("format") or "json").lower()
            try:
                if fmt == "everett_jsonc":
                    ratings_txt = ""
                    if feed.get("ratings_url"):
                        r_resp = await http_client.get(str(feed["ratings_url"]), check_robots=False)
                        if r_resp.ok and r_resp.text:
                            ratings_txt = r_resp.text
                    items, feed_deals = parse_everett_jsonc(resp.text, ratings_txt)
                    for it in items:
                        merger.add_or_merge(it)
                    extracted_deals.extend(feed_deals)
                elif fmt == "jichangyyds_markdown":
                    items, feed_deals = parse_jichangyyds_markdown(resp.text)
                    for it in items:
                        merger.add_or_merge(it)
                    extracted_deals.extend(feed_deals)
                elif fmt == "json":
                    parsed = json.loads(resp.text)
                    items = parsed if isinstance(parsed, list) else parsed.get("airports", [])
                    for it in items:
                        merger.add_or_merge(it)
                elif fmt == "yaml":
                    parsed = yaml.safe_load(resp.text)
                    items = parsed if isinstance(parsed, list) else (parsed or {}).get("airports", [])
                    for it in items:
                        merger.add_or_merge(it)
                elif fmt == "markdown":
                    for it in parse_markdown_table(resp.text):
                        merger.add_or_merge(it)
            except Exception:
                continue

        for bfeed in sources_cfg.get("benchmark_feeds") or []:
            if not isinstance(bfeed, dict) or not bfeed.get("url"):
                continue
            resp = await http_client.get(str(bfeed["url"]), check_robots=False)
            if not resp.ok or not resp.text:
                continue
            if str(bfeed.get("format") or "").lower() == "qweqwe_csv":
                bench_map = parse_qweqwe_csv(
                    resp.text,
                    source_name=str(bfeed.get("source_name") or "jichang-speedtest (CC BY 4.0)"),
                    license_name=str(bfeed.get("license") or "CC BY 4.0"),
                    tested_at=str(bfeed.get("tested_at") or "2026-08"),
                )
                for norm_k, bench_val in bench_map.items():
                    target = merger.by_alias.get(norm_k) or merger.by_slug.get(norm_k)
                    if target is not None:
                        target["publicBench"] = bench_val
                        if bench_val.get("nodesObserved", 0) > target.get("nodes", 0):
                            target["nodes"] = bench_val["nodesObserved"]

    # Clean internal helper flag before returning
    for entry in merger.entries:
        entry.pop("priceExplicit", None)

    return merger.entries, extracted_deals
