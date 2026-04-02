#!/usr/bin/env python3
"""
全域爆款视频分析系统 — 第1步：CSV 解析 + 三分类初判 + 数据噪声去除
用法: python3 analyze_csv.py --csv /path/to/data.csv --out /path/to/project [--sku 关键词]
"""
import argparse, csv, json, os, re
from datetime import datetime
from collections import Counter, defaultdict

# ── EchoTik 标准导出列顺序 ──────────────────────────────────
COL_MAP = {
    "desc":       0,
    "url":        1,
    "creator":    2,
    "uid":        3,
    "followers":  4,
    "views":      5,
    "likes":      6,
    "comments":   7,
    "shares":     8,
    "like_rate":  9,
    "sales":     10,
    "revenue":   11,
    "pub_time":  12,
}

# ── 分类阈值 ─────────────────────────────────────────────────
BIG_CREATOR_FOLLOWERS = 20_000

# ── 机构自拍 — 第一轮信号关键词 ────────────────────────────────
AGENCY_UID_KEYWORDS = [
    "shop", "deal", "finds", "review", "haul", "best", "top",
    "must", "picks", "cheap", "bargain", "save", "club", "daily",
]

# ── 数据噪声阈值 ─────────────────────────────────────────────
SUSPECT_HIGH_VIEWS_LOW_REV = (500_000, 100)
SUSPECT_LOW_VIEWS_HIGH_REV = (1_000, 500)
SUSPECT_LIKE_RATE_MAX = 15.0


def safe_int(s):
    try:
        return int(str(s).strip().replace(",", ""))
    except Exception:
        return 0

def safe_float(s):
    try:
        return float(str(s).strip().replace(",", "").replace("%", "").replace("$", ""))
    except Exception:
        return 0.0


def detect_noise(views, likes, sales, revenue, like_rate):
    """检测数据噪声，返回 (noise_type, cleaned_revenue)"""
    flags = []

    if views > SUSPECT_HIGH_VIEWS_LOW_REV[0] and 0 < revenue < SUSPECT_HIGH_VIEWS_LOW_REV[1]:
        flags.append("high_views_low_revenue")

    if views < SUSPECT_LOW_VIEWS_HIGH_REV[0] and revenue > SUSPECT_LOW_VIEWS_HIGH_REV[1]:
        flags.append("low_views_high_revenue")

    if like_rate > SUSPECT_LIKE_RATE_MAX:
        flags.append("abnormal_like_rate")

    if (sales > 0 and revenue == 0) or (sales == 0 and revenue > 0):
        flags.append("sales_revenue_mismatch")

    cleaned_revenue = revenue
    if "high_views_low_revenue" in flags:
        cleaned_revenue = 0
    if "low_views_high_revenue" in flags:
        cleaned_revenue = 0

    return flags, cleaned_revenue


def compute_agency_score_data(uid, followers, uid_video_count, uid_sku_count):
    """第一轮机构自拍评分（仅基于 CSV 数据）"""
    score = 0
    reasons = []

    if uid_video_count >= 5:
        score += 3
        reasons.append(f"同账号{uid_video_count}条视频(≥5)")
    elif uid_video_count >= 3:
        score += 1
        reasons.append(f"同账号{uid_video_count}条视频(≥3)")

    uid_lower = uid.lower().replace("@", "")
    if any(k in uid_lower for k in AGENCY_UID_KEYWORDS):
        score += 1
        reasons.append("UID含机构常用词")

    if followers < 5000 and uid_video_count >= 3:
        score += 2
        reasons.append(f"低粉({followers})+多视频")

    if uid_sku_count >= 2:
        score += 2
        reasons.append(f"推{uid_sku_count}个不同SKU")

    return score, reasons


def classify_preliminary(followers, agency_score):
    """第一轮分类"""
    if agency_score >= 6:
        return "agency"
    elif agency_score >= 3:
        if followers >= BIG_CREATOR_FOLLOWERS:
            return "big_creator"
        return "small_creator_suspect"
    else:
        if followers >= BIG_CREATOR_FOLLOWERS:
            return "big_creator"
        return "small_creator"


def parse_csv(csv_path, sku_filter=None):
    seen_urls = set()
    raw_rows = []
    c = COL_MAP

    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        first_line = next(reader, None)
        if first_line and first_line[0].startswith("导出自"):
            next(reader, None)  # skip header row after EchoTik banner
        # else: first_line is the header, data starts next

        min_cols = max(c.values()) + 1
        for row in reader:
            if len(row) < min_cols:
                continue
            url = row[c["url"]].strip()
            if not url or "https://" not in url:
                continue
            if url in seen_urls:
                continue
            seen_urls.add(url)

            desc = row[c["desc"]].strip()
            if sku_filter and sku_filter.lower() not in (desc + url).lower():
                continue

            raw_rows.append(row)

    # 先统计每个 UID 的视频数和 SKU 数（用于机构评分）
    uid_videos = defaultdict(list)
    for row in raw_rows:
        uid = row[c["uid"]].strip()
        uid_videos[uid].append(row)

    uid_sku_counts = {}
    for uid, rows in uid_videos.items():
        descs = set()
        for r in rows:
            words = set(re.findall(r'#(\w+)', r[c["desc"]].lower()))
            descs.update(words)
        uid_sku_counts[uid] = max(1, len(descs) // 5)

    videos = []
    for row in raw_rows:
        url       = row[c["url"]].strip()
        desc      = row[c["desc"]].strip()
        uid       = row[c["uid"]].strip()
        followers = safe_int(row[c["followers"]])
        views     = safe_int(row[c["views"]])
        likes     = safe_int(row[c["likes"]])
        comments  = safe_int(row[c["comments"]])
        shares    = safe_int(row[c["shares"]])
        sales     = safe_int(row[c["sales"]])
        revenue   = safe_float(row[c["revenue"]])
        like_rate = safe_float(row[c["like_rate"]])

        try:
            pub = datetime.strptime(row[c["pub_time"]].strip(), "%Y-%m-%d %H:%M:%S")
        except Exception:
            pub = None

        noise_flags, cleaned_revenue = detect_noise(views, likes, sales, revenue, like_rate)
        roi = (cleaned_revenue / views * 10000) if views > 0 else 0

        uid_count = len(uid_videos.get(uid, []))
        sku_count = uid_sku_counts.get(uid, 1)
        agency_score, agency_reasons = compute_agency_score_data(uid, followers, uid_count, sku_count)
        preliminary_type = classify_preliminary(followers, agency_score)

        vid_id = url.rstrip("/").split("/")[-1]

        videos.append({
            "desc":              desc,
            "url":               url,
            "vid_id":            vid_id,
            "creator":           row[c["creator"]].strip(),
            "uid":               uid,
            "followers":         followers,
            "views":             views,
            "likes":             likes,
            "comments":          comments,
            "shares":            shares,
            "like_rate":         like_rate,
            "sales":             sales,
            "revenue":           cleaned_revenue,
            "revenue_raw":       revenue,
            "roi":               roi,
            "pub_time":          row[c["pub_time"]].strip(),
            "pub_iso":           pub.isoformat() if pub else None,
            "noise_flags":       noise_flags,
            "agency_score_data": agency_score,
            "agency_reasons":    agency_reasons,
            "preliminary_type":  preliminary_type,
        })

    return videos


def print_summary(videos):
    total = len(videos)
    print(f"\n{'='*60}")
    print(f"  共解析 {total} 条视频（已去重）")
    print(f"{'='*60}")

    noisy = [v for v in videos if v["noise_flags"]]
    if noisy:
        print(f"\n⚠️  数据噪声记录：{len(noisy)} 条")
        for v in noisy[:5]:
            flags = ", ".join(v["noise_flags"])
            print(f"   {v['uid']} | 播放{v['views']//10000}万 | 原始${v['revenue_raw']:.0f} → 清洗后${v['revenue']:.0f} | {flags}")

    type_counts = Counter(v["preliminary_type"] for v in videos)
    labels = {
        "big_creator": "🔴 大达人",
        "small_creator": "🟡 小达人",
        "small_creator_suspect": "🟡 小达人(疑似机构)",
        "agency": "🔵 机构自拍",
    }
    print(f"\n📊 三分类初判分布：")
    for t in ["big_creator", "small_creator", "small_creator_suspect", "agency"]:
        pool = [v for v in videos if v["preliminary_type"] == t]
        if not pool:
            continue
        avg_v = sum(v["views"] for v in pool) // max(len(pool), 1)
        avg_r = sum(v["revenue"] for v in pool) / max(len(pool), 1)
        avg_f = sum(v["followers"] for v in pool) // max(len(pool), 1)
        print(f"   {labels[t]}: {len(pool)}条 | 均粉丝{avg_f:,} | 均播{avg_v//10000}万 | 均销售额${avg_r:.0f}")

    print(f"\n🏆 Top 5 播放量：")
    for v in sorted(videos, key=lambda x: x["views"], reverse=True)[:5]:
        print(f"   {v['views']//10000}万 | {v['uid']} | ${v['revenue']:.0f} | {v['preliminary_type']}")

    print(f"\n💰 Top 5 万播收益（排除噪声）：")
    clean = [v for v in videos if not v["noise_flags"]]
    for v in sorted(clean, key=lambda x: x["roi"], reverse=True)[:5]:
        print(f"   ${v['roi']:.1f}/万播 | {v['uid']} | 播{v['views']//10000}万 | ${v['revenue']:.0f}")

    print(f"\n{'='*60}\n")


def main():
    parser = argparse.ArgumentParser(description="全域爆款视频分析 — CSV 解析与三分类初判")
    parser.add_argument("--csv", required=True, help="CSV 文件路径")
    parser.add_argument("--out", required=True, help="项目输出目录")
    parser.add_argument("--sku", default=None, help="SKU 关键词过滤（可选）")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)

    print(f"📊 解析 CSV: {args.csv}")
    if args.sku:
        print(f"   SKU 过滤: '{args.sku}'")
    videos = parse_csv(args.csv, sku_filter=args.sku)
    print(f"✅ 解析完成：{len(videos)} 条（去重后）")

    print_summary(videos)

    url_list_path = os.path.join(args.out, "url_list.txt")
    with open(url_list_path, "w") as f:
        for v in videos:
            f.write(v["url"] + "\n")
    print(f"📝 URL 列表已保存: {url_list_path}  ({len(videos)} 条)")

    data_path = os.path.join(args.out, "analysis_data.json")
    out_data = {
        "meta": {
            "csv_path":     args.csv,
            "sku_filter":   args.sku,
            "total_videos": len(videos),
            "generated_at": datetime.now().isoformat(),
        },
        "videos": videos,
    }
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(out_data, f, ensure_ascii=False, indent=2)
    print(f"💾 完整分析数据已保存: {data_path}")
    print(f"\n下一步：")
    print(f"  yt-dlp --batch-file {url_list_path} -o '{args.out}/videos/%(id)s.%(ext)s' --ignore-errors --sleep-interval 3")


if __name__ == "__main__":
    main()
