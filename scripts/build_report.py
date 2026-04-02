#!/usr/bin/env python3
"""
TikTok 达人内容智能分析系统 — 第5步：HTML 报告生成
整合 analysis_data.json + ocr_data.json + whisper_transcripts.json，输出可分享的 HTML 报告。
用法: python3 build_report.py --dir /path/to/project [--title "报告标题"]
"""
import argparse, json, os
from datetime import datetime
from collections import Counter


# ── 辅助函数 ─────────────────────────────────────────────────

def fmt_views(n):
    if n >= 1_000_000: return f"{n/1_000_000:.1f}M"
    if n >= 10_000:    return f"{n//10000}万"
    return f"{n:,}"

def badge(cond, yes_text):
    if cond:
        return f'<span class="badge badge-yes">{yes_text}</span>'
    return ""

Q_LABELS = {
    "Q1": ("🔥 流量爆款",        "#e74c3c", "播放≥10万 + 高互动/转化"),
    "Q2": ("⚠️ 流量有·效果弱",  "#e67e22", "播放≥10万，但互动/转化信号弱"),
    "Q3": ("💡 内容信号好·流量差","#27ae60", "互动/转化好，但播放<10万"),
    "Q4": ("❄️ 双低",            "#95a5a6", "播放<10万且互动/转化弱"),
}

STRUCT_LABELS = {
    "has_hook":         "Hook开场",
    "has_reaction":     "Reaction/惊喜",
    "has_halal":        "Halal定位",
    "has_gift_scene":   "节日送礼",
    "has_kids_family":  "亲子/家庭",
    "has_value_claim":  "价格/超值",
    "has_cta":          "CTA购买引导",
    "has_social_proof": "社会证明",
    "has_music_feature":"音乐特性",
    "has_kpop":         "K-pop联结",
}


def load_data(project_dir):
    def load_json(path):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        return None

    analysis = load_json(os.path.join(project_dir, "analysis_data.json"))
    ocr      = load_json(os.path.join(project_dir, "content_analysis", "ocr_data.json")) or {}
    whisper  = load_json(os.path.join(project_dir, "content_analysis", "whisper_transcripts.json")) or {}
    return analysis, ocr, whisper


def enrich_videos(videos, ocr, whisper):
    """把 OCR 和 Whisper 数据合并到视频记录里"""
    for v in videos:
        vid_id = v["vid_id"]
        o = ocr.get(vid_id, {})
        w = whisper.get(vid_id, {})

        v["ocr_texts"]     = o.get("ocr_texts", [])
        v["structure"]     = o.get("structure", {})
        v["whisper_text"]  = w.get("text", "")
        v["whisper_lang"]  = w.get("language", "")
        v["has_mp4"]       = o.get("has_mp4", False)

        # 如果 Whisper 转录了，用转录文本补充内容结构检测
        if v["whisper_text"]:
            from content_extract import infer_content_structure
            combined = v["desc"] + " " + v["whisper_text"] + " " + " ".join(v["ocr_texts"])
            v["structure"] = infer_content_structure(combined)

    return videos


def video_card(v):
    q = v.get("quadrant", "Q4")
    _, color, _ = Q_LABELS.get(q, ("", "#ccc", ""))
    s  = v.get("structure", {})
    ocr_texts   = v.get("ocr_texts", [])
    whisper_txt = v.get("whisper_text", "")
    roi_str     = f"${v.get('roi',0):.1f}/万播" if v.get("roi",0) > 0 else ("⚠️数据可疑" if v.get("data_suspect") else "$0")

    badges_html = "".join(badge(s.get(k), label) for k, label in STRUCT_LABELS.items())

    ocr_html = ""
    if ocr_texts:
        items = "".join(f"<li>{t}</li>" for t in ocr_texts[:12])
        ocr_html = f'<div class="content-box"><div class="cb-title">📺 画面文字（OCR）</div><ul class="cb-list">{items}</ul></div>'
    elif v.get("has_mp4"):
        ocr_html = '<div class="content-box cb-empty">📺 视频已下载，OCR未识别到文字</div>'
    else:
        ocr_html = '<div class="content-box cb-empty">📺 视频未下载（仅描述分析）</div>'

    whisper_html = ""
    if whisper_txt:
        lang_badge = f'<span class="lang-badge">{v.get("whisper_lang","").upper()}</span>' if v.get("whisper_lang") else ""
        whisper_html = f'<div class="content-box"><div class="cb-title">🎤 语音转录（Whisper）{lang_badge}</div><div class="whisper-text">{whisper_txt[:400]}{"..." if len(whisper_txt)>400 else ""}</div></div>'

    return f"""
<div class="video-card" style="border-left:4px solid {color}">
  <div class="card-header">
    <div class="creator-info">
      <span class="uid">{v.get('uid','')}</span>
      <span class="creator">{v.get('creator','')}</span>
      <span class="followers">👥 {v.get('followers',0):,}</span>
    </div>
    <a class="vlink" href="{v['url']}" target="_blank">▶ 查看视频</a>
  </div>
  <div class="desc">"{v['desc'][:130]}{"..." if len(v['desc'])>130 else ""}"</div>
  <div class="metrics">
    <div class="m"><div class="mv">{fmt_views(v.get('views',0))}</div><div class="ml">播放量</div></div>
    <div class="m"><div class="mv">{v.get('like_rate',0):.1f}%</div><div class="ml">赞播比</div></div>
    <div class="m"><div class="mv">${v.get('revenue',0):,.0f}</div><div class="ml">有效销售额</div></div>
    <div class="m"><div class="mv">{roi_str}</div><div class="ml">万播收益</div></div>
    <div class="m"><div class="mv">{v.get('pub_time','')[:10]}</div><div class="ml">发布时间</div></div>
  </div>
  {"<span class='suspect-badge'>⚠️ 数据可疑</span>" if v.get('data_suspect') else ""}
  <div class="badges">{badges_html}</div>
  {ocr_html}
  {whisper_html}
</div>"""


def build_html(analysis, ocr, whisper, title):
    videos = analysis["videos"]
    meta   = analysis.get("meta", {})

    # 为每个视频合并内容数据
    for v in videos:
        vid_id = v["vid_id"]
        o = ocr.get(vid_id, {})
        w = whisper.get(vid_id, {})
        v["ocr_texts"]    = o.get("ocr_texts", [])
        v["structure"]    = o.get("structure", {})
        v["whisper_text"] = w.get("text", "")
        v["whisper_lang"] = w.get("language", "")
        v["has_mp4"]      = o.get("has_mp4", False)

    # 四象限各取代表性视频（Q1 优先，最多5条）
    sections_html = ""
    for q in ["Q1", "Q2", "Q3", "Q4"]:
        pool   = [v for v in videos if v.get("quadrant") == q]
        label, color, definition = Q_LABELS[q]
        cnt    = len(pool)
        avg_v  = sum(v["views"] for v in pool) // max(cnt, 1)
        avg_r  = sum(v.get("revenue",0) for v in pool) / max(cnt, 1)
        avg_lr = sum(v.get("like_rate",0) for v in pool) / max(cnt, 1)
        avg_roi= sum(v.get("roi",0) for v in pool) / max(cnt, 1)

        # 优先选有内容数据的
        picks = sorted(pool, key=lambda x: (bool(x.get("ocr_texts") or x.get("whisper_text")), x["views"]), reverse=True)[:5]
        cards = "".join(video_card(v) for v in picks)

        q_intros = {
            "Q1": "双优视频：高播放量 × 高内容效果，是最值得深度拆解和复制的爆款模板。",
            "Q2": "流量高但购买意图未被激活——可能是娱乐性强但缺少 CTA 或价值锚点，也可能是大粉账号效应。",
            "Q3": "内容信号不错但算法没有大量推流，可能受到账号权重限制或发布时间不佳的影响，内容模板本身值得参考。",
            "Q4": "双低区域，需分析原因：内容策略问题、账号受众不匹配，还是产品本身在该创作者受众中没有需求？",
        }

        sections_html += f"""
<section class="quadrant" id="{q}">
  <div class="q-header" style="background:{color}">
    <h2>{label}</h2>
    <div class="q-def">{definition}</div>
  </div>
  <div class="q-stats">
    <span>共 <b>{cnt}</b> 条视频</span>
    <span>均播放 <b>{fmt_views(avg_v)}</b></span>
    <span>均赞播比 <b>{avg_lr:.1f}%</b></span>
    <span>均销售额 <b>${avg_r:.0f}</b></span>
    <span>均万播收益 <b>${avg_roi:.1f}</b></span>
  </div>
  <div class="q-intro">{q_intros[q]}</div>
  <div class="cards">{cards}</div>
</section>"""

    # 内容类型汇总表
    type_counts = Counter(v.get("content_type","general_showcase") for v in videos)
    type_rows = ""
    ct_labels = {
        "reaction_prank": "整蛊/Reaction", "gift_scenario": "节日礼品场景",
        "halal_positioning": "Halal定位", "taste_review": "口味测评",
        "family_kids": "家庭/亲子", "price_value": "价格/超值",
        "comedy_entertainment": "搞笑娱乐", "unboxing": "开箱展示",
        "brand_official": "品牌官号", "general_showcase": "通用展示",
        "music_feature": "音乐特性",
    }
    for ct, cnt in type_counts.most_common():
        pool  = [v for v in videos if v.get("content_type") == ct]
        avg_v = sum(v["views"] for v in pool) // max(cnt, 1)
        avg_r = sum(v.get("revenue",0) for v in pool) / max(cnt, 1)
        type_rows += f"<tr><td>{ct_labels.get(ct,ct)}</td><td>{cnt}</td><td>{fmt_views(avg_v)}</td><td>${avg_r:.0f}</td></tr>"

    sku_note = f"SKU过滤: {meta.get('sku_filter')} &nbsp;·&nbsp;" if meta.get("sku_filter") else ""
    content_note = f"已进行 OCR/Whisper 内容分析: {len(ocr)} 条" if ocr else "（跳过了内容分析步骤）"

    css = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f6fa; color: #2c3e50; line-height: 1.6; }
.page-header { background: linear-gradient(135deg, #1a252f, #2980b9); color: #fff; padding: 36px 32px 28px; }
.page-header h1 { font-size: 24px; font-weight: 700; margin-bottom: 6px; }
.page-header .sub { font-size: 13px; opacity: 0.8; }
.nav { display: flex; gap: 10px; padding: 14px 28px; background: #fff; border-bottom: 1px solid #e0e0e0; flex-wrap: wrap; }
.nav a { text-decoration: none; padding: 5px 14px; border-radius: 20px; font-size: 13px; font-weight: 600; transition: all .2s; }
.nav .q1 { background: #fde8e8; color: #e74c3c; } .nav .q1:hover { background: #e74c3c; color: #fff; }
.nav .q2 { background: #fef3e2; color: #e67e22; } .nav .q2:hover { background: #e67e22; color: #fff; }
.nav .q3 { background: #e8f8f0; color: #27ae60; } .nav .q3:hover { background: #27ae60; color: #fff; }
.nav .q4 { background: #f0f0f0; color: #7f8c8d; } .nav .q4:hover { background: #7f8c8d; color: #fff; }
.nav .types { background: #eaf4ff; color: #2980b9; } .nav .types:hover { background: #2980b9; color: #fff; }
.main { max-width: 1100px; margin: 0 auto; padding: 24px 16px; }
.overview-table { background: #fff; border-radius: 10px; padding: 20px; margin-bottom: 28px; box-shadow: 0 1px 6px rgba(0,0,0,.06); }
.overview-table h3 { font-size: 15px; margin-bottom: 12px; }
.overview-table table { width: 100%; border-collapse: collapse; font-size: 13px; }
.overview-table th { background: #f8f9fa; padding: 8px 10px; text-align: left; border: 1px solid #e8e8e8; }
.overview-table td { padding: 8px 10px; border: 1px solid #e8e8e8; }
.quadrant { background: #fff; border-radius: 12px; margin-bottom: 28px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,.07); }
.q-header { padding: 18px 24px; color: #fff; }
.q-header h2 { font-size: 19px; font-weight: 700; }
.q-def { font-size: 12px; opacity: 0.9; margin-top: 3px; }
.q-stats { display: flex; gap: 18px; padding: 10px 24px; background: #f8f9fa; flex-wrap: wrap; font-size: 13px; border-bottom: 1px solid #ebebeb; }
.q-intro { padding: 10px 24px; font-size: 13px; color: #555; background: #fdfdfd; border-bottom: 1px solid #f0f0f0; }
.cards { padding: 0 16px 12px; }
.video-card { margin: 12px 8px; border: 1px solid #e8e8e8; border-radius: 8px; padding: 14px; background: #fafafa; }
.card-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px; }
.creator-info { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.uid { font-weight: 700; font-size: 14px; }
.creator { color: #888; font-size: 13px; }
.followers { font-size: 12px; color: #aaa; }
.vlink { font-size: 12px; color: #2980b9; text-decoration: none; white-space: nowrap; }
.vlink:hover { text-decoration: underline; }
.desc { font-size: 13px; color: #555; font-style: italic; margin: 7px 0; padding: 7px 10px; background: #fff; border-radius: 6px; border: 1px solid #efefef; }
.metrics { display: flex; border: 1px solid #e8e8e8; border-radius: 8px; overflow: hidden; background: #fff; margin: 10px 0; }
.m { flex: 1; text-align: center; padding: 8px 4px; border-right: 1px solid #e8e8e8; }
.m:last-child { border-right: none; }
.mv { font-size: 14px; font-weight: 700; }
.ml { font-size: 11px; color: #999; margin-top: 2px; }
.badges { display: flex; gap: 5px; flex-wrap: wrap; margin: 8px 0; }
.badge { font-size: 11px; padding: 3px 8px; border-radius: 12px; font-weight: 600; }
.badge-yes { background: #d5f5e3; color: #1e8449; }
.suspect-badge { font-size: 11px; padding: 3px 8px; border-radius: 12px; background: #fef9e7; color: #d68910; border: 1px solid #f9ca24; }
.content-box { margin-top: 10px; padding: 10px 12px; background: #fff; border: 1px dashed #ddd; border-radius: 6px; font-size: 12px; }
.cb-empty { color: #aaa; font-style: italic; }
.cb-title { font-weight: 600; color: #555; margin-bottom: 5px; }
.cb-list { padding-left: 16px; color: #444; line-height: 1.8; }
.whisper-text { color: #333; line-height: 1.7; white-space: pre-wrap; }
.lang-badge { font-size: 10px; background: #eaf4ff; color: #2980b9; padding: 1px 6px; border-radius: 8px; margin-left: 6px; vertical-align: middle; }
@media(max-width:600px) { .metrics { flex-wrap: wrap; } .m { flex: 0 0 33%; } }
"""

    return f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{css}</style>
</head>
<body>
<div class="page-header">
  <h1>📊 {title}</h1>
  <div class="sub">
    {sku_note}共 {len(videos)} 条视频 &nbsp;·&nbsp;
    {content_note} &nbsp;·&nbsp;
    生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}
  </div>
</div>
<nav class="nav">
  <a href="#Q1" class="q1">🔥 Q1 流量爆款</a>
  <a href="#Q2" class="q2">⚠️ Q2 流量有·效果弱</a>
  <a href="#Q3" class="q3">💡 Q3 内容信号好·流量差</a>
  <a href="#Q4" class="q4">❄️ Q4 双低</a>
  <a href="#types" class="types">📋 内容类型汇总</a>
</nav>
<div class="main">
  {sections_html}
  <section class="overview-table" id="types">
    <h3>📋 内容类型综合表现</h3>
    <table>
      <tr><th>内容类型</th><th>视频数</th><th>平均播放量</th><th>平均销售额</th></tr>
      {type_rows}
    </table>
  </section>
</div>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser(description="生成 HTML 分析报告")
    parser.add_argument("--dir",   required=True, help="项目目录")
    parser.add_argument("--title", default="TikTok 达人内容智能分析报告", help="报告标题")
    args = parser.parse_args()

    project_dir = args.dir
    out_path    = os.path.join(project_dir, "report.html")

    print(f"📂 读取项目目录: {project_dir}")
    analysis, ocr, whisper = load_data(project_dir)

    if not analysis:
        print("❌ 未找到 analysis_data.json，请先运行 analyze_csv.py")
        return

    total  = len(analysis["videos"])
    has_ocr = len(ocr)
    has_asr = len(whisper)
    print(f"   视频总数: {total}条")
    print(f"   OCR 数据: {has_ocr}条视频")
    print(f"   Whisper 转录: {has_asr}条视频")

    print("🖥️  生成 HTML 报告...")
    html = build_html(analysis, ocr, whisper, args.title)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"✅ 报告已生成: {out_path}")
    print(f"   用浏览器打开: open {out_path}")


if __name__ == "__main__":
    main()
