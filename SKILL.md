---
name: viral-video-analyzer
description: 全域爆款视频分析系统。接收第三方平台（EchoTik/Kalodata等）CSV，将视频按生产者分为大达人/小达人/机构自拍三类，提取转化话术、流量驱动要素、Brief模板，输出 HTML 报告。Use when the user mentions TikTok内容分析, 达人分析, 爆款分析, 竞品分析, 机构自拍, 全域分析, EchoTik CSV, 新品选达人, 达人视频分析, 自拍视频分析.
---

> **本仓库：** 在克隆后的仓库**根目录**执行下方命令（`scripts/` 相对根目录）。若作为 Cursor Skill 安装在 `~/.cursor/skills/viral-video-analyzer/`，把 `python3 scripts/` 换成该目录下的绝对路径即可。

# 全域爆款视频分析系统

## 功能
接收第三方数据平台（EchoTik / Kalodata 等）导出的视频 CSV，批量下载并分析视频内容，按生产者类型（大达人 / 小达人 / 机构自拍）分类，输出一份包含**转化要素提取 + 话术结构 + Brief还原 + 流量驱动分析**的 HTML 报告。

### 三类视频定义
| 类型 | 判定 | 说明 |
|------|------|------|
| 大达人视频 | 粉丝 ≥ 2万，非机构自拍 | 付基础费 + 佣金合作，有详细 brief 但达人参考有限 |
| 小达人视频 | 粉丝 < 2万，非机构自拍 | 纯佣金/寄样合作，brief 简短 |
| 机构自拍视频 | 多信号综合判定（见下方） | 中国机构通过混剪/AI生成批量生产，直接呈现卖点和高转化情节 |

### 分析目标
- **大达人**：什么内容/话术/推荐逻辑最能促成转化？视频的哪个内容带来更多流量？
- **小达人**：同上 + 识别低成本可复制的爆款模式
- **机构自拍**：拍摄结构模板 + Brief还原 + 转化话术提取

## 前置依赖（首次使用检查）

```bash
which yt-dlp ffmpeg python3
pip show rapidocr-onnxruntime openai-whisper
```

缺什么装什么：
```bash
brew install yt-dlp ffmpeg
pip install rapidocr-onnxruntime openai-whisper
```

---

## 快速开始（6 步）

### 第 1 步：建立项目目录，放入 CSV

```bash
mkdir -p ~/Desktop/my-analysis/videos
# 把导出的 CSV 放进目录
```

### 第 2 步：解析 CSV，三分类初判

```bash
python3 scripts/analyze_csv.py \
  --csv ~/Desktop/my-analysis/your-data.csv \
  --out ~/Desktop/my-analysis \
  [--sku "关键词"]          # 可选：只分析含此关键词的视频
```

输出：`url_list.txt`（给 yt-dlp 用）、`analysis_data.json`（含三分类初判结果）

### 第 3 步：用 yt-dlp 批量下载视频

```bash
yt-dlp --batch-file ~/Desktop/my-analysis/url_list.txt \
  -o "~/Desktop/my-analysis/videos/%(id)s.%(ext)s" \
  --max-downloads 50 \
  --ignore-errors \
  --sleep-interval 3
```

> ⚠️ TikTok 有反爬，加 `--cookies-from-browser safari` 可提高成功率

### 第 4 步：OCR 帧提取 + 语音转录

```bash
# OCR（提取视频画面文字 + 机构信号检测）
python3 scripts/content_extract.py \
  --dir ~/Desktop/my-analysis

# Whisper ASR（语音转文字 + AI语音检测 + 话术结构提取）
python3 scripts/whisper_batch.py \
  --dir ~/Desktop/my-analysis \
  --max-videos 20
```

### 第 5 步：最终分类确认

```bash
python3 scripts/classify_final.py \
  --dir ~/Desktop/my-analysis
```

叠加 OCR + Whisper 信号，确认机构自拍视频，不确定的归入小达人并标记"疑似机构"。

### 第 6 步：生成 HTML 报告

```bash
python3 scripts/build_report.py \
  --dir ~/Desktop/my-analysis
open ~/Desktop/my-analysis/report.html
```

---

## 输入 CSV 格式（EchoTik 标准导出）

EchoTik 导出的 CSV 有 2 行表头（第1行"导出自EchoTik"，第2行字段名），脚本自动跳过。

| 列索引 | 字段 | 说明 |
|--------|------|------|
| 0 | 视频描述 | 文案+hashtag |
| 1 | 视频链接 | https://www.tiktok.com/... |
| 2 | 达人昵称 | |
| 3 | 达人ID | @uid |
| 4 | 粉丝数 | |
| 5 | 播放量 | |
| 6 | 点赞数 | |
| 7 | 评论数 | |
| 8 | 分享数 | |
| 9 | 赞播比 | 如 "1.2%" |
| 10 | 销量 | |
| 11 | 销售额($) | |
| 12 | 发布时间 | YYYY-MM-DD HH:MM:SS |

**其他平台 CSV：** 如果列顺序不同，在运行 `analyze_csv.py` 前告诉 Agent 各字段对应的列号，Agent 会修改脚本中的 `COL_MAP`。

---

## 输出目录结构

```
my-analysis/
├── url_list.txt                # yt-dlp 批量下载输入
├── analysis_data.json          # 全量视频数据（含三分类初判）
├── final_classified.json       # 最终分类结果（叠加内容信号）
├── videos/                     # 下载的 mp4 文件
├── content_analysis/
│   ├── ocr_data.json           # OCR 提取的视频文字 + 机构信号
│   └── whisper_transcripts.json # Whisper 转录 + 话术结构
└── report.html                 # 最终 HTML 报告（浏览器打开）
```

---

## 机构自拍视频识别策略

采用多信号评分制，分两轮判定。机构视频语言也是英语/西班牙语，不以语言为区分依据。

### 第一轮信号（CSV 数据层面）
| 信号 | 分值 | 说明 |
|------|------|------|
| 同账号发≥5条带货视频 | 3 | 真人达人很少短期内高频发品 |
| 同账号发≥3条带货视频 | 1 | 轻度可疑 |
| UID含机构常用词 | 1 | shop/deal/finds/review/haul/best 等 |
| 粉丝<5000且有≥3条视频 | 2 | 机构批量养号特征 |
| 同账号推多个不同SKU | 2 | 真达人通常只推自己喜欢的品 |

### 第二轮信号（OCR + Whisper 内容层面）
| 信号 | 分值 | 说明 |
|------|------|------|
| 画面有模板化排版 | 2 | 固定位置的价格标、折扣文字、箭头指引 |
| AI/TTS合成语音 | 3 | 停顿方差极小、无自然语气词 |
| 无语音（纯BGM） | 1 | 混剪视频常见特征 |
| 话术高度结构化 | 2 | 卖点罗列式，非自然对话 |

### 判定阈值
- 总分 ≥ 6 → 直接归类为**机构自拍**
- 总分 3–5 → 归类为**小达人**，标记 `suspected_agency: true`
- 总分 < 3 → 正常按粉丝数分类

**原则：宁可漏判也不误判**——不确定时按小达人分析，附加"疑似机构"标签。

---

## 数据噪声去除规则

| 条件 | 处理 |
|------|------|
| 播放 > 50万 且 销售额 $0–$100 | 销售额归零 |
| 销量 > 0 但 销售额 = 0（或反之） | 标记数据缺失 |
| 赞播比 > 15% | 标记数据异常 |
| 播放 < 1000 但 销售额 > $500 | 标记极端异常 |

---

## 常见问题

**yt-dlp 下载失败率高：**
```bash
yt-dlp --cookies-from-browser safari --sleep-interval 5 --max-retries 3 ...
```

**OCR 识别不到文字：** 可能是视频分辨率低或文字太小。尝试增加 `--max-frames 20`。

**Whisper 速度慢：** 把 `base` 模型换成 `tiny`（更快但准确率低）。西班牙语视频建议用 `small` 模型。

**CSV 是其他平台格式：** 告诉 Agent 你的 CSV 列顺序，Agent 会更新 `analyze_csv.py` 中的 `COL_MAP` 常量。
