#!/usr/bin/env python3
"""微信公众号文章采集工具。

给定关键词和时间范围，抓取搜狗微信中的文章结果，并尽可能补充阅读量与点赞量，导出为 CSV/XLSX。
"""

from __future__ import annotations

import argparse
import csv
import random
import re
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import parse_qs, quote, unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

SOGOU_SEARCH_URL = "https://weixin.sogou.com/weixin"
WECHAT_STATS_API = "https://mp.weixin.qq.com/mp/getappmsgext"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]

CST = timezone(timedelta(hours=8))


@dataclass
class Article:
    title: str
    link: str
    read_count: Optional[int]
    like_count: Optional[int]
    publish_time: str


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Connection": "keep-alive",
        }
    )
    return session


def parse_timestamp(text: str) -> Optional[datetime]:
    """从文本中提取 UNIX 时间戳并转换为北京时间。"""
    match = re.search(r"(1[5-9]\d{8,9})", text)
    if not match:
        return None
    ts = int(match.group(1))
    return datetime.fromtimestamp(ts, tz=CST)


def resolve_wechat_url(session: requests.Session, href: str) -> Optional[str]:
    """解析搜狗中转链接，得到最终的 mp.weixin.qq.com 链接。"""
    absolute = urljoin(SOGOU_SEARCH_URL, href)
    try:
        resp = session.get(absolute, timeout=15, allow_redirects=True)
        resp.raise_for_status()
    except requests.RequestException:
        return None

    final_url = resp.url
    if "url=" in final_url and "mp.weixin.qq.com" not in final_url:
        parsed = parse_qs(urlparse(final_url).query)
        if "url" in parsed:
            final_url = unquote(parsed["url"][0])

    if "mp.weixin.qq.com" not in final_url:
        return None
    return final_url


def extract_search_results(html: str, keyword: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict] = []

    for li in soup.select("ul.news-list li"):
        a = li.select_one("h3 a")
        if not a:
            continue
        title = re.sub(r"\s+", " ", a.get_text(" ", strip=True))
        if keyword not in title:
            continue

        publish_dt = parse_timestamp(li.get_text(" ", strip=True))
        results.append(
            {
                "title": title,
                "href": a.get("href", ""),
                "publish_dt": publish_dt,
            }
        )
    return results


def fetch_article_stats(session: requests.Session, article_url: str) -> tuple[Optional[int], Optional[int], Optional[str]]:
    """抓取单篇文章详情页并尝试调用接口读取阅读和点赞。"""
    try:
        detail_resp = session.get(article_url, timeout=15)
        detail_resp.raise_for_status()
    except requests.RequestException:
        return None, None, None

    soup = BeautifulSoup(detail_resp.text, "html.parser")
    publish_text = None
    publish_node = soup.select_one("#publish_time")
    if publish_node:
        publish_text = publish_node.get_text(strip=True)

    parsed = urlparse(article_url)
    q = parse_qs(parsed.query)
    biz = q.get("__biz", [None])[0]
    mid = q.get("mid", [None])[0]
    sn = q.get("sn", [None])[0]
    idx = q.get("idx", [None])[0]
    if not all([biz, mid, sn, idx]):
        return None, None, publish_text

    params = {
        "f": "json",
        "__biz": biz,
        "mid": mid,
        "sn": sn,
        "idx": idx,
        "is_only_read": 1,
    }
    payload = {
        "is_only_read": "1",
        "is_temp_url": "0",
        "appmsg_type": "9",
        "reward_uin_count": "0",
    }

    headers = {
        "Referer": article_url,
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    }
    try:
        api_resp = session.post(WECHAT_STATS_API, params=params, data=payload, headers=headers, timeout=15)
        data = api_resp.json()
    except (requests.RequestException, ValueError):
        return None, None, publish_text

    stat = data.get("appmsgstat") or {}
    read_count = stat.get("read_num")
    like_count = stat.get("like_num")
    if not isinstance(read_count, int):
        read_count = None
    if not isinstance(like_count, int):
        like_count = None
    return read_count, like_count, publish_text


def export_csv(rows: Iterable[Article], output: Path) -> None:
    with output.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["title", "link", "read_count", "like_count", "publish_time"])
        writer.writeheader()
        for row in rows:
            writer.writerow(asdict(row))


def export_xlsx(rows: list[Article], output: Path) -> None:
    try:
        from openpyxl import Workbook
    except ImportError as exc:
        raise RuntimeError("请先安装 openpyxl: pip install openpyxl") from exc

    wb = Workbook()
    ws = wb.active
    ws.title = "wechat_articles"
    ws.append(["标题", "链接", "阅读量", "点赞量", "发布时间"])
    for row in rows:
        ws.append([row.title, row.link, row.read_count, row.like_count, row.publish_time])
    wb.save(output)


def collect(keyword: str, days: int, max_pages: int, sleep_s: float) -> list[Article]:
    cutoff = datetime.now(tz=CST) - timedelta(days=days)
    session = build_session()
    collected: list[Article] = []
    seen_links: set[str] = set()

    for page in range(1, max_pages + 1):
        params = {
            "type": 2,
            "query": keyword,
            "page": page,
            "ie": "utf8",
            "s_from": "input",
            "_sug_": "n",
            "_sug_type_": "",
        }
        try:
            resp = session.get(SOGOU_SEARCH_URL, params=params, timeout=20)
            resp.raise_for_status()
        except requests.RequestException:
            continue

        entries = extract_search_results(resp.text, keyword)
        if not entries:
            break

        for entry in entries:
            publish_dt: Optional[datetime] = entry["publish_dt"]
            if publish_dt and publish_dt < cutoff:
                continue

            wechat_url = resolve_wechat_url(session, entry["href"])
            if not wechat_url or wechat_url in seen_links:
                continue

            read_count, like_count, publish_text = fetch_article_stats(session, wechat_url)
            if publish_dt:
                publish = publish_dt.strftime("%Y-%m-%d %H:%M:%S")
            elif publish_text:
                publish = publish_text
            else:
                publish = ""

            collected.append(
                Article(
                    title=entry["title"],
                    link=wechat_url,
                    read_count=read_count,
                    like_count=like_count,
                    publish_time=publish,
                )
            )
            seen_links.add(wechat_url)
            time.sleep(sleep_s)

    return collected


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="微信公众号关键词文章采集工具")
    parser.add_argument("keyword", help="要搜索的关键词")
    parser.add_argument("--days", type=int, default=7, help="最近多少天，默认 7")
    parser.add_argument("--max-pages", type=int, default=20, help="最多抓取搜索页数，默认 20")
    parser.add_argument("--sleep", type=float, default=0.8, help="每次请求间隔秒数，默认 0.8")
    parser.add_argument("--out-csv", default="wechat_articles.csv", help="CSV 输出路径")
    parser.add_argument("--out-xlsx", default="wechat_articles.xlsx", help="XLSX 输出路径")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rows = collect(args.keyword, args.days, args.max_pages, args.sleep)

    if not rows:
        print("未采集到符合条件的文章。")
        return

    csv_path = Path(args.out_csv)
    xlsx_path = Path(args.out_xlsx)
    export_csv(rows, csv_path)
    export_xlsx(rows, xlsx_path)
    print(f"采集完成，共 {len(rows)} 篇。")
    print(f"CSV:  {csv_path.resolve()}")
    print(f"XLSX: {xlsx_path.resolve()}")


if __name__ == "__main__":
    main()
