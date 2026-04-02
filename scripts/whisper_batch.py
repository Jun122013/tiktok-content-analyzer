#!/usr/bin/env python3
"""
全域爆款视频分析系统 — 第4步：Whisper 语音转录 + AI语音检测 + 话术结构提取
读取 content_analysis/ocr_data.json，对有 mp4 的视频进行语音转文字并分析话术结构。
用法: python3 whisper_batch.py --dir /path/to/project [--max-videos 20] [--model base]
"""
import argparse, json, os, re
from statistics import variance as stat_variance

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large"]


def find_mp4(videos_dir, vid_id):
    if not os.path.isdir(videos_dir):
        return None
    for fname in os.listdir(videos_dir):
        if vid_id in fname and fname.endswith(".mp4"):
            return os.path.join(videos_dir, fname)
    return None


def analyze_speech_pattern(segments):
    """分析语音是否为 AI/TTS 合成"""
    if not segments or len(segments) < 2:
        if not segments:
            return {"is_likely_tts": False, "speech_type": "no_speech", "gap_variance": None}
        return {"is_likely_tts": False, "speech_type": "natural", "gap_variance": None}

    gaps = []
    for i in range(len(segments) - 1):
        gap = segments[i + 1]["start"] - segments[i]["end"]
        if gap > 0:
            gaps.append(gap)

    if len(gaps) < 2:
        return {"is_likely_tts": False, "speech_type": "natural", "gap_variance": None}

    try:
        gv = stat_variance(gaps)
    except Exception:
        gv = 999

    seg_durations = [s["end"] - s["start"] for s in segments]
    try:
        dur_var = stat_variance(seg_durations) if len(seg_durations) >= 2 else 999
    except Exception:
        dur_var = 999

    is_likely_tts = gv < 0.08 and dur_var < 0.5 and len(segments) >= 4

    return {
        "is_likely_tts": is_likely_tts,
        "speech_type": "tts" if is_likely_tts else "natural",
        "gap_variance": round(gv, 4),
        "duration_variance": round(dur_var, 4),
    }


def extract_speech_structure(text, segments):
    """从转录文本中提取 Hook / Body / CTA 话术结构"""
    if not segments:
        return {"hook": "", "body": text, "cta": "", "total_duration": 0}

    total_duration = segments[-1]["end"]
    hook_boundary = min(3.0, total_duration * 0.15)
    cta_boundary = max(total_duration - 3.0, total_duration * 0.85)

    hook_segs = [s for s in segments if s["start"] < hook_boundary]
    cta_segs = [s for s in segments if s["start"] >= cta_boundary]
    body_segs = [s for s in segments if hook_boundary <= s["start"] < cta_boundary]

    hook_text = " ".join(s["text"] for s in hook_segs).strip()
    body_text = " ".join(s["text"] for s in body_segs).strip()
    cta_text = " ".join(s["text"] for s in cta_segs).strip()

    return {
        "hook": hook_text,
        "body": body_text,
        "cta": cta_text,
        "total_duration": round(total_duration, 1),
    }


def detect_scripted_pitch(text, segments):
    """检测是否为高度结构化的卖点罗列式话术"""
    if not text:
        return False

    lower = text.lower()
    pitch_indicators = [
        r'number\s*(one|two|three|\d)',
        r'first[ly]*[\s,].*second[ly]*[\s,]',
        r'feature\s*\d',
        r'benefit\s*\d',
        r'reason\s*(one|two|three|\d)',
        r'primero.*segundo',
        r'número\s*(uno|dos|tres|\d)',
    ]
    list_hits = sum(1 for p in pitch_indicators if re.search(p, lower))

    selling_keywords = [
        "waterproof", "lightweight", "portable", "rechargeable",
        "long lasting", "easy to use", "comfortable", "adjustable",
        "durable", "premium", "high quality",
    ]
    kw_hits = sum(1 for k in selling_keywords if k in lower)

    return list_hits >= 1 or kw_hits >= 3


def main():
    parser = argparse.ArgumentParser(description="全域爆款 — Whisper 批量语音转录 + 话术分析")
    parser.add_argument("--dir", required=True, help="项目目录")
    parser.add_argument("--max-videos", type=int, default=20, help="最多转录几条（默认20）")
    parser.add_argument("--model", default="base", choices=WHISPER_MODELS,
                        help="Whisper 模型大小（默认 base；西班牙语多建议 small）")
    args = parser.parse_args()

    project_dir = args.dir
    ocr_path    = os.path.join(project_dir, "content_analysis", "ocr_data.json")
    data_path   = os.path.join(project_dir, "analysis_data.json")
    videos_dir  = os.path.join(project_dir, "videos")
    out_path    = os.path.join(project_dir, "content_analysis", "whisper_transcripts.json")

    if os.path.exists(ocr_path):
        with open(ocr_path, encoding="utf-8") as f:
            candidates = json.load(f)
    elif os.path.exists(data_path):
        with open(data_path, encoding="utf-8") as f:
            data = json.load(f)
        videos_raw = sorted(data["videos"], key=lambda x: x["views"], reverse=True)
        candidates = {
            v["vid_id"]: {"uid": v["uid"], "desc": v["desc"][:60],
                          "views": v["views"], "has_mp4": True,
                          "preliminary_type": v.get("preliminary_type", "")}
            for v in videos_raw[:args.max_videos * 2]
        }
    else:
        print("❌ 未找到 ocr_data.json 或 analysis_data.json")
        return

    to_process = []
    for vid_id, info in candidates.items():
        mp4 = find_mp4(videos_dir, vid_id)
        if mp4:
            to_process.append((vid_id, info, mp4))
    to_process.sort(key=lambda x: x[1].get("views", 0), reverse=True)
    to_process = to_process[:args.max_videos]

    if not to_process:
        print(f"⚠️ videos/ 目录中未找到可处理的 mp4 文件（路径：{videos_dir}）")
        return

    try:
        import whisper
    except ImportError:
        print("❌ Whisper 未安装：pip install openai-whisper")
        return

    print(f"🔊 加载 Whisper {args.model} 模型...")
    model = whisper.load_model(args.model)
    print(f"✅ 模型加载完成，准备转录 {len(to_process)} 条视频\n")

    results = {}
    for i, (vid_id, info, mp4) in enumerate(to_process, 1):
        ptype = info.get("preliminary_type", "?")
        label = f"@{info.get('uid', vid_id)} | {info.get('views', 0)//10000}万播 | {ptype}"
        print(f"🎤 [{i}/{len(to_process)}] {label}...")

        try:
            r = model.transcribe(mp4, language=None, verbose=False)
            text = r["text"].strip()
            lang = r["language"]
            segs = [{"start": round(s["start"], 1),
                     "end":   round(s["end"], 1),
                     "text":  s["text"].strip()}
                    for s in r["segments"]]

            speech_pattern = analyze_speech_pattern(segs)
            speech_structure = extract_speech_structure(text, segs)
            is_scripted = detect_scripted_pitch(text, segs)

            print(f"   语言:{lang} | 字数:{len(text)} | "
                  f"TTS:{speech_pattern['speech_type']} | 结构化:{is_scripted}")
            print(f"   Hook: {speech_structure['hook'][:80]}")
            if speech_structure['cta']:
                print(f"   CTA:  {speech_structure['cta'][:80]}")

            results[vid_id] = {
                "uid":              info.get("uid", ""),
                "views":            info.get("views", 0),
                "language":         lang,
                "text":             text,
                "segments":         segs,
                "speech_pattern":   speech_pattern,
                "speech_structure": speech_structure,
                "is_scripted":      is_scripted,
                "found":            True,
            }
        except Exception as e:
            print(f"   ❌ 失败: {e}")
            results[vid_id] = {
                "uid":   info.get("uid", ""),
                "views": info.get("views", 0),
                "error": str(e),
                "text":  "",
                "found": False,
            }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 转录完成，已保存: {out_path}")
    print(f"下一步：运行 classify_final.py --dir {project_dir}")


if __name__ == "__main__":
    main()
