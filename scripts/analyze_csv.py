#!/usr/bin/env python3
"""
TikTok 达人内容智能分析系统 — 第1步：CSV 解析与数据分析
用法: python3 analyze_csv.py --csv /path/to/data.csv --out /path/to/project [--sku 关键词] [--cutoff 2025-11-01]
"""
import argparse, csv, json, os, re
from datetime import datetime
from collections import Counter, defaultdict

# ── EchoTik 标准导出列顺序 ──────────────────────────────────
# 如果是其他平台，修改这里的列号（0-indexed）
COL_MAP = {
    "desc":       0,   # 视频描述/文案
    "url":        1,   # 视频链接
    "creator":    2,   # 达人昵称
    "uid":        3,   # 达人ID
    "followers":  4,   # 粉丝数
    "views":      5,   # 播放量
    "likes":      6,   # 点赞数
    "comments":   7,   # 评论数
    "shares":     8,   # 分享数
    "like_rate":  9,   # 赞播比（如 "1.2%"）
    "sales":     10,   # 销量
    "revenue":   11,   # 销售额($)
    "pub_time":  12,   # 发布时间（YYYY-MM-DD HH:MM:SS）
}
ECHOSTIK_SKIP_ROWS = 1   # EchoTik 第1行是"导出自EchoTik"，跳过

# ── 数据可疑判断阈值 ─────────────────────────────────────────
SUSPECT_VIEWS_MIN   = 500_000
SUSPECT_REVENUE_MAX = 100

# ── 数据四象限阈值 ─────────────────────────────────────────
VIEWS_HIGH = 100_000   # 播放量高/低分界
ROI_HIGH   = 20.0      # 万播收益高/低分界（$）
LR_HIGH    = 1.0       # 赞播比高/低分界（%）


def safe_int(s):
    try: return int(str(s).strip().replace(",", ""))
    except: return 0

def safe_float(s):
    try: return float(str(s).strip().replace(",", "").replace("%", ""))
    except: return 0.0


def parse_csv(csv_path, sku_filter=None, cutoff_date=None):
    seen_urls = set()
    videos = []
    c = COL_MAP

    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        # 跳过 EchoTik 的首行标注（非字段行）
        first_line = next(reader, None)
        if first_line and first_line[0].startswith("导出自"):
            headers = next(reader, None)  # 第2行是字段名
        else:
            headers = first_line  # 其他平台直接是字段行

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
            # SKU 过滤（可选）
            if sku_filter and sku_filter.lower() not in (desc + url).lower():
                continue

            try:
                pub = datetime.strptime(row[c["pub_time"]].strip(), "%Y-%m-%d %H:%M:%S")
            except:
                pub = None

            views   = safe_int(row[c["views"]])
            revenue = safe_float(row[c["revenue"]])
            likes   = safe_int(row[c["likes"]])
            lr_raw  = row[c["like_rate"]].strip().replace("%", "")
            like_rate = safe_float(lr_raw)

            suspect = views > SUSPECT_VIEWS_MIN and 0 < revenue < SUSPECT_REVENUE_MAX
            eff_revenue = 0 if suspect else revenue
            roi = (eff_revenue / views * 10000) if views > 0 else 0

            # 数据四象限
            good_signal = like_rate >= LR_HIGH or roi >= ROI_HIGH
            high_views  = views >= VIEWS_HIGH
            if high_views and good_signal:      quadrant = "Q1"
            elif high_views and not good_signal: quadrant = "Q2"
            elif not high_views and good_signal: quadrant = "Q3"
            else:                                quadrant = "Q4"

            vid_id = url.rstrip("/").split("/")[-1]

            v = {
                "desc":          desc,
                "url":           url,
                "vid_id":        vid_id,
                "creator":       row[c["creator"]].strip(),
                "uid":           row[c["uid"]].strip(),
                "followers":     safe_int(row[c["followers"]]),
                "views":         views,
                "likes":         likes,
                "comments":      safe_int(row[c["comments"]]),
                "shares":        safe_int(row[c["shares"]]),
                "like_rate":     like_rate,
                "sales":         safe_int(row[c["sales"]]),
                "revenue":       eff_revenue,
                "revenue_raw":   revenue,
                "data_suspect":  suspect,
                "roi":           roi,
                "pub_time":      row[c["pub_time"]].strip(),
                "quadrant":      quadrant,
            }

            if pub:
                v["pub_iso"] = pub.isoformat()
                if cutoff_date:
                    v["is_influencer_period"] = pub < cutoff_date
            else:
                v["pub_iso"] = None
                v["is_influencer_period"] = False

            # 内容类型分类
            v["content_type"] = classify_content_type(desc, v["uid"])
            videos.append(v)

    return videos


def classify_content_type(desc, uid):
    d  = desc.lower()
    u  = uid.lower()
    if any(k in u for k in ["happyglobal", "vevdirect"]):
        return "brand_official"
    if any(k in d for k in ["prank", "suspicious", "reaction", "mind blown", "brains confused"]):
        return "reaction_prank"
    if any(k in d for k in ["gift", "stocking", "easter", "valentine", "christmas", "present"]):
        return "gift_scenario"
    if any(k in d for k in ["halal", "حلال", "هلال"]):
        return "halal_positioning"
    if any(k in d for k in ["review", "trying", "taste", "asmr", "mukbang", "eating"]):
        return "taste_review"
    if any(k in d for k in ["kid", "child", "baby", "mom", "daughter", "son", "grandson", "family"]):
        return "family_kids"
    if any(k in d for k in ["deal", "cheap", "price", "affordable", "haul"]):
        return "price_value"
    if any(k in d for k in ["funny", "jajaj", "😂", "lol", "😅"]):
        return "comedy_entertainment"
    if any(k in d for k in ["unbox", "open", "package", "order"]):
        return "unboxing"
    return "general_showcase"


def print_summary(videos, cutoff_date):
    total = len(videos)
    print(f"\n{'='*55}")
    print(f"  共解析 {total} 条视频（已去重）")
    print(f"{'='*55}")

    # 数据可疑
    suspect = [v for v in videos if v["data_suspect"]]
    if suspect:
        print(f"\n⚠️  数据可疑记录（销售额已归零）：{len(suspect)} 条")
        for v in suspect[:5]:
            print(f"   {v['uid']} | 播放{v['views']//10000}万 | 原始销售额${v['revenue_raw']:.0f}")

    # 四象限分布
    q_counts = Counter(v["quadrant"] for v in videos)
    print(f"\n📊 数据四象限分布：")
    labels = {"Q1":"流量爆款","Q2":"流量有·效果弱","Q3":"内容信号好·流量差","Q4":"双低"}
    for q in ["Q1","Q2","Q3","Q4"]:
        pool = [v for v in videos if v["quadrant"] == q]
        avg_v = sum(v["views"] for v in pool) // max(len(pool), 1)
        avg_r = sum(v["revenue"] for v in pool) / max(len(pool), 1)
        print(f"   {q} {labels[q]}: {len(pool)}条 | 均播{avg_v//10000}万 | 均销售额${avg_r:.0f}")

    # 内容类型
    type_counts = Counter(v["content_type"] for v in videos)
    print(f"\n🎬 内容类型分布（Top 5）：")
    for ctype, cnt in type_counts.most_common(5):
        pool = [v for v in videos if v["content_type"] == ctype]
        avg_v = sum(v["views"] for v in pool) // max(len(pool), 1)
        avg_r = sum(v["revenue"] for v in pool) / max(len(pool), 1)
        print(f"   {ctype}: {cnt}条 | 均播{avg_v//10000}万 | 均销售额${avg_r:.0f}")

    # Top 5 播放
    print(f"\n🏆 Top 5 播放量：")
    for v in sorted(videos, key=lambda x: x["views"], reverse=True)[:5]:
        print(f"   {v['views']//10000}万 | {v['uid']} | ${v['revenue']:.0f} | {v['content_type']}")

    # Top 5 万播收益
    print(f"\n💰 Top 5 万播收益（排除可疑数据）：")
    for v in sorted(videos, key=lambda x: x["roi"], reverse=True)[:5]:
        print(f"   ${v['roi']:.1f}/万播 | {v['uid']} | 播{v['views']//10000}万 | ${v['revenue']:.0f}")

    # 达人营销期对比
    if cutoff_date:
        inf = [v for v in videos if v.get("is_influencer_period")]
        org = [v for v in videos if not v.get("is_influencer_period")]
        if inf:
            print(f"\n📅 达人营销期（{cutoff_date.date()} 前）：{len(inf)}条 | 均播{sum(v['views'] for v in inf)//max(len(inf),1)//10000}万")
        if org:
            print(f"   自然爆发期（{cutoff_date.date()} 后）：{len(org)}条 | 均播{sum(v['views'] for v in org)//max(len(org),1)//10000}万")

    print(f"\n{'='*55}\n")


def main():
    parser = argparse.ArgumentParser(description="TikTok CSV 解析与数据分析")
    parser.add_argument("--csv",     required=True, help="CSV 文件路径")
    parser.add_argument("--out",     required=True, help="项目输出目录")
    parser.add_argument("--sku",     default=None,  help="SKU 关键词过滤（可选），如 'peel gummy'")
    parser.add_argument("--cutoff",  default=None,  help="达人营销期分界日期，如 2025-11-01（可选）")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)

    cutoff_date = None
    if args.cutoff:
        try:
            cutoff_date = datetime.strptime(args.cutoff, "%Y-%m-%d")
        except:
            print(f"⚠️ 日期格式错误，应为 YYYY-MM-DD，已忽略 --cutoff 参数")

    print(f"📊 解析 CSV: {args.csv}")
    if args.sku:
        print(f"   SKU 过滤: '{args.sku}'")
    videos = parse_csv(args.csv, sku_filter=args.sku, cutoff_date=cutoff_date)
    print(f"✅ 解析完成：{len(videos)} 条（去重后）")

    print_summary(videos, cutoff_date)

    # 写 URL 列表（供 yt-dlp 使用）
    url_list_path = os.path.join(args.out, "url_list.txt")
    with open(url_list_path, "w") as f:
        for v in videos:
            f.write(v["url"] + "\n")
    print(f"📝 URL 列表已保存: {url_list_path}  ({len(videos)} 条)")

    # 写完整分析数据
    data_path = os.path.join(args.out, "analysis_data.json")
    out_data = {
        "meta": {
            "csv_path":      args.csv,
            "sku_filter":    args.sku,
            "cutoff_date":   args.cutoff,
            "total_videos":  len(videos),
            "generated_at":  datetime.now().isoformat(),
        },
        "videos": videos
    }
    with open(data_path, "w", encoding="utf-8") as f:
        json.dump(out_data, f, ensure_ascii=False, indent=2)
    print(f"💾 完整分析数据已保存: {data_path}")
    print(f"\n下一步：")
    print(f"  yt-dlp --batch-file {url_list_path} -o '{args.out}/videos/%(id)s.%(ext)s' --ignore-errors --sleep-interval 3")


if __name__ == "__main__":
    main()
