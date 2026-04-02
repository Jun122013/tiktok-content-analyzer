#!/usr/bin/env python3
"""
TikTok 达人内容智能分析系统 — 第4步：Whisper 语音转录
读取 content_analysis/ocr_data.json，对有 mp4 的视频进行语音转文字。
用法: python3 whisper_batch.py --dir /path/to/project [--max-videos 10] [--model base]
"""
import argparse, json, os

WHISPER_MODELS = ["tiny", "base", "small", "medium", "large"]


def find_mp4(videos_dir, vid_id):
    if not os.path.isdir(videos_dir):
        return None
    for fname in os.listdir(videos_dir):
        if vid_id in fname and fname.endswith(".mp4"):
            return os.path.join(videos_dir, fname)
    return None


def main():
    parser = argparse.ArgumentParser(description="Whisper 批量语音转录")
    parser.add_argument("--dir",        required=True, help="项目目录")
    parser.add_argument("--max-videos", type=int, default=10, help="最多转录几条（默认10）")
    parser.add_argument("--model",      default="base", choices=WHISPER_MODELS,
                        help="Whisper 模型大小（默认 base；tiny 最快，large 最准）")
    args = parser.parse_args()

    project_dir = args.dir
    ocr_path    = os.path.join(project_dir, "content_analysis", "ocr_data.json")
    videos_dir  = os.path.join(project_dir, "videos")
    out_path    = os.path.join(project_dir, "content_analysis", "whisper_transcripts.json")

    if not os.path.exists(ocr_path):
        # 如果 OCR 步骤还没跑，直接从 analysis_data.json 取 top 视频
        data_path = os.path.join(project_dir, "analysis_data.json")
        if not os.path.exists(data_path):
            print("❌ 未找到 ocr_data.json 或 analysis_data.json，请先运行 analyze_csv.py 和 content_extract.py")
            return
        with open(data_path, encoding="utf-8") as f:
            data = json.load(f)
        videos_raw = sorted(data["videos"], key=lambda x: x["views"], reverse=True)
        candidates = {v["vid_id"]: {"uid": v["uid"], "desc": v["desc"][:60],
                                     "views": v["views"], "has_mp4": True}
                      for v in videos_raw[:args.max_videos * 2]}
    else:
        with open(ocr_path, encoding="utf-8") as f:
            candidates = json.load(f)

    # 只处理有 mp4 的，按播放量排序，取 top max_videos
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
        label = f"@{info.get('uid', vid_id)} | {info.get('views', 0)//10000}万播"
        print(f"🎤 [{i}/{len(to_process)}] {label}...")
        try:
            r = model.transcribe(mp4, language=None, verbose=False)
            text = r["text"].strip()
            lang = r["language"]
            segs = [{"start": round(s["start"], 1),
                     "end":   round(s["end"],   1),
                     "text":  s["text"].strip()}
                    for s in r["segments"]]
            print(f"   语言:{lang} | 字数:{len(text)} | 片段:{len(segs)}")
            print(f"   预览: {text[:120]}")
            results[vid_id] = {
                "uid":      info.get("uid", ""),
                "views":    info.get("views", 0),
                "language": lang,
                "text":     text,
                "segments": segs,
                "found":    True,
            }
        except Exception as e:
            print(f"   ❌ 失败: {e}")
            results[vid_id] = {
                "uid":   info.get("uid", ""),
                "views": info.get("views", 0),
                "error": str(e),
                "text":  "",
                "found": True,
            }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 转录完成，已保存: {out_path}")
    print(f"下一步：运行 build_report.py --dir {project_dir}")


if __name__ == "__main__":
    main()
