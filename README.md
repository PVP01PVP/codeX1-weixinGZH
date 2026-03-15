# 微信公众号关键词采集工具

这个项目提供一个命令行工具：输入**关键词**和**时间范围（最近 N 天）**，即可批量采集微信文章并导出为表格。

> 说明：由于微信平台存在反爬机制，`阅读量/点赞量` 字段会尽力获取，部分文章可能为空。

## 功能

- 按关键词搜索微信文章（基于搜狗微信索引）
- 按“最近 N 天”过滤发布时间
- 采集字段：
  - 标题
  - 链接
  - 阅读量（尽力获取）
  - 点赞量（尽力获取）
  - 发布时间
- 导出 CSV + XLSX 两种表格

## 安装

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 使用

```bash
python wechat_collector.py "AI" --days 7
```

常用参数：

- `--days`：最近多少天（默认 7）
- `--max-pages`：最多抓取搜索页数（默认 20）
- `--sleep`：请求间隔秒数，避免频率过高（默认 0.8）
- `--out-csv`：CSV 输出路径（默认 `wechat_articles.csv`）
- `--out-xlsx`：XLSX 输出路径（默认 `wechat_articles.xlsx`）

例如抓取最近 30 天：

```bash
python wechat_collector.py "大模型" --days 30 --max-pages 30
```

运行后会在当前目录生成：

- `wechat_articles.csv`
- `wechat_articles.xlsx`

## 字段说明

- `title`：文章标题
- `link`：文章原文链接（`mp.weixin.qq.com`）
- `read_count`：阅读量（无法获取时为空）
- `like_count`：点赞量（无法获取时为空）
- `publish_time`：发布时间

## 合规建议

请仅将该工具用于合法、合规用途，遵守目标平台 robots、服务条款及相关法律法规。
