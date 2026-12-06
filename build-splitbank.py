#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把「错题打印平台」里老师从讲义里拆分出来的题目抓成本地题源。

为什么要有这一步：
  原型里的推荐题只有两种来源——自己生成的 12 万道文字题，和竞赛真题库。
  生成题是参数变式，没有原图；竞赛真题不对应课时。老师真正会用的是
  以前上传的那批讲义（平台按讲拆成了 1,600 多道题，每道都带原题裁图）。
  这里把它们的题干、题型、来源讲次和原图地址抓下来，做成 js/splitbank.js。

接口：
  GET /miniapp/api/material-question-bank?page=N&pageSize=24   列表（题干、来源讲义、讲次）
  GET /miniapp/api/material-question-bank/question?id=...      单题（原图地址）

用法：python3 build-splitbank.py [账号] [密码]
"""
import json
import re
import sys
import io
import hashlib
import pathlib
import urllib.parse
import urllib.request
import concurrent.futures

BASE = pathlib.Path(__file__).resolve().parent
API = "https://www.siyuejn.com/miniapp/api"
OUT = BASE / "js" / "splitbank.js"
CACHE = BASE / ".cache" / "splitbank.raw.json"
IMGDIR = BASE / "assets" / "splitq"

ACCOUNT = sys.argv[1] if len(sys.argv) > 1 else "test_admin"
PASSWORD = sys.argv[2] if len(sys.argv) > 2 else "sikejiaoyu"


def login():
    req = urllib.request.Request(
        API + "/auth/password",
        data=json.dumps({"account": ACCOUNT, "password": PASSWORD}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["token"]


TOKEN = ""


def get(path):
    req = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + TOKEN})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_all():
    rows, page, total = [], 1, None
    while True:
        d = get("/material-question-bank?page=%d&pageSize=24" % page)
        total = d.get("total") or 0
        items = d.get("items") or []
        if not items:
            break
        rows.extend(items)
        if len(rows) >= total:
            break
        page += 1
    return rows


def detail(q):
    try:
        d = get("/material-question-bank/question?id=" + urllib.parse.quote(q["id"]))
        imgs = d.get("images") or []
        return q["id"], (imgs[0] if imgs else "")
    except Exception:
        return q["id"], ""


def fetch_bytes(url, tries=3):
    """原图链接有效期很短（十几分钟），拿到就立刻下载；失败重试一次新的链接。"""
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:
            last = e
    raise last


def trim(im, pad=4):
    """裁掉四周白边，并去掉底部单独一行的页码。

    平台给的是整块版面裁图：上边常有 50px 页眉留白，底下还挂着「62」这种页码。
    排进讲义时会多出一大段空白，所以这里按暗像素找内容框，再检查最后一条
    内容带——高于 24px、宽于 70px 的当正文保留，又矮又窄又离得远的当页码删掉。
    """
    w, h = im.size
    px = im.load()

    def rowdark(y):
        return any(px[x, y] < 210 for x in range(0, w, 2))

    bands, inb, st = [], False, 0
    for y in range(h):
        d = rowdark(y)
        if d and not inb:
            st, inb = y, True
        elif not d and inb:
            bands.append((st, y))
            inb = False
    if inb:
        bands.append((st, h))
    if not bands:
        return im

    if len(bands) >= 2:
        last, prev = bands[-1], bands[-2]
        bh, gap = last[1] - last[0], last[0] - prev[1]
        xs = [x for x in range(w) if any(px[x, y] < 210 for y in range(last[0], last[1]))]
        bw = (xs[-1] - xs[0]) if xs else 0
        if bh <= 24 and bw <= 70 and gap >= 12:
            bands = bands[:-1]

    top, bottom = bands[0][0], bands[-1][1]
    cols = [x for x in range(w) if any(px[x, y] < 210 for y in range(0, h, 2))]
    left, right = (cols[0], cols[-1] + 1) if cols else (0, w)
    box = (max(0, left - pad), max(0, top - pad), min(w, right + pad), min(h, bottom + pad))
    return im.crop(box)


def save_png(data, path):
    """裁图是黑字白底：收白边、去页码，再转灰度 + 16 色 PNG，体积降到 1/4。"""
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("L")
        if im.width > 1000:
            im = im.resize((1000, round(im.height * 1000 / im.width)), Image.LANCZOS)
        im = trim(im)
        buf = io.BytesIO()
        im.quantize(16).save(buf, "PNG", optimize=True)
        out = buf.getvalue()
        path.write_bytes(out)
        return
    except Exception:
        pass
    path.write_bytes(data)


# ---------- 文本清洗 ----------
PUNCT = "，。、；：？！）】》」』"


def clean_text(text, label):
    t = str(text or "").replace("\r", " ")
    # OCR 把版面编号也认进正文，还会在换行处重复一次；整词去掉（最多 4 次）
    if label:
        pat = re.compile(r"(?<![0-9A-Za-z])" + re.escape(label) + r"(?![0-9A-Za-z])")
        for _ in range(4):
            t2 = pat.sub(" ", t, count=1)
            if t2 == t:
                break
            t = t2
    t = re.sub(r"[\r\n\t]+", " ", t)
    t = re.sub(r"\s{2,}", " ", t)
    t = re.sub(r"\s+(?=[" + PUNCT + r",.;:!?)\]])", "", t)
    t = re.sub(r"(?<=\()\s+|\s+(?=\))", "", t)
    return t.strip()


def kind_of(text):
    t = text or ""
    marks = re.findall(r"(?:^|[\s）)])([A-D])\s*[.．、]", t)
    if len(set(marks)) >= 3:
        return "选择题"
    if re.search(r"_{2,}|＿{2,}", t) or re.search(r"\(\s*\)", t) or re.search(r"（\s*）", t):
        return "填空题"
    return "解答题"


GRADE_PAT = [
    (r"初一|七年级", "七年级"), (r"初二|八年级", "八年级"), (r"初三|九年级", "九年级"),
    (r"高一", "高一"), (r"高二", "高二"), (r"高三", "高三"),
]
SUBJ_PAT = [(r"物理", "物理"), (r"数学", "数学"), (r"化学", "化学"),
            (r"英语", "英语"), (r"语文", "语文"), (r"生物", "生物")]

# 平台用的是「初一/初二/初三」，原型用的是「七年级/八年级/九年级」，统一口径
GRADE_ALIAS = {"初一": "七年级", "初二": "八年级", "初三": "九年级",
               "高一年级": "高一", "高二年级": "高二", "高三年级": "高三"}


def from_name(name, pats):
    for pat, val in pats:
        if re.search(pat, name or ""):
            return val
    return ""


def lecture_of(name):
    m = re.search(r"第\s*(\d+|[一二三四五六七八九十]+)\s*讲", name or "")
    return m.group(0).replace(" ", "") if m else ""


def main():
    global TOKEN
    TOKEN = login()
    if CACHE.exists():
        raw = json.loads(CACHE.read_text(encoding="utf-8"))
        print("缓存命中", len(raw))
    else:
        raw = fetch_all()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
        print("列表", len(raw))

    # 原图：平台给的是短期链接（十几分钟就失效），所以必须当场抓下来存本地，
    # 转成灰度 PNG-8（文字题裁图压缩后只有原图的 1/4，排版质量不掉）。
    IMGDIR.mkdir(parents=True, exist_ok=True)

    def grab(q):
        name = hashlib.sha1(q["id"].encode()).hexdigest()[:10]
        path = IMGDIR / (name + ".png")
        if path.exists() and path.stat().st_size > 500:
            return q["id"], name, True
        for _ in range(2):                       # 链接可能刚好过期，换一条再试
            try:
                d = get("/material-question-bank/question?id=" + urllib.parse.quote(q["id"]))
                urls = d.get("images") or []
                if not urls:
                    return q["id"], "", False
                data = fetch_bytes(urls[0], tries=1)
                if not data.startswith(b"\x89PNG"):
                    continue
                save_png(data, path)
                return q["id"], name, True
            except Exception:
                continue
        return q["id"], "", False

    have = sum(1 for p in IMGDIR.glob("*.png"))
    todo = [q for q in raw if not (IMGDIR / (hashlib.sha1(q["id"].encode()).hexdigest()[:10] + ".png")).exists()]
    if todo:
        print("原图待抓", len(todo), "已有", have)
        done = 0
        with concurrent.futures.ThreadPoolExecutor(8) as ex:
            for qid, name, ok in ex.map(grab, todo):
                done += 1
                if done % 200 == 0:
                    print("  ", done, "/", len(todo))
        print("原图抓取完成")

    PREFIX = "assets/splitq/"
    subjects, grades, sources = [], [], []
    s_idx, g_idx, src_idx = {}, {}, {}
    rows, seen = [], set()

    def intern(val, table, index):
        if val not in index:
            index[val] = len(table)
            table.append(val)
        return index[val]

    for q in raw:
        name = q.get("sourceTitle") or ""
        label = (q.get("label") or "").strip()
        text = clean_text(q.get("text"), label)
        img = hashlib.sha1(q["id"].encode()).hexdigest()[:10]
        if not (IMGDIR / (img + ".png")).exists():
            img = ""
        if not text and not img:
            continue
        # 平台里有些是空壳：题干只剩「无」「略」，裁图就是一小条标签。
        # 文字少于 4 个字、图又窄于 300px 的，留着只会让推荐区出现看不懂的卡片。
        if len(re.sub(r"\s", "", text)) <= 3 and img:
            try:
                from PIL import Image
                if Image.open(IMGDIR / (img + ".png")).width < 300:
                    continue
            except Exception:
                pass
        key = re.sub(r"\s+", "", text)
        if key and key in seen:
            continue
        seen.add(key)
        subj = q.get("subject") or ""
        if subj in ("", "未标注"):
            subj = from_name(name, SUBJ_PAT) or "未标注"
        grade = q.get("grade") or ""
        grade = GRADE_ALIAS.get(grade, grade)
        if grade in ("", "未标注"):
            grade = from_name(name, GRADE_PAT) or "未标注"
        rows.append([
            label,
            text,
            kind_of(text),
            intern(subj, subjects, s_idx),
            intern(grade, grades, g_idx),
            img,
            intern(name, sources, src_idx),
            q.get("lecture") or lecture_of(name),
        ])

    # 来源讲次多的排前面，方便老师按讲挑题
    order = sorted(range(len(rows)), key=lambda i: rows[i][6])
    rows = [rows[i] for i in order]

    meta = {
        "v": 2,
        "total": len(rows),
        "prefix": PREFIX,
        "subjects": subjects,
        "grades": grades,
        "sources": sources,
    }
    js = (
        "/* 讲义拆分题（自动生成，勿手改）\n"
        "   来源：错题打印平台 material-question-bank，老师从 %d 份上传讲义里逐题拆分，\n"
        "   每题一张原题裁图（%s<hash>.png，平台给的链接会过期，构建时已转存本地）。字段位：\n"
        "   [编号,题干,题型,学科,年级,图hash,来源讲义,讲次]\n"
        "   生成脚本：build-splitbank.py；题干是 OCR 的，排版以图为准。*/\n"
        "window.SPLIT_META=%s;\n"
        "window.SPLIT_ROWS=[\n"
        % (len(sources), PREFIX, json.dumps(meta, ensure_ascii=False))
    )
    js += ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    js += "\n];\n"
    OUT.write_text(js, encoding="utf-8")

    import collections
    print("写出", OUT.name, OUT.stat().st_size // 1024, "KB")
    print("题型", collections.Counter(r[2] for r in rows))
    print("学科", collections.Counter(subjects[r[3]] for r in rows))
    print("年级", collections.Counter(grades[r[4]] for r in rows))
    print("有图", sum(1 for r in rows if r[5]), "/", len(rows))


if __name__ == "__main__":
    main()
