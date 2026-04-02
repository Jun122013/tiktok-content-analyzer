#!/usr/bin/env python3
"""
全域爆款视频分析系统 — 第5步：最终分类确认
叠加 OCR + Whisper 内容信号，确认三分类（大达人/小达人/机构自拍）。
不确定的机构视频归入小达人并标记 suspected_agency。
用法: python3 classify_final.py --dir /path/to/project
"""
import argparse, json, os

BIG_CREATOR_FOLLOWERS = 20_000

AGENCY_THRESHOLD_HIGH = 6
AGENCY_THRESHOLD_MID  = 3


def compute_agency_score_content(ocr_info, whisper_info):
    """第二轮机构自拍评分（基于 OCR + Whisper 内容信号）"""
    score = 0
    reasons = []

    agency_ocr = ocr_info.get("agency_signals_ocr", {})
    if agency_ocr.get("template_overlay"):
        score += 2
        reasons.append(f"模板化排版({agency_ocr.get('template_overlay_count', 0)}处)")
    if agency_ocr.get("heavy_price_overlay"):
        score += 1
        reasons.append("大量价格标注")

    sp = whisper_info.get("speech_pattern", {})
    if sp.get("is_likely_tts"):
        score += 3
        reasons.append("AI/TTS合成语音")
    if sp.get("speech_type") == "no_speech":
        score += 1
        reasons.append("无语音(纯BGM)")

    if whisper_info.get("is_scripted"):
        score += 2
        reasons.append("高度结构化卖点话术")

    return score, reasons


def classify_final(video, ocr_info, whisper_info):
    """最终分类"""
    data_score = video.get("agency_score_data", 0)
    data_reasons = video.get("agency_reasons", [])

    content_score, content_reasons = compute_agency_score_content(ocr_info, whisper_info)

    total_score = data_score + content_score
    all_reasons = data_reasons + content_reasons

    followers = video.get("followers", 0)

    if total_score >= AGENCY_THRESHOLD_HIGH:
        final_type = "agency"
        suspected_agency = False
    elif total_score >= AGENCY_THRESHOLD_MID:
        if followers >= BIG_CREATOR_FOLLOWERS:
            final_type = "big_creator"
        else:
            final_type = "small_creator"
        suspected_agency = True
    else:
        if followers >= BIG_CREATOR_FOLLOWERS:
            final_type = "big_creator"
        else:
            final_type = "small_creator"
        suspected_agency = False

    return {
        "final_type":       final_type,
        "suspected_agency": suspected_agency,
        "agency_score_total": total_score,
        "agency_score_data":  data_score,
        "agency_score_content": content_score,
        "agency_reasons":    all_reasons,
    }


def main():
    parser = argparse.ArgumentParser(description="全域爆款 — 最终分类确认")
    parser.add_argument("--dir", required=True, help="项目目录")
    args = parser.parse_args()

    project_dir = args.dir
    data_path   = os.path.join(project_dir, "analysis_data.json")
    ocr_path    = os.path.join(project_dir, "content_analysis", "ocr_data.json")
    whisper_path = os.path.join(project_dir, "content_analysis", "whisper_transcripts.json")
    out_path    = os.path.join(project_dir, "final_classified.json")

    if not os.path.exists(data_path):
        print("❌ 未找到 analysis_data.json")
        return

    with open(data_path, encoding="utf-8") as f:
        data = json.load(f)

    ocr_data = {}
    if os.path.exists(ocr_path):
        with open(ocr_path, encoding="utf-8") as f:
            ocr_data = json.load(f)

    whisper_data = {}
    if os.path.exists(whisper_path):
        with open(whisper_path, encoding="utf-8") as f:
            whisper_data = json.load(f)

    print(f"📊 开始最终分类...")
    print(f"   视频总数: {len(data['videos'])}")
    print(f"   OCR 数据: {len(ocr_data)} 条")
    print(f"   Whisper 数据: {len(whisper_data)} 条\n")

    classified = []
    type_counts = {"big_creator": 0, "small_creator": 0, "agency": 0}
    suspect_count = 0

    for v in data["videos"]:
        vid_id = v["vid_id"]
        ocr_info = ocr_data.get(vid_id, {})
        whisper_info = whisper_data.get(vid_id, {})

        classification = classify_final(v, ocr_info, whisper_info)

        enriched = {**v}
        enriched["final_type"] = classification["final_type"]
        enriched["suspected_agency"] = classification["suspected_agency"]
        enriched["agency_score_total"] = classification["agency_score_total"]
        enriched["agency_score_data"] = classification["agency_score_data"]
        enriched["agency_score_content"] = classification["agency_score_content"]
        enriched["agency_reasons"] = classification["agency_reasons"]

        enriched["ocr_texts"] = ocr_info.get("ocr_texts", [])
        enriched["conversion_signals"] = ocr_info.get("conversion_signals", {})
        enriched["agency_signals_ocr"] = ocr_info.get("agency_signals_ocr", {})
        enriched["has_mp4"] = ocr_info.get("has_mp4", False)

        enriched["whisper_text"] = whisper_info.get("text", "")
        enriched["whisper_lang"] = whisper_info.get("language", "")
        enriched["speech_pattern"] = whisper_info.get("speech_pattern", {})
        enriched["speech_structure"] = whisper_info.get("speech_structure", {})
        enriched["is_scripted"] = whisper_info.get("is_scripted", False)

        type_counts[classification["final_type"]] += 1
        if classification["suspected_agency"]:
            suspect_count += 1

        classified.append(enriched)

    labels = {"big_creator": "🔴 大达人", "small_creator": "🟡 小达人", "agency": "🔵 机构自拍"}
    print("📊 最终分类结果：")
    for t, count in type_counts.items():
        pool = [v for v in classified if v["final_type"] == t]
        avg_v = sum(v["views"] for v in pool) // max(len(pool), 1) if pool else 0
        avg_r = sum(v["revenue"] for v in pool) / max(len(pool), 1) if pool else 0
        print(f"   {labels[t]}: {count}条 | 均播{avg_v//10000}万 | 均销售额${avg_r:.0f}")

    if suspect_count:
        print(f"\n   ⚠️ 其中标记'疑似机构': {suspect_count}条（已归入小达人，待人工确认）")

    agency_videos = [v for v in classified if v["final_type"] == "agency"]
    if agency_videos:
        print(f"\n🔵 机构自拍视频详情（前5条）：")
        for v in sorted(agency_videos, key=lambda x: x["agency_score_total"], reverse=True)[:5]:
            reasons = ", ".join(v["agency_reasons"][:3])
            print(f"   @{v['uid']} | 得分{v['agency_score_total']} | {reasons}")

    out_data = {
        "meta": {
            **data.get("meta", {}),
            "classification_time": __import__("datetime").datetime.now().isoformat(),
            "type_counts": type_counts,
            "suspected_agency_count": suspect_count,
        },
        "videos": classified,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_data, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 最终分类结果已保存: {out_path}")
    print(f"下一步：运行 build_report.py --dir {project_dir}")


if __name__ == "__main__":
    main()
