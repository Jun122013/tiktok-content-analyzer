#!/usr/bin/env python3
"""
全域爆款视频分析系统 — 第3步：视频帧 OCR 内容提取 + 机构信号检测
读取 analysis_data.json，对已下载的 mp4 进行帧提取 + RapidOCR 文字识别，检测机构自拍信号。
用法: python3 content_extract.py --dir /path/to/project [--max-videos 20] [--max-frames 12]
"""
import argparse, json, os, re, subprocess
from datetime import datetime


# ── 机构自拍 OCR 信号：模板化排版检测 ──────────────────────────
TEMPLATE_PATTERNS = [
    r'\d+%\s*off',
    r'was\s*\$[\d.]+',
    r'now\s*\$[\d.]+',
    r'save\s*\$[\d.]+',
    r'limited\s*(time|offer|deal)',
    r'link\s*in\s*bio',
    r'tap\s*(to\s*)?shop',
    r'add\s*to\s*cart',
    r'free\s*shipping',
    r'use\s*code',
    r'only\s*\$[\d.]+',
    r'before\s*\$[\d.]+.*after\s*\$[\d.]+',
    r'★+|⭐+',
]

# ── 转化内容信号关键词 ──────────────────────────────────────
CONVERSION_SIGNALS = {
    "has_hook": [
        "trying", "wait", "you need", "you won't", "i can't", "what if",
        "nobody told", "honest", "watch this", "pov", "this changed",
        "ok but", "wait until", "you have to", "broma", "sorpresa",
        "no vas a creer", "mira esto",
    ],
    "has_reaction": [
        "oh my", "😂", "lol", "😱", "mind blown", "surprised", "shocked",
        "😮", "not expecting", "was not", "confused", "wait what",
        "cant believe", "no puede ser", "increíble",
    ],
    "has_value_claim": [
        "$", "dollar", "pack", "only", "cheap", "free shipping", "deal",
        "affordable", "bundle", "per pack", "packs for", "worth it",
        "barato", "oferta", "gratis",
    ],
    "has_cta": [
        "link", "cart", "shop", "grab", "order", "get yours", "tap", "click",
        "check it out", "buy", "purchase", "tiktok shop", "link in bio",
        "compra", "clic", "enlace",
    ],
    "has_social_proof": [
        "viral", "trending", "everyone", "all my", "went crazy",
        "sold out", "million", "best seller",
    ],
    "has_urgency": [
        "limited", "hurry", "last chance", "selling fast", "almost gone",
        "don't miss", "ends soon", "only left",
    ],
    "has_comparison": [
        "before", "after", "vs", "versus", "compared", "difference",
        "better than", "instead of",
    ],
    "has_personal_story": [
        "i bought", "i tried", "my experience", "i was skeptical",
        "changed my life", "game changer", "obsessed",
    ],
}


def detect_conversion_signals(texts_combined):
    combined = texts_combined.lower()
    return {key: any(s in combined for s in signals)
            for key, signals in CONVERSION_SIGNALS.items()}


def detect_agency_signals_ocr(ocr_texts):
    """从 OCR 文本中检测机构自拍视觉信号"""
    combined = " ".join(ocr_texts).lower()
    signals = {}

    template_hits = sum(1 for p in TEMPLATE_PATTERNS if re.search(p, combined, re.I))
    signals["template_overlay"] = template_hits >= 2
    signals["template_overlay_count"] = template_hits

    price_mentions = len(re.findall(r'\$[\d.]+', combined))
    signals["heavy_price_overlay"] = price_mentions >= 3

    return signals


def find_mp4s(videos_dir):
    if not os.path.isdir(videos_dir):
        return {}
    mp4_map = {}
    for fname in os.listdir(videos_dir):
        if fname.endswith(".mp4"):
            stem = os.path.splitext(fname)[0]
            mp4_map[stem] = os.path.join(videos_dir, fname)
            vid_id = stem.split("_")[-1]
            mp4_map[vid_id] = os.path.join(videos_dir, fname)
    return mp4_map


def extract_ocr_from_video(mp4_path, vid_id, frames_dir, max_frames=12):
    os.makedirs(frames_dir, exist_ok=True)
    frame_pattern = os.path.join(frames_dir, "frame_%03d.jpg")

    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", mp4_path],
            capture_output=True, text=True, timeout=10)
        duration = float(r.stdout.strip())
    except Exception:
        duration = 30.0

    interval = max(1, int(duration / max_frames))

    subprocess.run([
        "ffmpeg", "-i", mp4_path,
        "-vf", f"fps=1/{interval}",
        "-q:v", "2", "-frames:v", str(max_frames),
        frame_pattern, "-y", "-loglevel", "error"
    ], timeout=60, capture_output=True)

    try:
        from rapidocr_onnxruntime import RapidOCR
        ocr = RapidOCR()
    except ImportError:
        print("   ⚠️ RapidOCR 未安装：pip install rapidocr-onnxruntime")
        return [], False

    texts, seen = [], set()
    has_person = False
    frame_files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".jpg"))

    for fname in frame_files:
        fpath = os.path.join(frames_dir, fname)
        try:
            result, _ = ocr(fpath)
            if result:
                for item in result:
                    text = item[1].strip()
                    if len(text) >= 3 and text not in seen:
                        if not re.match(r'^[\d\s:./%-]+$', text):
                            seen.add(text)
                            texts.append(text)
        except Exception:
            continue

    return texts, has_person


def main():
    parser = argparse.ArgumentParser(description="全域爆款 — 视频帧 OCR 内容提取 + 机构信号检测")
    parser.add_argument("--dir", required=True, help="项目目录（含 analysis_data.json 和 videos/）")
    parser.add_argument("--max-videos", type=int, default=20, help="最多处理几条视频（默认20）")
    parser.add_argument("--max-frames", type=int, default=12, help="每个视频最多提取帧数（默认12）")
    args = parser.parse_args()

    project_dir = args.dir
    data_path   = os.path.join(project_dir, "analysis_data.json")
    videos_dir  = os.path.join(project_dir, "videos")
    content_dir = os.path.join(project_dir, "content_analysis")
    frames_root = os.path.join(content_dir, "frames")
    out_path    = os.path.join(content_dir, "ocr_data.json")
    os.makedirs(content_dir, exist_ok=True)

    if not os.path.exists(data_path):
        print("❌ 未找到 analysis_data.json，请先运行 analyze_csv.py")
        return

    with open(data_path, encoding="utf-8") as f:
        data = json.load(f)
    videos = data["videos"]

    mp4_map = find_mp4s(videos_dir)
    mp4_count = len(set(mp4_map.values()))
    print(f"📁 videos/ 目录中找到 {mp4_count} 个 mp4 文件")

    def priority_key(v):
        has_mp4 = v["vid_id"] in mp4_map or any(v["vid_id"] in k for k in mp4_map)
        type_priority = {"agency": 3, "small_creator_suspect": 2, "big_creator": 1, "small_creator": 0}
        return (has_mp4, type_priority.get(v.get("preliminary_type", ""), 0), v["views"])

    candidates = sorted(videos, key=priority_key, reverse=True)
    selected = []
    for v in candidates:
        vid_id = v["vid_id"]
        mp4 = mp4_map.get(vid_id) or next((p for k, p in mp4_map.items() if vid_id in k), None)
        if mp4:
            v["_mp4_path"] = mp4
            selected.append(v)
        if len(selected) >= args.max_videos:
            break

    print(f"🎬 准备处理 {len(selected)} 条视频\n")

    results = {}
    for i, v in enumerate(selected, 1):
        vid_id = v["vid_id"]
        mp4    = v.get("_mp4_path")
        label  = f"[{i}/{len(selected)}] @{v['uid']} | {v['views']//10000}万播 | {v['preliminary_type']}"

        print(f"  🔍 {label} — OCR提取中...")
        frames_dir = os.path.join(frames_root, vid_id)
        try:
            ocr_texts, _ = extract_ocr_from_video(mp4, vid_id, frames_dir, args.max_frames)
            print(f"      提取到 {len(ocr_texts)} 条文字")
        except Exception as e:
            ocr_texts = []
            print(f"      ⚠️ 失败: {e}")

        combined = v["desc"] + " " + " ".join(ocr_texts)
        conversion_signals = detect_conversion_signals(combined)
        agency_signals_ocr = detect_agency_signals_ocr(ocr_texts)

        results[vid_id] = {
            "uid":                 v["uid"],
            "creator":             v["creator"],
            "views":               v["views"],
            "revenue":             v["revenue"],
            "roi":                 v["roi"],
            "like_rate":           v["like_rate"],
            "followers":           v["followers"],
            "desc":                v["desc"],
            "url":                 v["url"],
            "pub_time":            v["pub_time"],
            "preliminary_type":    v.get("preliminary_type", ""),
            "agency_score_data":   v.get("agency_score_data", 0),
            "noise_flags":         v.get("noise_flags", []),
            "ocr_texts":           ocr_texts,
            "has_mp4":             True,
            "conversion_signals":  conversion_signals,
            "agency_signals_ocr":  agency_signals_ocr,
        }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n✅ OCR 数据已保存: {out_path}")
    print(f"下一步：运行 whisper_batch.py --dir {project_dir}")


if __name__ == "__main__":
    main()
