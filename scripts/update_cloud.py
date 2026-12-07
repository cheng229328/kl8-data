# -*- coding: utf-8 -*-
"""云端数据更新脚本（GitHub Actions 定时执行）

数据源：彩皇网 data.17500.cn 静态文本接口（一次请求全量）
  kl8_asc.txt  快乐8  ：期号 日期 20个号码 ...（升序）
  ssq_asc.txt  双色球 ：期号 日期 红6 蓝1 ...（升序）
  dlt_asc.txt  大乐透 ：短期号(如26138) 日期 前5 后2 ...（升序）→ 期号补全为 2026138
  7lc_asc.txt  七乐彩 ：期号 日期 基本号7 特别号1 ...（升序）

输出：data/{kl8,ssq,dlt,qlc}.json，与本地 update_data*.py 产物同构：
  {"name","source","updatedAt","count","keep","note","periods":[{"p","d","n":[...],"s"?}]}
periods 新期在前，保留最近 500 期。
"""
import io
import json
import os
import time
import urllib.request
import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 仓库根
OUT = os.path.join(BASE, "data")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
KEEP = 500

GAMES = [
    # (输出名, txt, 名称, 需要的字段)
    ("kl8", "kl8_asc.txt",  "快乐8",  "n20"),
    ("ssq", "ssq_asc.txt",  "双色球", "ssq"),
    ("dlt", "dlt_asc.txt",  "大乐透", "dlt"),
    ("qlc", "7lc_asc.txt",  "七乐彩", "qlc"),
]


def fetch(name):
    url = "https://data.17500.cn/" + name
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": "https://www.917500.cn/",
        "Accept": "*/*",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    # 文件为 utf-8 文本（含统计列，逗号千分位），逐行解析
    return raw.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")


def toks(line):
    return line.split()


def parse_rows(text, kind):
    rows = []
    for line in text:
        t = toks(line)
        if len(t) < 10 or not t[0][:1].isdigit():
            continue
        p, d = t[0], t[1]
        try:
            if kind == "n20":            # 快乐8：期 日期 20个号码
                n = [int(x) for x in t[2:22]]
                if len(n) != 20:
                    continue
                rows.append({"p": p, "d": d, "n": n})
            elif kind == "ssq":          # 双色球：期 日期 红6 蓝1
                n = [int(x) for x in t[2:8]]
                s = int(t[8])
                rows.append({"p": p, "d": d, "n": n, "s": s})
            elif kind == "dlt":          # 大乐透：短期号 日期 前5 后2
                if len(p) == 5:
                    p = "20" + p         # 26138 -> 2026138
                n = [int(x) for x in t[2:7]]
                s = [int(x) for x in t[7:9]]
                rows.append({"p": p, "d": d, "n": n, "s": s})
            elif kind == "qlc":          # 七乐彩：期 日期 基本7 特别1
                n = [int(x) for x in t[2:9]]
                s = int(t[9])
                rows.append({"p": p, "d": d, "n": n, "s": s})
        except (ValueError, IndexError):
            continue
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    # Actions 服务器为 UTC，转北京时间，保证页面「更新于」显示正确
    now = (datetime.datetime.utcnow() + datetime.timedelta(hours=8)).strftime("%Y-%m-%d %H:%M:%S")
    summary = []
    for key, txt, name, kind in GAMES:
        try:
            rows = parse_rows(fetch(txt), kind)
        except Exception as e:
            print("[FAIL] %s 抓取失败: %s" % (key, e))
            continue
        if not rows:
            print("[FAIL] %s 解析为空" % key)
            continue
        rows.reverse()                       # 文件升序 → 新期在前
        rows = rows[:KEEP]
        latest = rows[0]
        path = os.path.join(OUT, key + ".json")
        # 数据没变化就不重写文件：updatedAt 保持「数据真正更新的时刻」，
        # 且每小时抓取不会产生无意义的 git 提交
        try:
            with io.open(path, encoding="utf-8") as f:
                old = json.load(f)
            if old.get("periods") == rows:
                print("[SKIP] %s 无新数据，最新仍为 %s(%s)" % (key, latest["p"], latest["d"]))
                summary.append("%s=%s(%s) 无变化" % (key, latest["p"], latest["d"]))
                time.sleep(4)
                continue
        except Exception:
            pass                             # 文件不存在/损坏 → 正常写入
        out = {
            "name": name,
            "source": "https://data.17500.cn/" + txt,
            "updatedAt": now,
            "count": len(rows),
            "keep": KEEP,
            "note": "云端彩皇网全量解析",
            "periods": rows,
        }
        with io.open(path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
        summary.append("%s=%s(%s) 共%d期" % (key, latest["p"], latest["d"], len(rows)))
        time.sleep(4)                        # 避开彩皇网限流（连续请求易 429）
    if len(summary) < 4:
        raise SystemExit("有彩种抓取失败：" + " / ".join(summary))
    print("[OK] " + " | ".join(summary))


if __name__ == "__main__":
    main()
