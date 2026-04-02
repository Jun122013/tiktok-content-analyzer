#!/usr/bin/env python3
"""
全域爆款视频分析系统 — 第6步：HTML 报告生成
整合 final_classified.json + ocr + whisper，按三分类输出报告。
用法: python3 build_report.py --dir /path/to/project [--title "报告标题"]
"""
import argparse, json, os
from datetime import datetime
from collections import Counter


def fmt_views(n):
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n // 10000}万"
    return f"{n:,}"


TYPE_CONFIG = {
    "big_creator": {
        "label":   "🔴 大达人视频",
        "color":   "#e74c3c",
        "desc":    "粉丝≥2万 | 付基础费+佣金合作 | 分析转化话术与流量驱动要素",
        "intro":   "大达人拥有较强的粉丝基础和内容能力，视频火的千奇百怪。"
                   "重点分析：什么内容/话术/推荐逻辑最能促成转化？视频的哪个要素带来了流量？",
    },
    "small_creator": {
        "label":   "🟡 小达人视频",
        "color":   "#f39c12",
        "desc":    "粉丝<2万 | 纯佣金/寄样合作 | 提取低成本可复制的爆款模式",
        "intro":   "小达人成本低、brief简短，但也能出爆款——说明内容本身有力量。"
                   "重点关注可复制的模式：什么内容/话术/推荐逻辑最能促成转化？哪些视频值得让更多达人参考？",
    },
    "agency": {
        "label":   "🔵 机构自拍视频",
        "color":   "#3498db",
        "desc":    "机构批量生产 | 混剪/AI生成 | 模式固定、成本低、直接呈现卖点",
        "intro":   "机构自拍模式固定，可快速拆解和复制。"
                   "重点输出：拍摄结构模板、Brief还原、转化话术脚本。",
    },
}

SIGNAL_LABELS = {
    "has_hook":           "🎣 Hook开场",
    "has_reaction":       "😱 Reaction/惊喜",
    "has_value_claim":    "💰 价格/超值",
    "has_cta":            "🛒 CTA购买引导",
    "has_social_proof":   "📢 社会证明",
    "has_urgency":        "⏰ 紧迫感",
    "has_comparison":     "⚖️ 对比展示",
    "has_personal_story": "💬 个人体验",
}


def badge_html(cond, text):
    if cond:
        return f'<span class="badge badge-yes">{text}</span>'
    return ""


def noise_badge(flags):
    if not flags:
        return ""
    label_map = {
        "high_views_low_revenue": "高播低销(已清洗)",
        "low_views_high_revenue": "低播高销(已清洗)",
        "abnormal_like_rate":     "赞播比异常",
        "sales_revenue_mismatch": "销量/销售额不匹配",
    }
    badges = "".join(
        f'<span class="noise-badge">{label_map.get(f, f)}</span>'
        for f in flags
    )
    return f'<div class="noise-badges">{badges}</div>'


def suspect_badge(v):
    if v.get("suspected_agency"):
        score = v.get("agency_score_total", 0)
        return f'<span class="suspect-badge">⚠️ 疑似机构 (得分{score})</span>'
    return ""


def speech_structure_html(v):
    ss = v.get("speech_structure", {})
    if not ss or not ss.get("hook"):
        return ""

    hook = ss.get("hook", "")
    body = ss.get("body", "")
    cta  = ss.get("cta", "")
    dur  = ss.get("total_duration", 0)

    parts = []
    if hook:
        parts.append(f'<div class="ss-part"><span class="ss-label ss-hook">🎣 Hook</span><span class="ss-text">{hook[:120]}</span></div>')
    if body:
        body_preview = body[:200] + ("..." if len(body) > 200 else "")
        parts.append(f'<div class="ss-part"><span class="ss-label ss-body">📝 主体</span><span class="ss-text">{body_preview}</span></div>')
    if cta:
        parts.append(f'<div class="ss-part"><span class="ss-label ss-cta">🛒 CTA</span><span class="ss-text">{cta[:120]}</span></div>')

    sp = v.get("speech_pattern", {})
    tts_tag = ""
    if sp.get("is_likely_tts"):
        tts_tag = '<span class="tts-badge">🤖 AI语音</span>'

    lang = v.get("whisper_lang", "")
    lang_tag = f'<span class="lang-badge">{lang.upper()}</span>' if lang else ""

    return f'''<div class="speech-box">
  <div class="sb-title">🎤 话术结构 ({dur:.0f}秒) {lang_tag} {tts_tag}</div>
  {"".join(parts)}
</div>'''


def ocr_html(v):
    ocr_texts = v.get("ocr_texts", [])
    if ocr_texts:
        items = "".join(f"<li>{t}</li>" for t in ocr_texts[:12])
        return f'<div class="content-box"><div class="cb-title">📺 画面文字（OCR）</div><ul class="cb-list">{items}</ul></div>'
    elif v.get("has_mp4"):
        return '<div class="content-box cb-empty">📺 视频已下载，OCR未识别到文字</div>'
    return '<div class="content-box cb-empty">📺 视频未下载（仅描述分析）</div>'


def whisper_full_html(v):
    text = v.get("whisper_text", "")
    if not text:
        return ""
    preview = text[:500] + ("..." if len(text) > 500 else "")
    scripted_tag = '<span class="scripted-badge">📋 结构化卖点话术</span>' if v.get("is_scripted") else ""
    return f'''<div class="content-box">
  <div class="cb-title">🎤 完整转录 {scripted_tag}</div>
  <div class="whisper-text">{preview}</div>
</div>'''


def video_card(v, show_agency_detail=False):
    ft = v.get("final_type", "small_creator")
    cfg = TYPE_CONFIG.get(ft, TYPE_CONFIG["small_creator"])
    color = cfg["color"]

    signals = v.get("conversion_signals", {})
    badges = "".join(badge_html(signals.get(k), label) for k, label in SIGNAL_LABELS.items())

    roi_str = f"${v.get('roi', 0):.1f}/万播" if v.get("roi", 0) > 0 else "$0"

    agency_detail = ""
    if show_agency_detail:
        reasons = v.get("agency_reasons", [])
        if reasons:
            reasons_str = " · ".join(reasons[:4])
            score = v.get("agency_score_total", 0)
            agency_detail = f'<div class="agency-detail">机构判定依据 (得分{score}): {reasons_str}</div>'

    return f"""
<div class="video-card" style="border-left:4px solid {color}">
  <div class="card-header">
    <div class="creator-info">
      <span class="uid">{v.get('uid', '')}</span>
      <span class="creator">{v.get('creator', '')}</span>
      <span class="followers">👥 {v.get('followers', 0):,}</span>
    </div>
    <a class="vlink" href="{v['url']}" target="_blank">▶ 查看视频</a>
  </div>
  <div class="desc">"{v['desc'][:150]}{"..." if len(v['desc']) > 150 else ""}"</div>
  <div class="metrics">
    <div class="m"><div class="mv">{fmt_views(v.get('views', 0))}</div><div class="ml">播放量</div></div>
    <div class="m"><div class="mv">{v.get('like_rate', 0):.1f}%</div><div class="ml">赞播比</div></div>
    <div class="m"><div class="mv">${v.get('revenue', 0):,.0f}</div><div class="ml">有效销售额</div></div>
    <div class="m"><div class="mv">{roi_str}</div><div class="ml">万播收益</div></div>
    <div class="m"><div class="mv">{v.get('pub_time', '')[:10]}</div><div class="ml">发布时间</div></div>
  </div>
  {noise_badge(v.get('noise_flags', []))}
  {suspect_badge(v)}
  {agency_detail}
  <div class="badges">{badges}</div>
  {speech_structure_html(v)}
  {ocr_html(v)}
  {whisper_full_html(v)}
</div>"""


def compute_signal_frequency(videos):
    """统计某类视频中各转化信号出现频率，以及高播放 vs 低播放的对比"""
    if not videos:
        return {}

    median_views = sorted(v["views"] for v in videos)[len(videos) // 2]
    high_pool = [v for v in videos if v["views"] >= median_views]
    low_pool  = [v for v in videos if v["views"] < median_views]

    results = {}
    for sig_key in SIGNAL_LABELS:
        total_rate = sum(1 for v in videos if v.get("conversion_signals", {}).get(sig_key)) / max(len(videos), 1)
        high_rate = sum(1 for v in high_pool if v.get("conversion_signals", {}).get(sig_key)) / max(len(high_pool), 1)
        low_rate = sum(1 for v in low_pool if v.get("conversion_signals", {}).get(sig_key)) / max(len(low_pool), 1)
        results[sig_key] = {
            "total_pct": round(total_rate * 100, 1),
            "high_views_pct": round(high_rate * 100, 1),
            "low_views_pct": round(low_rate * 100, 1),
            "diff": round((high_rate - low_rate) * 100, 1),
        }
    return results


def signal_analysis_html(pool, type_key):
    """生成转化要素和流量驱动要素分析"""
    freq = compute_signal_frequency(pool)
    if not freq:
        return ""

    conversion_rows = ""
    for sig_key, label in SIGNAL_LABELS.items():
        f = freq.get(sig_key, {})
        conversion_rows += f"<tr><td>{label}</td><td>{f.get('total_pct', 0)}%</td></tr>"

    traffic_rows = ""
    sorted_by_diff = sorted(freq.items(), key=lambda x: abs(x[1].get("diff", 0)), reverse=True)
    for sig_key, f in sorted_by_diff:
        label = SIGNAL_LABELS.get(sig_key, sig_key)
        diff = f.get("diff", 0)
        direction = "↑" if diff > 0 else "↓"
        color = "#27ae60" if diff > 0 else "#e74c3c"
        traffic_rows += (
            f"<tr><td>{label}</td>"
            f"<td>{f.get('high_views_pct', 0)}%</td>"
            f"<td>{f.get('low_views_pct', 0)}%</td>"
            f"<td style='color:{color};font-weight:700'>{direction} {abs(diff):.1f}%</td></tr>"
        )

    return f"""
<div class="analysis-block">
  <div class="ab-row">
    <div class="ab-half">
      <h4>💡 转化要素出现频率</h4>
      <p class="ab-note">在该类视频中，各转化信号出现的比例</p>
      <table class="ab-table">
        <tr><th>信号</th><th>出现率</th></tr>
        {conversion_rows}
      </table>
    </div>
    <div class="ab-half">
      <h4>📈 流量驱动要素（高播放 vs 低播放对比）</h4>
      <p class="ab-note">以播放量中位数分组，对比高/低播放视频的信号出现率差异</p>
      <table class="ab-table">
        <tr><th>信号</th><th>高播放组</th><th>低播放组</th><th>差值</th></tr>
        {traffic_rows}
      </table>
    </div>
  </div>
</div>"""


def build_section(type_key, pool, max_cards=8):
    cfg = TYPE_CONFIG[type_key]
    cnt = len(pool)
    if cnt == 0:
        return ""

    avg_v = sum(v["views"] for v in pool) // max(cnt, 1)
    avg_r = sum(v["revenue"] for v in pool) / max(cnt, 1)
    avg_f = sum(v["followers"] for v in pool) // max(cnt, 1)
    avg_lr = sum(v.get("like_rate", 0) for v in pool) / max(cnt, 1)

    analysis = signal_analysis_html(pool, type_key)

    show_agency = (type_key == "agency")
    picks = sorted(pool, key=lambda x: (
        bool(x.get("whisper_text") or x.get("ocr_texts")),
        x.get("revenue", 0),
        x["views"],
    ), reverse=True)[:max_cards]
    cards = "".join(video_card(v, show_agency_detail=show_agency) for v in picks)

    suspect_note = ""
    if type_key == "small_creator":
        suspects = [v for v in pool if v.get("suspected_agency")]
        if suspects:
            suspect_note = f'<div class="suspect-note">⚠️ 其中 {len(suspects)} 条标记为"疑似机构自拍"，请人工复核</div>'

    return f"""
<section class="type-section" id="{type_key}">
  <div class="section-header" style="background:{cfg['color']}">
    <h2>{cfg['label']}</h2>
    <div class="section-desc">{cfg['desc']}</div>
  </div>
  <div class="section-stats">
    <span>共 <b>{cnt}</b> 条</span>
    <span>均粉丝 <b>{avg_f:,}</b></span>
    <span>均播放 <b>{fmt_views(avg_v)}</b></span>
    <span>均赞播比 <b>{avg_lr:.1f}%</b></span>
    <span>均销售额 <b>${avg_r:.0f}</b></span>
  </div>
  <div class="section-intro">{cfg['intro']}</div>
  {suspect_note}
  {analysis}
  <div class="cards">{cards}</div>
</section>"""


def build_overview(videos, type_counts, noise_count, suspect_count):
    total = len(videos)

    type_rows = ""
    for t in ["big_creator", "small_creator", "agency"]:
        pool = [v for v in videos if v.get("final_type") == t]
        if not pool:
            continue
        cfg = TYPE_CONFIG[t]
        cnt = len(pool)
        avg_v = sum(v["views"] for v in pool) // max(cnt, 1)
        avg_r = sum(v["revenue"] for v in pool) / max(cnt, 1)
        avg_roi = sum(v.get("roi", 0) for v in pool) / max(cnt, 1)
        type_rows += (
            f"<tr><td><span style='color:{cfg['color']}'>{cfg['label']}</span></td>"
            f"<td>{cnt}</td><td>{fmt_views(avg_v)}</td>"
            f"<td>${avg_r:.0f}</td><td>${avg_roi:.1f}</td></tr>"
        )

    top_roi_rows = ""
    clean = [v for v in videos if not v.get("noise_flags")]
    for v in sorted(clean, key=lambda x: x.get("roi", 0), reverse=True)[:5]:
        ft = v.get("final_type", "")
        cfg = TYPE_CONFIG.get(ft, TYPE_CONFIG["small_creator"])
        top_roi_rows += (
            f"<tr><td>{v.get('uid','')}</td>"
            f"<td><span style='color:{cfg['color']}'>{cfg['label']}</span></td>"
            f"<td>{fmt_views(v['views'])}</td>"
            f"<td>${v.get('roi', 0):.1f}</td>"
            f"<td>${v.get('revenue', 0):.0f}</td></tr>"
        )

    return f"""
<div class="overview">
  <div class="ov-grid">
    <div class="ov-card">
      <div class="ov-num">{total}</div>
      <div class="ov-label">视频总数</div>
    </div>
    <div class="ov-card">
      <div class="ov-num">{type_counts.get('big_creator', 0)}</div>
      <div class="ov-label">🔴 大达人</div>
    </div>
    <div class="ov-card">
      <div class="ov-num">{type_counts.get('small_creator', 0)}</div>
      <div class="ov-label">🟡 小达人</div>
    </div>
    <div class="ov-card">
      <div class="ov-num">{type_counts.get('agency', 0)}</div>
      <div class="ov-label">🔵 机构自拍</div>
    </div>
    <div class="ov-card">
      <div class="ov-num">{noise_count}</div>
      <div class="ov-label">⚠️ 噪声数据</div>
    </div>
    <div class="ov-card">
      <div class="ov-num">{suspect_count}</div>
      <div class="ov-label">🔍 疑似机构</div>
    </div>
  </div>

  <div class="ov-tables">
    <div class="ov-table-wrap">
      <h3>📊 三分类综合表现</h3>
      <table class="ov-table">
        <tr><th>类型</th><th>视频数</th><th>均播放</th><th>均销售额</th><th>均万播收益</th></tr>
        {type_rows}
      </table>
    </div>
    <div class="ov-table-wrap">
      <h3>💰 Top 5 万播收益（排除噪声）</h3>
      <table class="ov-table">
        <tr><th>达人</th><th>类型</th><th>播放量</th><th>万播收益</th><th>销售额</th></tr>
        {top_roi_rows}
      </table>
    </div>
  </div>
</div>"""


CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f5f6fa; color: #2c3e50; line-height: 1.6; }
.page-header { background: linear-gradient(135deg, #1a252f, #2c3e50); color: #fff; padding: 36px 32px 28px; }
.page-header h1 { font-size: 24px; font-weight: 700; margin-bottom: 6px; }
.page-header .sub { font-size: 13px; opacity: 0.8; }
.nav { display: flex; gap: 10px; padding: 14px 28px; background: #fff; border-bottom: 1px solid #e0e0e0; flex-wrap: wrap; position: sticky; top: 0; z-index: 100; }
.nav a { text-decoration: none; padding: 6px 16px; border-radius: 20px; font-size: 13px; font-weight: 600; transition: all .2s; }
.nav .n-big    { background: #fde8e8; color: #e74c3c; } .nav .n-big:hover    { background: #e74c3c; color: #fff; }
.nav .n-small  { background: #fef3e2; color: #f39c12; } .nav .n-small:hover  { background: #f39c12; color: #fff; }
.nav .n-agency { background: #dbeafe; color: #3498db; } .nav .n-agency:hover { background: #3498db; color: #fff; }
.nav .n-ov     { background: #f0f0f0; color: #555; }    .nav .n-ov:hover     { background: #555; color: #fff; }
.main { max-width: 1200px; margin: 0 auto; padding: 24px 16px; }

/* Overview */
.overview { margin-bottom: 28px; }
.ov-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; margin-bottom: 20px; }
.ov-card { background: #fff; border-radius: 10px; padding: 18px 14px; text-align: center; box-shadow: 0 1px 5px rgba(0,0,0,.06); }
.ov-num { font-size: 28px; font-weight: 800; color: #2c3e50; }
.ov-label { font-size: 12px; color: #888; margin-top: 4px; }
.ov-tables { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
.ov-table-wrap { background: #fff; border-radius: 10px; padding: 18px; box-shadow: 0 1px 5px rgba(0,0,0,.06); }
.ov-table-wrap h3 { font-size: 14px; margin-bottom: 10px; }
.ov-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.ov-table th { background: #f8f9fa; padding: 8px 10px; text-align: left; border: 1px solid #e8e8e8; }
.ov-table td { padding: 8px 10px; border: 1px solid #e8e8e8; }

/* Section */
.type-section { background: #fff; border-radius: 12px; margin-bottom: 28px; overflow: hidden; box-shadow: 0 2px 8px rgba(0,0,0,.07); }
.section-header { padding: 20px 24px; color: #fff; }
.section-header h2 { font-size: 20px; font-weight: 700; }
.section-desc { font-size: 12px; opacity: 0.9; margin-top: 3px; }
.section-stats { display: flex; gap: 18px; padding: 12px 24px; background: #f8f9fa; flex-wrap: wrap; font-size: 13px; border-bottom: 1px solid #ebebeb; }
.section-intro { padding: 12px 24px; font-size: 13px; color: #555; background: #fdfdfd; border-bottom: 1px solid #f0f0f0; }
.suspect-note { padding: 8px 24px; font-size: 12px; color: #d68910; background: #fef9e7; border-bottom: 1px solid #f0f0f0; }

/* Analysis block */
.analysis-block { padding: 16px 24px; border-bottom: 1px solid #f0f0f0; }
.ab-row { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }
.ab-half h4 { font-size: 14px; margin-bottom: 4px; }
.ab-note { font-size: 11px; color: #999; margin-bottom: 8px; }
.ab-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.ab-table th { background: #f8f9fa; padding: 6px 8px; text-align: left; border: 1px solid #e8e8e8; }
.ab-table td { padding: 6px 8px; border: 1px solid #e8e8e8; }

/* Cards */
.cards { padding: 0 16px 16px; }
.video-card { margin: 12px 8px; border: 1px solid #e8e8e8; border-radius: 8px; padding: 16px; background: #fafafa; }
.card-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px; }
.creator-info { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.uid { font-weight: 700; font-size: 14px; }
.creator { color: #888; font-size: 13px; }
.followers { font-size: 12px; color: #aaa; }
.vlink { font-size: 12px; color: #2980b9; text-decoration: none; white-space: nowrap; }
.vlink:hover { text-decoration: underline; }
.desc { font-size: 13px; color: #555; font-style: italic; margin: 7px 0; padding: 8px 12px; background: #fff; border-radius: 6px; border: 1px solid #efefef; }
.metrics { display: flex; border: 1px solid #e8e8e8; border-radius: 8px; overflow: hidden; background: #fff; margin: 10px 0; }
.m { flex: 1; text-align: center; padding: 8px 4px; border-right: 1px solid #e8e8e8; }
.m:last-child { border-right: none; }
.mv { font-size: 14px; font-weight: 700; }
.ml { font-size: 11px; color: #999; margin-top: 2px; }
.badges { display: flex; gap: 5px; flex-wrap: wrap; margin: 8px 0; }
.badge { font-size: 11px; padding: 3px 8px; border-radius: 12px; font-weight: 600; }
.badge-yes { background: #d5f5e3; color: #1e8449; }
.noise-badges { margin: 6px 0; }
.noise-badge { font-size: 10px; padding: 2px 8px; border-radius: 10px; background: #fef9e7; color: #d68910; border: 1px solid #f9ca24; margin-right: 4px; }
.suspect-badge { display: inline-block; font-size: 11px; padding: 3px 10px; border-radius: 12px; background: #fff3cd; color: #856404; border: 1px solid #ffc107; margin: 4px 0; }
.agency-detail { font-size: 11px; color: #3498db; background: #eaf4ff; padding: 6px 10px; border-radius: 6px; margin: 6px 0; }

/* Speech structure */
.speech-box { margin-top: 10px; padding: 12px; background: #fff; border: 1px solid #ddd; border-radius: 8px; }
.sb-title { font-weight: 600; font-size: 13px; color: #333; margin-bottom: 8px; }
.ss-part { display: flex; gap: 8px; margin-bottom: 6px; align-items: flex-start; }
.ss-label { flex-shrink: 0; font-size: 11px; padding: 2px 8px; border-radius: 10px; font-weight: 600; }
.ss-hook { background: #fde8e8; color: #e74c3c; }
.ss-body { background: #eaf4ff; color: #2980b9; }
.ss-cta  { background: #d5f5e3; color: #1e8449; }
.ss-text { font-size: 12px; color: #444; line-height: 1.5; }
.tts-badge { font-size: 10px; background: #f8d7da; color: #721c24; padding: 2px 8px; border-radius: 10px; }
.scripted-badge { font-size: 10px; background: #d1ecf1; color: #0c5460; padding: 2px 8px; border-radius: 10px; }
.lang-badge { font-size: 10px; background: #eaf4ff; color: #2980b9; padding: 2px 6px; border-radius: 8px; }

/* Content boxes */
.content-box { margin-top: 10px; padding: 10px 12px; background: #fff; border: 1px dashed #ddd; border-radius: 6px; font-size: 12px; }
.cb-empty { color: #aaa; font-style: italic; }
.cb-title { font-weight: 600; color: #555; margin-bottom: 5px; }
.cb-list { padding-left: 16px; color: #444; line-height: 1.8; }
.whisper-text { color: #333; line-height: 1.7; white-space: pre-wrap; font-size: 12px; }

@media(max-width:768px) {
  .ov-tables { grid-template-columns: 1fr; }
  .ab-row { grid-template-columns: 1fr; }
  .metrics { flex-wrap: wrap; }
  .m { flex: 0 0 33%; }
}
"""


def build_html(videos, title):
    type_counts = Counter(v.get("final_type", "small_creator") for v in videos)
    noise_count = sum(1 for v in videos if v.get("noise_flags"))
    suspect_count = sum(1 for v in videos if v.get("suspected_agency"))

    overview = build_overview(videos, type_counts, noise_count, suspect_count)

    sections = ""
    for t in ["big_creator", "small_creator", "agency"]:
        pool = [v for v in videos if v.get("final_type") == t]
        sections += build_section(t, pool)

    return f"""<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{CSS}</style>
</head>
<body>
<div class="page-header">
  <h1>📊 {title}</h1>
  <div class="sub">
    共 {len(videos)} 条视频 &nbsp;·&nbsp;
    大达人 {type_counts.get('big_creator', 0)} | 小达人 {type_counts.get('small_creator', 0)} | 机构自拍 {type_counts.get('agency', 0)}
    &nbsp;·&nbsp; 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}
  </div>
</div>
<nav class="nav">
  <a href="#overview" class="n-ov">📋 概览</a>
  <a href="#big_creator" class="n-big">🔴 大达人</a>
  <a href="#small_creator" class="n-small">🟡 小达人</a>
  <a href="#agency" class="n-agency">🔵 机构自拍</a>
</nav>
<div class="main">
  <div id="overview">{overview}</div>
  {sections}
</div>
</body>
</html>"""


def main():
    parser = argparse.ArgumentParser(description="全域爆款 — 生成 HTML 分析报告")
    parser.add_argument("--dir", required=True, help="项目目录")
    parser.add_argument("--title", default="全域爆款视频分析报告", help="报告标题")
    args = parser.parse_args()

    project_dir = args.dir
    final_path  = os.path.join(project_dir, "final_classified.json")
    data_path   = os.path.join(project_dir, "analysis_data.json")
    out_path    = os.path.join(project_dir, "report.html")

    if os.path.exists(final_path):
        print(f"📂 读取最终分类数据: {final_path}")
        with open(final_path, encoding="utf-8") as f:
            data = json.load(f)
    elif os.path.exists(data_path):
        print(f"📂 未找到 final_classified.json，使用初判数据: {data_path}")
        with open(data_path, encoding="utf-8") as f:
            data = json.load(f)
        for v in data["videos"]:
            v["final_type"] = v.get("preliminary_type", "small_creator")
            if v["final_type"] == "small_creator_suspect":
                v["final_type"] = "small_creator"
                v["suspected_agency"] = True
    else:
        print("❌ 未找到分析数据文件")
        return

    videos = data["videos"]
    print(f"   视频总数: {len(videos)}条")

    print("🖥️  生成 HTML 报告...")
    html = build_html(videos, args.title)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"✅ 报告已生成: {out_path}")
    print(f"   用浏览器打开: open {out_path}")


if __name__ == "__main__":
    main()
