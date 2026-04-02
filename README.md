# Viral Video Analyzer

**把 TikTok 竞品与达人带货视频，从「一条条人肉看」变成可检索、可对比、可落地的内容洞察。**

接新品或做竞品摸底时，团队往往靠人工逐条看视频做分析——慢、不可复用、也难沉淀成 Brief。本项目是一条 **多模态内容分析流水线**：读入第三方导出的视频数据表 → 批量拉取原片 → **画面 OCR + 语音 Whisper** → 多信号评分与分组 → 输出 **HTML 可视化报告**，把「这条视频在说什么、怎么促转化、爆款要素在哪」结构化呈现出来，便于直接产出 **达人合作 Brief** 和 **内容与达人匹配策略**。

对应 Cursor Skill：`name: viral-video-analyzer`  
数据来源示例：EchoTik、Kalodata 等平台的 CSV 导出。

---

## 解决什么问题

| 之前 | 之后 |
|------|------|
| 人工逐条看视频做竞品/达人内容摸底 | 批量解析 + 多模态提取，**内容分析效率可提升约 90%**（相对纯人工逐条观看） |
| 印象流、难对齐 | 统一报告：转化话术、流量/内容信号、可复用的内容模板线索 |
| Brief 靠脑补 | 按不同发布者类型拆解话术与爆款要素，**输出可执行的 Brief 与匹配策略** |

---

## 流水线在做什么（技术步骤）

```
平台 CSV 解析 → 视频批量下载 → OCR（画面文字）+ Whisper（口播）
    → 多模态信号融合与评分 → HTML 报告
```

实现上会用 **发布者侧分组**（大达人 / 小达人 / 机构自拍等）区分「真人创作表达」与「批量混剪/机构成片」，让**话术拆解与爆款要素提取**更干净——分组是手段，**内容洞察与 Brief 产出**才是目的。细则见 [SKILL.md](./SKILL.md)。

---

## 环境依赖

```bash
brew install yt-dlp ffmpeg    # macOS
pip install -r requirements.txt
```

---

## 快速运行

```bash
git clone https://github.com/YOUR_USERNAME/YOUR_REPO.git
cd YOUR_REPO
mkdir -p ~/Desktop/my-analysis/videos
# 将 CSV 放入 ~/Desktop/my-analysis/
```

1. **解析 CSV**

```bash
python3 scripts/analyze_csv.py \
  --csv ~/Desktop/my-analysis/your-data.csv \
  --out ~/Desktop/my-analysis \
  --sku "keyword"    # 可选
```

2. **下载视频**

```bash
yt-dlp --batch-file ~/Desktop/my-analysis/url_list.txt \
  -o "~/Desktop/my-analysis/videos/%(id)s.%(ext)s" \
  --max-downloads 50 --ignore-errors --sleep-interval 3
# TikTok 易失败时可加: --cookies-from-browser safari
```

3. **OCR（画面文字）**

```bash
python3 scripts/content_extract.py --dir ~/Desktop/my-analysis
```

4. **Whisper（语音转写）**

```bash
python3 scripts/whisper_batch.py --dir ~/Desktop/my-analysis --max-videos 20
```

5. **融合多模态信号并定稿分组**

```bash
python3 scripts/classify_final.py --dir ~/Desktop/my-analysis
```

6. **生成报告**

```bash
python3 scripts/build_report.py --dir ~/Desktop/my-analysis
open ~/Desktop/my-analysis/report.html
```

---

## 文档与 Cursor 安装

- **[SKILL.md](./SKILL.md)** — CSV 列说明、输出目录、数据清洗与机构识别等完整说明  
- 作为 Cursor Skill 使用：将本仓库（或 `SKILL.md` + `scripts/`）放到 `~/.cursor/skills/viral-video-analyzer/`

## License

MIT
