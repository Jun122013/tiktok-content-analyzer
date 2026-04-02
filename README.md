# TikTok Content Analyzer

> Batch-analyze TikTok creator videos to extract viral content patterns, conversion scripts, and reusable Brief templates.

**TikTok 达人内容智能分析系统** — 接收第三方数据平台（EchoTik / Kalodata 等）导出的视频 CSV，批量下载并分析视频内容，输出包含 **数据四象限分类 + OCR 画面文字 + 语音转录 + 爆款模板** 的 HTML 报告。

## Pipeline

```
CSV 解析 → yt-dlp 批量下载 → OCR 帧提取 → Whisper 语音转录 → HTML 报告
```

## Prerequisites

```bash
brew install yt-dlp ffmpeg          # macOS; Linux 用 apt/yum
pip install rapidocr-onnxruntime openai-whisper
```

## Quick Start

```bash
git clone https://github.com/YOUR_USERNAME/tiktok-content-analyzer.git
cd tiktok-content-analyzer
mkdir -p ~/Desktop/my-analysis/videos
# Put your CSV file in ~/Desktop/my-analysis/
```

### Step 1: Parse CSV

```bash
python3 scripts/analyze_csv.py \
  --csv ~/Desktop/my-analysis/your-data.csv \
  --out ~/Desktop/my-analysis \
  --sku "keyword"           # optional: filter by SKU keyword
  --cutoff 2025-11-01       # optional: split by influencer marketing date
```

Output: `url_list.txt` + `analysis_data.json`

### Step 2: Download Videos

```bash
yt-dlp --batch-file ~/Desktop/my-analysis/url_list.txt \
  -o "~/Desktop/my-analysis/videos/%(id)s.%(ext)s" \
  --max-downloads 50 \
  --ignore-errors \
  --sleep-interval 3
```

> TikTok has anti-scraping measures. Add `--cookies-from-browser safari` to improve success rate.

### Step 3: OCR + Speech-to-Text

```bash
# OCR (extract on-screen text from video frames)
python3 scripts/content_extract.py \
  --dir ~/Desktop/my-analysis

# Whisper ASR (speech-to-text transcription)
python3 scripts/whisper_batch.py \
  --dir ~/Desktop/my-analysis \
  --max-videos 10
```

### Step 4: Generate Report

```bash
python3 scripts/build_report.py \
  --dir ~/Desktop/my-analysis
open ~/Desktop/my-analysis/report.html
```

## CSV Format (EchoTik Standard Export)

EchoTik exports have 2 header rows (row 1: "导出自EchoTik", row 2: field names). The script handles this automatically.

| Column | Field | Description |
|--------|-------|-------------|
| 0 | 视频描述 | Caption + hashtags |
| 1 | 视频链接 | `https://www.tiktok.com/...` |
| 2 | 达人昵称 | Creator display name |
| 3 | 达人ID | `@uid` |
| 4 | 粉丝数 | Follower count |
| 5 | 播放量 | View count |
| 6 | 点赞数 | Like count |
| 7 | 评论数 | Comment count |
| 8 | 分享数 | Share count |
| 9 | 赞播比 | Like-to-view ratio, e.g. "1.2%" |
| 10 | 销量 | Sales volume |
| 11 | 销售额($) | Revenue in USD |
| 12 | 发布时间 | `YYYY-MM-DD HH:MM:SS` |

**Other platforms:** If your CSV has different column order, update the `COL_MAP` dict in `scripts/analyze_csv.py`.

## Output Structure

```
my-analysis/
├── url_list.txt              # yt-dlp batch download input
├── analysis_data.json        # Full video data with quadrant classification
├── videos/                   # Downloaded mp4 files
├── content_analysis/
│   ├── ocr_data.json         # OCR-extracted text + content structure tags
│   └── whisper_transcripts.json  # Whisper speech-to-text results
└── report.html               # Final HTML report (open in browser)
```

## Data Quadrant System

| Quadrant | Condition | Meaning |
|----------|-----------|---------|
| Q1 Viral Hit | Views ≥ 100K AND (like rate ≥ 1% OR RPM ≥ $20) | High traffic + high engagement — study these |
| Q2 Traffic Only | Views ≥ 100K AND weak content signals | Entertaining but no purchase intent activated |
| Q3 Good Content | Strong signals AND views < 100K | Algorithm didn't push — but content template is reusable |
| Q4 Low-Low | Views < 100K AND weak signals | Analyze failure reasons |

**Suspicious data handling:** Views > 500K with revenue $0–$100 → revenue set to zero.

## Content Structure Tags

Auto-detected from video captions + OCR + Whisper transcription:

| Tag | Trigger Examples |
|-----|-----------------|
| Hook Opening | "wait", "you won't", "i can't", "pov" |
| Reaction/Surprise | "oh my", "shocked", "not expecting" |
| Halal Positioning | "halal", "حلال" |
| Gift Scenario | "gift", "valentine", "easter", "stocking" |
| Family/Kids | "kid", "mom", "daughter", "family" |
| Price/Value | "$", "pack", "deal", "affordable" |
| CTA | "link", "cart", "shop", "tap", "get yours" |
| Social Proof | "viral", "trending", "sold out", "everyone" |

## License

MIT
