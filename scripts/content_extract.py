#!/usr/bin/env python3
"""
TikTok 达人内容智能分析系统 — 第3步：视频帧 OCR 内容提取
读取 analysis_data.json，对已下载的 mp4 进行帧提取 + RapidOCR 文字识别，推断内容结构标签。
用法: python3 content_extract.py --dir /path/to/project [--max-videos 15] [--max-frames 12]
"""
import argparse, json, os, re, subprocess
from datetime import datetime

# ── 内容结构信号关键词 ──────────────────────────────────────
SIGNALS = {
    "has_hook":         ["trying","wait","you need","you won't","i can't","what if",
                         "nobody told","honest","watch this","pov","this changed",
                         "ok but","wait until","you have to","broma","sorpresa"],
    "has_reaction":     ["oh my","😂","lol","😱","mind blown","surprised","shocked",
                         "😮","not expecting","was not","confused","wait what","cant believe"],
    "has_halal":        ["halal","حلال","هلال","halalcertified","halalfood"],
    "has_gift_scene":   ["gift","valentine","easter","christmas","stocking","present",
                         "birthday","anniversary","mother's day","father's day"],
    "has_kids_family":  ["kid","child","baby","mom","daughter","son","grandson","family",
                         "toddler","niño","hijo","mama"],
    "has_value_claim":  ["$","dollar","pack","only","cheap","free shipping","deal",
                         "affordable","bundle","per pack","packs for","worth it"],
    "has_cta":          ["link","cart","shop","grab","order","get yours","tap","click",
                         "check it out","buy","purchase","tiktok shop","link in bio"],
    "has_social_proof": ["halal certified","viral","trending","everyone","all my",
                         "went crazy","sold out","muslim","arab","k-pop","kpop"],
    "has_music_feature":["music","sound","hear","bone conduction","audio","melody","play"],
    "has_kpop":         ["kpop","k-pop","bts","blackpink","twice","stray kids","aespa"],
}


def infer_content_structure(texts_combined):
    combined = texts_combined.lower()
    return {key: any(s in combined for s in signals)
            for key, signals in SIGNALS.items()}


def find_mp4s(videos_dir):
    if not os.path.isdir(videos_dir):
        return {}
    mp4_map = {}
    for fname in os.listdir(videos_dir):
        if fname.endswith(".mp4"):
            vid_id = os.path.splitext(fname)[0].split("_")[-1]
            mp4_map[vid_id] = os.path.join(videos_dir, fname)
            # also map by full stem for files named directly as vid_id.mp4
            stem = os.path.splitext(fname)[0]
            mp4_map[stem] = os.path.join(videos_dir, fname)
    return mp4_map


def extract_ocr_from_video(mp4_path, vid_id, frames_dir, max_frames=12):
    os.makedirs(frames_dir, exist_ok=True)
    frame_pattern = os.path.join(frames_dir, "frame_%03d.jpg")

    # 获取视频时长
    try:
        r = subprocess.run(
            ["ffprobe","-v","error","-show_entries","format=duration",
             "-of","default=noprint_wrappers=1:nokey=1", mp4_path],
            capture_output=True, text=True, timeout=10)
        duration = float(r.stdout.strip())
    except:
        duration = 30.0

    interval = max(1, int(duration / max_frames))

    subprocess.run([
        "ffmpeg","-i", mp4_path,
        "-vf", f"fps=1/{interval}",
        "-q:v","2","-frames:v", str(max_frames),
        frame_pattern, "-y","-loglevel","error"
    ], timeout=30, capture_output=True)

    try:
        from rapidocr_onnxruntime import RapidOCR
        ocr = RapidOCR()
    except ImportError:
        print("   ⚠️ RapidOCR 未安装：pip install rapidocr-onnxruntime")
        return []

    texts, seen = [], set()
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
        except:
            continue
    return texts


def main():
    parser = argparse.ArgumentParser(description="视频帧 OCR 内容提取")
    parser.add_argument("--dir",         required=True, help="项目目录（含 analysis_data.json 和 videos/）")
    parser.add_argument("--max-videos",  type=int, default=15, help="最多处理几条视频（默认15）")
    parser.add_argument("--max-frames",  type=int, default=12, help="每个视频最多提取帧数（默认12）")
    args = parser.parse_args()

    project_dir  = args.dir
    data_path    = os.path.join(project_dir, "analysis_data.json")
    videos_dir   = os.path.join(project_dir, "videos")
    content_dir  = os.path.join(project_dir, "content_analysis")
    frames_root  = os.path.join(content_dir, "frames")
    out_path     = os.path.join(content_dir, "ocr_data.json")
    os.makedirs(content_dir, exist_ok=True)

    if not os.path.exists(data_path):
        print(f"❌ 未找到 analysis_data.json，请先运行 analyze_csv.py")
        return

    with open(data_path, encoding="utf-8") as f:
        data = json.load(f)
    videos = data["videos"]

    # 找到已下载的 mp4
    mp4_map = find_mp4s(videos_dir)
    print(f"📁 videos/ 目录中找到 {len(set(mp4_map.values()))} 个 mp4 文件")

    # 优先选 Q1/Q3（高价值），按播放量排序，最多 max-videos 条
    def priority_key(v):
        q_score = {"Q1": 3, "Q3": 2, "Q2": 1, "Q4": 0}
        has_mp4 = v["vid_id"] in mp4_map or any(v["vid_id"] in k for k in mp4_map)
        return (has_mp4, q_score.get(v.get("quadrant","Q4"), 0), v["views"])

    candidates = sorted(videos, key=priority_key, reverse=True)[:args.max_videos * 2]
    selected = []
    for v in candidates:
        vid_id = v["vid_id"]
        mp4 = mp4_map.get(vid_id) or next((p for k, p in mp4_map.items() if vid_id in k), None)
        if mp4 or len(selected) < args.max_videos // 2:
            v["_mp4_path"] = mp4
            selected.append(v)
        if len(selected) >= args.max_videos:
            break

    print(f"🎬 准备处理 {len(selected)} 条视频（其中有 mp4：{sum(1 for v in selected if v.get('_mp4_path'))} 条）")

    results = {}
    for i, v in enumerate(selected, 1):
        vid_id  = v["vid_id"]
        mp4     = v.get("_mp4_path")
        label   = f"[{i}/{len(selected)}] @{v['uid']} | {v['views']//10000}万播 | {v.get('quadrant','?')}"

        if mp4:
            print(f"  🔍 {label} — OCR提取中...")
            frames_dir = os.path.join(frames_root, vid_id)
            try:
                ocr_texts = extract_ocr_from_video(mp4, vid_id, frames_dir, args.max_frames)
                print(f"      提取到 {len(ocr_texts)} 条文字")
            except Exception as e:
                ocr_texts = []
                print(f"      ⚠️ 失败: {e}")
        else:
            ocr_texts = []
            print(f"  ⏭️  {label} — 无 mp4，仅用描述分析")

        combined = v["desc"] + " " + " ".join(ocr_texts)
        structure = infer_content_structure(combined)

        results[vid_id] = {
            "uid":          v["uid"],
            "creator":      v["creator"],
            "views":        v["views"],
            "revenue":      v["revenue"],
            "roi":          v["roi"],
            "like_rate":    v["like_rate"],
            "quadrant":     v.get("quadrant", ""),
            "content_type": v.get("content_type", ""),
            "desc":         v["desc"],
            "url":          v["url"],
            "pub_time":     v["pub_time"],
            "followers":    v["followers"],
            "data_suspect": v["data_suspect"],
            "ocr_texts":    ocr_texts,
            "has_mp4":      bool(mp4),
            "structure":    structure,
        }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n✅ OCR 数据已保存: {out_path}")
    print(f"下一步：运行 whisper_batch.py --dir {project_dir}")


if __name__ == "__main__":
    main()
