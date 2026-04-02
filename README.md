# Viral Video Analyzer（全域爆款视频分析）

> Classify TikTok shop/creator videos into **big creator / small creator / agency self-shot**, extract conversion scripts, traffic drivers, and Brief templates — output an **HTML report**.

**对应 Cursor Skill：** `name: viral-video-analyzer`  
接收 EchoTik / Kalodata 等导出的 CSV → 下载视频 → OCR + Whisper → **最终三分类** → HTML 报告。

## Pipeline（6 步）

```
CSV 三分类初判 → yt-dlp 下载 → OCR + Whisper → classify_final 定稿 → HTML 报告
```

## Prerequisites

```bash
brew install yt-dlp ffmpeg    # macOS
pip install -r requirements.txt
```

## Quick start

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPO.git
cd YOUR_REPO
mkdir -p ~/Desktop/my-analysis/videos
# 将 CSV 放入 ~/Desktop/my-analysis/
```

**1. 解析 CSV**

```bash
python3 scripts/analyze_csv.py \
  --csv ~/Desktop/my-analysis/your-data.csv \
  --out ~/Desktop/my-analysis \
  --sku "keyword"    # 可选
```

**2. 下载视频**

```bash
yt-dlp --batch-file ~/Desktop/my-analysis/url_list.txt \
  -o "~/Desktop/my-analysis/videos/%(id)s.%(ext)s" \
  --max-downloads 50 --ignore-errors --sleep-interval 3
# TikTok 失败率高时可加: --cookies-from-browser safari
```

**3. OCR**

```bash
python3 scripts/content_extract.py --dir ~/Desktop/my-analysis
```

**4. Whisper 转录**

```bash
python3 scripts/whisper_batch.py --dir ~/Desktop/my-analysis --max-videos 20
```

**5. 最终分类（机构自拍 / 大达人 / 小达人）**

```bash
python3 scripts/classify_final.py --dir ~/Desktop/my-analysis
```

**6. 生成报告**

```bash
python3 scripts/build_report.py --dir ~/Desktop/my-analysis
open ~/Desktop/my-analysis/report.html
```

## 三类视频

| 类型 | 判定要点 |
|------|----------|
| 大达人 | 粉丝 ≥ 2 万，非机构自拍 |
| 小达人 | 粉丝 < 2 万，非机构自拍 |
| 机构自拍 | 多信号评分（CSV + OCR + Whisper），详见 `SKILL.md` |

## 文档

- **[SKILL.md](./SKILL.md)** — 完整说明（CSV 列、输出目录、机构识别策略、数据清洗规则）
- 安装为 Cursor Skill：将本仓库（或其中 `SKILL.md` + `scripts/`）放到 `~/.cursor/skills/viral-video-analyzer/`

## License

MIT
