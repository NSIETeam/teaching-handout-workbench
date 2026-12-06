#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""去掉拆分题裁图里印着的原讲义题号（例3 / 测1 / 练1.2 / 11、）。

为什么必须做：
  这些裁图是从老师原讲义里按题裁下来的，题号本来就在首行正文里，横竖都在像素上。
  组新讲义时我们用【例N】重新编号，于是同一道题出现两个号，而且旧号是跳号的
  （例1 后面跟例7），老师排课时没法指题。

怎么定位（第一版用 OCR 字框，失败了，原因写在下面）：
  Vision 在 14px 高的小字上会把「测」读成 測 / 瀏 / ◎，把「练1.」读成「◎」，
  题号还经常和题干被念成同一段（"測3）2021年东京奥运会…"）。
  所以改成**像素行块**定位：题号永远是首行最左边那一段墨迹，与题干之间有一个
  明显的空白列间隙（实测 6–20px）。这比 OCR 可靠，OCR 只留作复检。

算法：
  1. 找首行文字带（第一段有墨的行，允许 <=2 行的字内间隙）；
  2. 带内按列投影切「词块」，间隙 >= max(4, 0.16*行高) 才算断；
  3. 第一个词块就是题号；如果 label 带数字且紧跟的第二块很窄（<=1.2 行高），
     当成「练」+「1.2」被切开，一并涂掉；
  4. 宽度按 label 字数估算做夹逼 [0.45, 2.8]×行高，再吸收标签后紧跟的括号/顿号；
  5. 涂白后 OCR 复检：首行首个词不再以数字/题号开头，且起点已右移到涂白区之外。

产出：
  assets/splitq2/<hash>.png        去号版（尺寸不变、灰度、未缩放）
  js/splitq-clean.js               window.SPLIT_CLEAN = [...hash]，前端据此挑图
  .cache/splitq-clean-report.json  逐题结果
  .cache/splitq-review.html        原图/去号 对照页，供人工抽检

用法：
  python3 build-splitq-clean.py [--limit N] [--todo N] [--only h1,h2] [--out DIR] [--no-ocr] [--finalize]

  --todo N     本轮最多跑 N 张未完成的（沙箱执行凭据 20 分钟就过期，1448 张要分几轮，
               脚本会自动跳过已出图且状态正常的，断点续跑）
  --finalize   按现有报告收尾：写 js/splitq-clean.js + 对照页
"""
import json
import re
import subprocess
import sys
import pathlib
import html
from concurrent.futures import ThreadPoolExecutor

BASE = pathlib.Path(__file__).resolve().parent
IMG = BASE / "assets" / "splitq"
OUTDIR = BASE / "assets" / "splitq2"
REPORT = BASE / ".cache" / "splitq-clean-report.json"
REVIEW = BASE / ".cache" / "splitq-review.html"
CLEANJS = BASE / "js" / "splitq-clean.js"
OCRBIN = pathlib.Path("/tmp/ocrbox/ocrbox")

CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
DIGIT = re.compile(r"\d")
TRAIL = "）)：:、.．，,;；"


def norm(s):
    s = (s or "").strip().replace("　", " ")
    s = re.sub(r"\s+", "", s).lower()
    return s.rstrip(TRAIL)


def char_w(ch, lh):
    if CJK.match(ch):
        return lh * 1.02
    if ch.isdigit():
        return lh * 0.56
    if ch.isalpha():
        return lh * 0.58
    return lh * 0.5


def label_w(label, lh):
    return sum(char_w(c, lh) for c in label)


_OCRCACHE = {}


def ocr(path):
    """Vision 复检。同一张图在 one() 里会被读 2–3 次（定位前、判标注行、每遍复检），
    按「路径+修改时间+大小」缓存，省掉一半以上 OCR 子进程启动开销。"""
    try:
        st = pathlib.Path(path).stat()
    except OSError:
        return []
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key in _OCRCACHE:
        return _OCRCACHE[key]
    try:
        r = subprocess.run([str(OCRBIN), str(path)], capture_output=True, timeout=90)
        out = json.loads(r.stdout.decode("utf-8") or "[]")
    except Exception:
        out = []
    _OCRCACHE[key] = out
    return out


def line_bands(px, W, H):
    """自上而下切出文字行带，产出 (top, bot, 列投影)。行内 <=2 行的缝不断行。"""
    def row_ink(y):
        return any(px[x, y] < 200 for x in range(W))

    y, cur = 0, None
    while y < H:
        if row_ink(y):
            if cur is None:
                cur = [y, y, 0]
            else:
                cur[1] = y
                cur[2] = 0
        elif cur is not None:
            cur[2] += 1
            if cur[2] >= 3:
                yield cur[0], cur[1] + 1, column_profile(px, W, cur[0], cur[1] + 1)
                cur = None
        y += 1
    if cur is not None:
        yield cur[0], cur[1] + 1, column_profile(px, W, cur[0], cur[1] + 1)


def first_line(px, W, H):
    """返回首行文字带 (top, bot) 和带内列投影。"""
    for band in line_bands(px, W, H):
        return band
    return None


def blocks(cols, lh):
    """按列投影切词块，返回带纵向范围的 (x0, x1, y0, y1)。间隙阈值故意取小，
    先把每个字切开，再由 locate() 按「标签应有宽度」决定粘到哪一刀。"""
    th = max(2, int(round(lh * 0.08)))
    out, cur, blank = [], None, 0
    for x, on in enumerate(cols):
        if on:
            if cur is None:
                cur = [x, x]
            else:
                cur[1] = x
            blank = 0
        elif cur is not None:
            blank += 1
            if blank >= th:
                out.append(tuple(cur))
                cur, blank = None, 0
    if cur:
        out.append(tuple(cur))
    return out


def line_prior(obs, W, H):
    """OCR 的第一个观测当「行先验」：它的 x / y / h 是准的，只有文字会认错
    （测→測/瀏/◎）。所以几何用它，认字不用它。"""
    cand = [o for o in obs if o["y"] < H * 0.40 and 4 <= o["h"] <= H * 0.6]
    if not cand:
        return None
    cand.sort(key=lambda o: (o["y"], o["x"]))
    o = cand[0]
    return int(max(0, o["y"] - 1)), int(min(H, o["y"] + o["h"] + 1)), float(o["x"])


def tighten(px, W, top, bot):
    """把行带收成「真正的文字行」。

    裁图边上常有一两条 1px 的表格线/虚线，它们的墨迹只有寥寥几个像素，却能让
    列投影整段整段地判成「有字」，于是空白切点全被吃掉、题号切不干净（测8 就是这样）。
    按行墨迹密度过滤：文字行一行有几十上百个暗像素，线只有个位数。
    """
    thr = max(3, int(W * 0.03))
    rows = [y for y in range(top, bot)
            if sum(1 for x in range(W) if px[x, y] < 200) >= thr]
    # 老版这里用 0.4 的比例兜底，结果「题号外面套一个细线圈」的图兜底生效，
    # 行带把线圈也吞进去，行高从 14px 涨到 36px，宽度估算跟着翻倍，
    # 一刀切到题干里（963f27a711 就是「练1」后面的「1. 下列等」整段被吃掉）。
    # 圈线每行只有 1–5 个暗像素，远达不到阈值，所以只要有 4 行以上就是真文字行。
    if not rows or len(rows) < max(4, (bot - top) * 0.25):
        return top, bot
    return min(rows), max(rows) + 1


def column_profile(px, W, top, bot):
    return [any(px[x, yy] < 200 for yy in range(top, bot)) for x in range(W)]


def label_rows(px, W, H, skip=()):
    """在左边距（<=12% 宽）上找题号所在的那几行。

    题号永远起在左边缘，而裁图里其它东西（右上角的「错题订正…」侧栏、页眉、
    表格框）都不在左边距。按「左边距的墨迹行」定位，比整行带可靠得多：
    行带会把侧栏和正文串成一行，行高被撑到 50px，宽度估算就全错了。
    """
    lw = max(6, int(W * 0.12))
    rows = [y for y in range(H) if any(px[x, y] < 200 for x in range(0, lw))]
    if not rows:
        return None
    runs, cur = [], [rows[0], rows[0]]
    for y in rows[1:]:
        if y - cur[1] <= 2:
            cur[1] = y
        else:
            runs.append(tuple(cur))
            cur = [y, y]
    runs.append(tuple(cur))
    for a, b in runs:
        if any(s <= a <= e for s, e in skip):
            continue
        # 横线/表格框在左边距上是一两行满墨，题号行至少有 8px 高，按高度先筛掉
        if b - a + 1 < 8:
            continue
        ink = sum(1 for y in range(a, b + 1) for x in range(0, lw) if px[x, y] < 200)
        if ink < max(12, int(lw * (b - a + 1) * 0.04)):
            continue
        return a, b + 1
    return None


def locate(path, label, use_ocr=True, skip=()):
    """定位题号区域：左边距上的第一段文字行 × 第一段够宽的空白之前的宽度。

    为什么不全信 OCR：Vision 在 14px 小字上会把「测」读成 測 / 瀏 / ◎，
    题号还常和题干被念成一段，y/h 有时落在侧栏上。所以几何走像素，OCR 只做复检。
    """
    from PIL import Image
    im = Image.open(path).convert("L")
    W, H = im.size
    px = im.load()

    got = label_rows(px, W, H, skip)
    if not got:
        return None
    top, bot = got
    top, bot = tighten(px, W, top, bot)
    cols = column_profile(px, W, top, bot)
    bl = blocks(cols, bot - top)
    if not bl:
        return None
    x0 = bl[0][0]
    lh = bot - top
    want = label_w(label, lh) if label else lh * 1.6
    # 切点：第一段「够宽」的连续空白（>=3 列，且已过 0.55×估算宽）。
    # 范围给到 3.6×估算宽：题号常带灰色圆角底徽，徽比字宽得多（例1 字 28px、徽 49px），
    # 按字宽切会留一块灰疙瘩；空白本身就是安全边界，放宽不会吃到题干。
    # 切点：优先「>=3 列的连续空白」；找不到再接受「>=2 列的窄缝」，
    # 但要满足宽度落在 0.55–2.2×估算宽 之间——题号常带灰色圆角底徽，
    # 徽与题干之间只有 1–2px 缝，光认「>=3 列」会漏（测7 / 测2 就是这样）。
    # 候选切点：**最近的**那段 >=2 列空白（题号后面的缝常常只有 1–2px）。
    # 先按「>=3 列才算缝」扫会跳过正确的那一刀，一路切到题干第一个字之后
    # （测5 就是这么把「质」吃掉的）。所以候选全部收下，取离题号最近的那个。
    cap = x0 + int(want * 2.2) + 2
    cut, found = None, False
    run, cands = 0, []
    for xx in range(x0 + 1, min(W, cap)):
        if cols[xx]:
            run = 0
        else:
            run += 1
            if run >= 2:
                w0 = xx - 1 - x0 + 1
                if want * 0.55 <= w0 <= want * 2.2:
                    cands.append((w0, xx - 1))
    if cands:
        w0, cut = min(cands)
        found = True
    if not found:
        cut = x0 + int(round(want)) - 1
    # 题号里的数字必须吃干净。「测6」「练1」「例4：」这类题号按字宽被切成两块，
    # 最近的空白缝正好落在两个字形中间，于是「6」「1」「4：」留在行首
    # （08e7e94000 / 26a68b7e0b / 59088db5cc 就是这样）。
    # 这里只做「加宽」不做「收窄」：按字形块的累计宽度把切点推到数字之后，
    # 推开之后再蹭到最近的一段宽空白（题号底徽的右边线就落在这段空白之前），
    # 既保证不留半个字，也不会越过空白切进题干。
    if DIGIT.search(label or ""):
        # 取「累计宽度刚好够到估算宽」的那个字形块边界。
        # 「【例9】」的方括号是细笔画，列投影会把一个括号切成两块碎片，
        # 按「最接近估算宽」来挑会差两个像素就选到括号前面，把「】」留在行首
        # （b94f4d78e9 就是这样）。所以先找「≥0.9×估算宽的最小一块」。
        accs = []
        for b in bl:
            if b[1] < x0 or b[0] > cap:
                continue
            accs.append((b[1] - x0 + 1, b[1]))
        accs = [a for a in accs if a[0] <= want * 1.3]
        cand = [a for a in accs if a[0] >= want * 0.9]
        if cand:
            _, end = min(cand)
        elif accs:
            end = min(accs, key=lambda a: abs(a[0] - want))[1]
        else:
            end = x0
        if end > cut:
            wide = max(3, int(round(lh * 0.22)))
            run2, snap = 0, None
            for xx in range(end, min(W, cap)):
                if cols[xx]:
                    run2, snap = 0, None
                else:
                    run2 += 1
                    if run2 >= wide and snap is None and xx - 1 - x0 + 1 <= want * 2.2:
                        snap = xx - run2
                        break
            cut = snap - 1 if snap else end
            cut = max(cut, end)
    # 浅灰底徽/细线圈：门限 200 抓不到它们（灰度约 205–235），字被涂掉了，
    # 线框还留在讲义上像个空泡泡。切点右侧只要还是浅灰笔画（没有黑字），
    # 就继续往右推到正文第一个黑字之前，宽度封顶 2.6×估算宽。
    ytop2, ybot2 = max(0, top - int(lh * 0.7)), min(H, bot + int(lh * 0.7))
    xx, lastlight = cut + 1, cut
    while xx < min(W, x0 + int(want * 2.6) + 2):
        col = [px[xx, yy] for yy in range(ytop2, ybot2)]
        if any(v < 190 for v in col):
            break
        if any(190 <= v < 248 for v in col):
            lastlight = xx
        xx += 1
    cut = max(cut, lastlight)
    # 「【例9】」的右方括号是两条独立的细竖线，列投影把它切在括号前面，
    # 于是行首留一个孤零零的「】」。标签本身以 】 结尾，且紧挨着的那个窄块
    # （宽不到半个行高）就是它，直接并进来。
    if (label or "").strip().endswith("】"):
        for b in bl:
            if b[0] <= cut:
                continue
            if b[0] - cut <= lh * 0.8 and b[1] - b[0] + 1 <= lh * 0.5:
                cut = b[1]
            break
    w = max(4, int(cut - x0 + 1))
    return {"x": x0, "y": top, "w": w, "h": lh, "want": round(want, 1),
            "snap": found, "suspect": not found, "W": W, "H": H}


def paint(src, dst, rect):
    """涂白题号，返回实际涂掉的行区间（供下一遍跳过）。

    垂直范围不看 OCR 的行框，而是看「x 落在题号宽度内」的那些墨迹行——
    原讲义里的题号常带圆角底框或行内小图标，OCR 的框只圈住字形，
    按它的高度涂会留下一圈灰边（第一版就踩了这个坑）。
    水平方向从 0 涂到切点右侧 2px（切点本身就是空白列，多 2px 不会碰到题干）。
    """
    from PIL import Image
    im = Image.open(src).convert("L")
    px = im.load()
    W, H = im.size
    x1 = min(W, rect["x"] + rect["w"] + 2)
    ycen = rect["y"] + rect["h"] // 2

    def rowink(y):
        return any(px[x, y] < 200 for x in range(0, x1))

    if not rowink(ycen):
        # 中线恰好落在字缝里，就近找一行有墨的
        cand = [y for y in range(max(0, rect["y"] - rect["h"]), min(H, rect["y"] + rect["h"] * 2)) if rowink(y)]
        if not cand:
            return None
        ycen = min(cand, key=lambda y: abs(y - ycen))
    top = ycen
    gap = 0
    while top > 0:
        if rowink(top - 1):
            top -= 1
            gap = 0
        else:
            gap += 1
            if gap >= 3:
                break
            top -= 1
    bot = ycen
    gap = 0
    while bot < H - 1:
        if rowink(bot + 1):
            bot += 1
            gap = 0
        else:
            gap += 1
            if gap >= 3:
                break
            bot += 1
    y0, y1 = max(0, top - 2), min(H, bot + 3)
    # 浅灰线圈/底徽的笔画在字行上下各伸出十几个像素，按黑字行高涂会留下上下两段弧。
    # 只在涂白列范围内找浅灰，垂直范围最多外扩 1.6 行高，避免吃到相邻行。
    lim0, lim1 = max(0, top - int(rect["h"] * 1.6)), min(H, bot + int(rect["h"] * 1.6))
    lights = [y for y in range(lim0, lim1)
              if any(190 <= px[x, y] < 248 for x in range(0, x1))]
    if lights:
        y0, y1 = min(y0, min(lights)), max(y1, max(lights) + 1)
    for y in range(y0, y1):
        for x in range(0, x1):
            px[x, y] = 255
    # 线圈还会往右伸到题干第一个字旁边（「练1」外面套的圆圈，右弧压着题干的「1.」），
    # 白框够不到。逐列擦：这一列只要有真正的黑字就整列跳过（保护字），
    # 全是浅灰的列则连同弧线一起抹掉——浅灰墨不会是最深的笔画，抹掉不影响字。
    # 判「这一列有没有字」只看题号自己那一路（上下各 0.9 行高）。用 ±1.6 行高会把
    # 下一行正文的笔画算进来，一列就此被保护、弧线留在纸面上（4731fe3e52 的竖线）。
    sa = max(0, top - int(rect["h"] * 0.9))
    sb = min(H, bot + int(rect["h"] * 0.9))
    # 只抹浅色墨（>=120），字的黑芯一个都不动：线圈笔画最深处也在 120 上下，
    # 正文笔画芯子都在 100 以下。按「整列是否有黑字」判会把弧线和字的边碰在一起，
    # 要么漏弧线，要么削掉字的第一笔——按像素深浅分开最稳。
    rx = min(W, x1 + int(rect["h"] * 0.9))
    for y in range(sa, sb):
        for x in range(0, rx):
            if px[x, y] >= 120:
                px[x, y] = 255
    im.save(dst, "PNG", optimize=True)
    return (y0, y1)


def top_line_text(obs, H):
    line = [o for o in obs if o["y"] < H * 0.40]
    line.sort(key=lambda o: (o["y"], o["x"]))
    return "".join(o["text"] for o in line)


def residual_obs(cur, label, H):
    """返回首行里仍以题号开头的观测（空列表=干净）。"""
    target = norm(label)
    if not target:
        return []
    return [o for o in ocr(cur) if o["y"] < H * 0.40 and norm(o["text"]).startswith(target)]



def caption_band(px, W, H, obs):
    """平台在裁图上方多印的标注行「题号： 练2.1」。

    它不是题目内容，而是要按新的【例N】重排的旧编号；只涂编号会留下「： 练 2.1」，
    所以整行抹掉。判据用 OCR 读到的「题号 / 编号」字样，外加首行必须很短
    （真正的正文首行总是顶到右边，标注行只有十来个字）。
    """
    for top, bot, cols in line_bands(px, W, H):
        if top > H * 0.25:
            return None
        txt = "".join(o["text"] for o in obs if top - 2 <= o["y"] <= bot + 2)
        if not any(k in txt for k in ("题号", "编号", "题 号")):
            continue
        last = max((x for x, on in enumerate(cols) if on), default=0)
        if last < W * 0.65:
            return top, bot
    return None


def paint_band(src, dst, top, bot):
    """把整行（全宽）涂白。"""
    from PIL import Image
    im = Image.open(src).convert("L")
    px = im.load()
    W, H = im.size
    y0, y1 = max(0, top - 2), min(H, bot + 3)
    for y in range(y0, y1):
        for x in range(W):
            px[x, y] = 255
    im.save(dst, "PNG", optimize=True)
    return (y0, y1)


def one(args):
    """多遍清理：先处理「题号：xx」这类标注行，再处理正文行上的题号。

    有 88 张裁图上方多印了一行平台标注「题号： 练2.1」，第一遍下刀会落在标注上；
    有些图里正文题号和数据集 label 还不一致（数据 label 是「练2.」，印的是「练2.1」），
    一刀切不干净。所以最多涂三遍，每遍重新定位、跳过已涂的行。
    """
    h, label, use_ocr = args
    src = IMG / (h + ".png")
    if not src.exists():
        return {"hash": h, "label": label, "status": "missing"}
    from PIL import Image
    with Image.open(src) as im:
        W, H = im.size
    before_text = top_line_text(ocr(src), H) if use_ocr else ""

    tmp = OUTDIR / (h + ".tmp.png")
    dst = OUTDIR / (h + ".png")
    cur, skip, used, rest = src, [], [], []
    if use_ocr:
        from PIL import Image as _Im
        _px = _Im.open(src).convert("L").load()
        cap = caption_band(_px, W, H, ocr(src))
        if cap:
            span = paint_band(src, tmp, cap[0], cap[1])
            skip.append(span)
            cur = tmp
    for _ in range(3):
        rect = locate(cur, label, use_ocr, skip)
        if not rect:
            break
        span = paint(cur, tmp, rect)
        if not span:
            break
        skip.append(span)
        used.append(rect)
        cur = tmp
        if not use_ocr:
            break
        rest = residual_obs(cur, label, H)
        if not rest:
            break

    if not used:
        tmp.unlink(missing_ok=True)
        return {"hash": h, "label": label, "status": "no_line"}

    why = []
    if rest:
        why.append("残号:" + rest[0]["text"][:8])
    soft = []
    if use_ocr:
        after_text = top_line_text(ocr(cur), H)
        if not after_text.strip():
            soft.append("首行被涂空")
        else:
            removed = len(norm(before_text)) - len(norm(after_text))
            budget = len(label) + 2
            if removed > budget:
                # 下刀点落在空白列上时，像素层面不可能切到字；这里多出来的字数多半是
                # OCR 前后两次读得不一样（"甲、乙." 读成 "、乙"）。这种只标红，不判死。
                if all(r["snap"] for r in used):
                    soft.append("字数差 %d>%d(疑 OCR 噪声)" % (removed, budget))
                else:
                    why.append("涂到题干:%d>%d" % (removed, budget))
    # 像素守门（不依赖 OCR）：
    #   1) 涂白区右侧（题干那半边）的墨迹必须基本没动——动了就是切进题干了；
    #   2) 图不能几乎被涂空；
    #   3) 涂掉的墨迹不能明显多于涂白框里原有的墨迹——多出来说明涂白顺着连通的
    #      曲线/坐标轴上下蔓延，把图形吃了一大块（图形题的老坑）。
    # 不用「整图墨迹占比」当门槛：小裁图（例：232×31）的题号是深灰实心底徽，
    # 去掉它就是去掉全图三分之一的墨，按占比判会把这种图判死（f4a1db3ee8）。
    if True:
        import numpy as _np
        a = _np.asarray(Image.open(src).convert("L")) < 200
        b = _np.asarray(Image.open(cur).convert("L")) < 200
        ib, ia = int(a.sum()), int(b.sum())
        # 比对界限放在「白框 + 擦浅灰列」之外：浅灰擦除本来就该减少浅色墨（灰度<200 不计），
        # 真正的黑字一个像素都不该少。
        x1 = min(a.shape[1], used[0]["x"] + used[0]["w"] + 3 + int(used[0]["h"] * 1.8))
        rb, ra = int(a[:, x1:].sum()), int(b[:, x1:].sum())
        y0 = max(0, min(r["y"] for r in used) - 3)
        y1 = min(a.shape[0], max(r["y"] + r["h"] for r in used) + 4)
        band = int(a[y0:y1, :x1].sum())
        lost = ib - ia
        if rb and ra < rb * 0.85:
            why.append("吃掉了题干:%d->%d" % (rb, ra))
        elif ib and ia < ib * 0.05:
            why.append("几乎涂空:%d->%d" % (ib, ia))
        elif lost > max(band, 40) * 2.5:
            why.append("涂掉图形:%d>框内%d" % (lost, band))
        elif lost == 0:
            why.append("没涂掉任何东西")
    if why:
        tmp.unlink(missing_ok=True)
        return {"hash": h, "label": label, "status": "residual", "why": why,
                "rect": {k: used[0][k] for k in ("x", "y", "w", "h")}}
    tmp.replace(dst)
    sus = any(r["suspect"] for r in used) or soft
    return {"hash": h, "label": label,
            "status": "suspect" if sus else "ok",
            "passes": len(used), "note": ";".join(soft),
            "rect": {k: used[0][k] for k in ("x", "y", "w", "h")}}


def contact_sheet(results, path):
    ok = [r for r in results if r["status"] in ("ok", "suspect")]
    rows = []
    for r in ok[:600]:
        h = r["hash"]
        cls = "sus" if r["status"] == "suspect" else ""
        rows.append(
            f'<figure class="{cls}"><figcaption>{html.escape(h)} · {html.escape(r["label"])}'
            f'<span>{r["status"]}</span></figcaption>'
            f'<div class="p"><img src="../assets/splitq/{h}.png" loading="lazy">'
            f'<img src="../assets/splitq2/{h}.png" loading="lazy"></div></figure>')
    path.write_text(
        "<!doctype html><meta charset=utf-8><title>去号对照</title>"
        "<style>body{font:13px/1.5 -apple-system,sans-serif;margin:16px;background:#f6f7f9}"
        "figure{margin:0 0 14px;background:#fff;border:1px solid #e3e6ea;border-radius:8px;padding:8px}"
        "figure.sus{border-color:#d9534f;box-shadow:0 0 0 2px #f7d4d3}"
        "figcaption{color:#555;margin-bottom:6px}figcaption span{float:right;color:#888}"
        ".p{display:grid;grid-template-columns:1fr 1fr;gap:8px}"
        ".p img{width:100%;border:1px solid #eceff3;background:#fff}"
        "</style><h1>左：原图　右：去号后（红框=宽度偏差大，需人工看）</h1>" + "".join(rows),
        encoding="utf-8")


def safe_one(args):
    try:
        return one(args)
    except Exception as e:  # 单张出错不能拖垮整批；记下来待重跑
        return {"hash": args[0], "label": args[1], "status": "error", "why": [repr(e)[:120]]}


def load_prev():
    """读上次的报告。沙箱给的执行凭据有寿命（约 20 分钟就被回收），
    1448 张跑不完一整轮，所以必须能断点续跑：已出图且状态正常的直接跳过。"""
    if not REPORT.exists():
        return {}
    try:
        d = json.loads(REPORT.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for r in d.get("results", []):
        if r.get("hash"):
            out[r["hash"]] = r
    return out


def save_report(merged):
    ok = [r for r in merged.values() if r["status"] == "ok"]
    sus = [r for r in merged.values() if r["status"] == "suspect"]
    bad = [r for r in merged.values() if r["status"] not in ("ok", "suspect")]
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"total": len(merged),
                                  "results": sorted(merged.values(), key=lambda r: r["hash"]),
                                  "ok": sorted(r["hash"] for r in ok),
                                  "suspect": sorted(r["hash"] for r in sus),
                                  "failed": sorted(bad, key=lambda r: r["hash"])},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    return ok, sus, bad


def finalize(merged):
    ok, sus, bad = save_report(merged)
    contact_sheet(sorted(merged.values(), key=lambda r: r["hash"]), REVIEW)
    CLEANJS.write_text(
        "/* build-splitq-clean.py 生成：这些裁图已去掉原讲义题号（assets/splitq2/）。\n"
        "   宽度可疑的一并放进来——图上题号确实被涂了，只是涂多涂少需要人工看，\n"
        "   宁可留一条白边，也不要让旧题号留在讲义上。 */\n"
        "window.SPLIT_CLEAN = " + json.dumps(sorted(r["hash"] for r in ok + sus),
                                            separators=(",", ":")) + ";\n",
        encoding="utf-8")
    print("总计 %d：通过 %d、宽度可疑 %d、失败 %d" % (len(merged), len(ok), len(sus), len(bad)))
    print("已写 js/splitq-clean.js（%d 条）" % len(ok + sus))
    if bad:
        print("失败清单：", [(r["hash"], r["label"], r["status"]) for r in bad[:8]])
    print("对照页：%s" % REVIEW)


def main():
    global OUTDIR
    argv = sys.argv[1:]
    limit, only, use_ocr, todo_cap, do_final = None, None, True, None, False
    if "--limit" in argv:
        limit = int(argv[argv.index("--limit") + 1])
    if "--todo" in argv:
        todo_cap = int(argv[argv.index("--todo") + 1])
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if "--out" in argv:
        OUTDIR = pathlib.Path(argv[argv.index("--out") + 1])
    if "--no-ocr" in argv:
        use_ocr = False
    if "--finalize" in argv:
        do_final = True
    OUTDIR.mkdir(parents=True, exist_ok=True)

    s = (BASE / "js" / "splitbank.js").read_text(encoding="utf-8")
    j = s.find("SPLIT_ROWS")
    rows = json.loads(s[s.find("[", j):s.rfind("]") + 1])
    pairs, seen = [], set()
    for r in rows:
        if r[5] and r[5] not in seen:
            seen.add(r[5])
            pairs.append((r[5], r[0] or ""))

    prev = load_prev() if OUTDIR == BASE / "assets" / "splitq2" else {}
    if only:
        want = [p for p in pairs if p[0] in only]
    else:
        want = [p for p in pairs
                if not (p[0] in prev and prev[p[0]]["status"] in ("ok", "suspect")
                        and (OUTDIR / (p[0] + ".png")).exists())]
    if limit:
        want = want[:limit]
    if todo_cap:
        want = want[:todo_cap]
    print("待处理 %d 张（全库 1683 题 / %d 张去重图，已完成 %d）" % (len(want), len(seen), len(prev)))

    results = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, r in enumerate(ex.map(safe_one, [(h, lb, use_ocr) for h, lb in want]), 1):
            results.append(r)
            if i % 50 == 0 or i == len(want):
                print("  %d/%d" % (i, len(want)), flush=True)

    merged = dict(prev)
    for r in results:
        # 失败态不覆盖上一次的成功（网络/凭据抖动不该把好图退回去）
        old = merged.get(r["hash"])
        if old and old["status"] in ("ok", "suspect") and r["status"] not in ("ok", "suspect"):
            continue
        merged[r["hash"]] = r
    ok, sus, bad = save_report(merged)
    print("本轮结束：累计 %d/%d，通过 %d、可疑 %d、失败 %d"
          % (len(merged), len(seen), len(ok), len(sus), len(bad)), flush=True)

    if do_final or (len(merged) >= len(seen) and not only and not limit and not todo_cap):
        finalize(merged)
    else:
        print("未完成全集，暂不写 js/splitq-clean.js（跑完用 --finalize 收尾）")



if __name__ == "__main__":
    main()
