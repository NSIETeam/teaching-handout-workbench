#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把新的 K12 公开题库（43,806 道）去重后并入竞赛真题库。

输入：/Users/a1/WorkBuddy/2026-12-03-08-43-37/.workbuddy/bank/k12_bank_public.jsonl.gz
      （只取中文题：这套库里 8 成是英文题——Hendrycks MATH / NCERT / MM_Math，
        和中文教研场景对不上，界面也是中文的，所以默认丢弃，用 --all 才带上）
      js/realbank.data.js（现有 4,488 道，保持 T00001–T04488 编号不变）
输出：js/realbank.data.js（重写，编号顺延）

去重口径：题干归一化（去空白、转小写、去尾部标点）后取全库唯一。
       既与现有 4,488 道去重，也在新库内部去重（新库只按原始哈希去过重，
       同一题换个换行/空格就会漏过）。
"""
import collections
import gzip
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

# 中文题的知识域 / 赛事 / 学段归类，直接复用第一版脚本里调过的那套规则，
# 免得两份关键词表各走各的、同一道题在两个脚本里落到不同知识域。
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location('rb', os.path.join(ROOT, 'build-realbanks.py'))
RB = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(RB)

# 第一版的关键词表里「函数与图像」排在「三角函数」前面，"三角函数"这个标签会被
# 「函数」先吃掉，导致三角函数域只剩零星几道。这里把三角函数提到最前。
RB.ROUTE_AREAS[:] = ([x for x in RB.ROUTE_AREAS if x[0] == '三角函数'] +
                     [x for x in RB.ROUTE_AREAS if x[0] != '三角函数'])
SRC = '/Users/a1/WorkBuddy/2026-12-03-08-43-37/.workbuddy/bank/k12_bank_public.jsonl.gz'
OUT = os.path.join(ROOT, 'js', 'realbank.data.js')  # 旧文件，仅用于读取现有 4,488 行

# 主题 → 竞赛知识域（站点现有 16 个域，不再新增）
TOPIC_AREA = {
    'algebra': '数与式', 'intermediate_algebra': '数与式', 'prealgebra': '数与式',
    'complex_numbers_and_quadratic_equations': '数与式',
    'number_theory': '数论',
    'geometry': '几何', 'conic_sections': '几何', '3dgeometry': '几何',
    'introduction_to_3dgeometry': '几何', 'straight_lines': '几何',
    'precalculus': '函数与图像', 'differential_equations': '函数与图像',
    'limits_and_derivatives': '函数与图像', 'application_of_derivatives': '函数与图像',
    'integrals': '函数与图像', 'applications_of_integrals': '函数与图像',
    'relations_and_functions': '函数与图像', 'basic_relations_and_functions': '函数与图像',
    'continuity_and_differentiability': '函数与图像',
    'infinite_series': '数列与规律', 'sequence_and_series': '数列与规律',
    'counting_and_probability': '计数与组合', 'permutations_and_combinations': '计数与组合',
    'binomial_theorem': '计数与组合',
    'statistics': '概率统计', 'probability': '概率统计', 'basic_probability': '概率统计',
    'word_problem': '应用题', 'mathematical_modelling': '应用题', 'linear_programming': '应用题',
    'linear_inequalities': '方程与不等式',
    'matrices': '集合与向量', 'determinants': '集合与向量', 'vector_algebra': '集合与向量',
    'sets': '集合与向量',
    'proofs_in_math': '逻辑推理',
    'trignometric_functions': '三角函数', 'inverse_trignometric_functions': '三角函数',
}

AREA_KW = [
    ('三角函数', ['三角', 'sin', 'cos', 'tan', 'sine', 'cosine', 'tangent']),
    ('数论', ['integer', 'prime', 'divisib', 'remainder', 'modulo', 'digit', 'gcd', 'lcm',
              'factor']),
    ('计数与组合', ['how many ways', 'combinat', 'permut', 'choose', 'subset', 'arrangement',
                    'count']),
    ('概率统计', ['probabilit', 'mean', 'median', 'variance', 'average', 'standard deviation']),
    ('几何', ['triangle', 'square', 'circle', 'angle', 'area', 'perimeter', 'volume',
              'rectangle', 'polygon', 'radius', 'diameter']),
    ('数列与规律', ['sequence', 'series', 'term', 'arithmetic progression', 'geometric']),
    ('函数与图像', ['function', 'graph', 'parabola', 'domain', 'range', 'slope', 'derivative',
                    'integral', 'limit']),
    ('方程与不等式', ['equation', 'inequalit', 'solve for', 'system of']),
    ('集合与向量', ['set', 'vector', 'matrix', 'complex number', 'determinant']),
    ('应用题', ['cost', 'price', 'percent', 'interest', 'speed', 'distance', 'rate',
                'mixture', 'profit', 'work']),
]

CUPS = ['华罗庚金杯', '华杯赛', '希望杯', '迎春杯', '走美杯', '世界少年奥林匹克', '世奥赛',
        '世少赛', '美国数学大联盟', '全美数学竞赛', '全国高中数学联赛', '全国初中数学联赛',
        '创新杯', '新希望杯', '小机灵杯', '中环杯', '数学花园探秘', '学而思杯', '时代杯',
        '睿达杯', '我爱数学', '亚洲杯', '奥校杯', '日奥赛', '陈省身杯', 'IMAS', '亚太杯',
        '五羊杯', '鹏程杯', '联合杯', '豫才杯', '长江杯', '羊排赛', '华数之星', '卓越杯']
NON_CUP = '公开习题'

GRADE_MAP = {'grade_1': '一年级', 'grade_2': '二年级', 'grade_3': '三年级',
             'grade_4': '四年级', 'grade_5': '五年级', 'grade_6': '六年级'}
STAGE_MAP = {'grade_1': '小学', 'grade_2': '小学', 'grade_3': '小学', 'grade_4': '小学',
             'grade_5': '小学', 'grade_6': '小学', 'middle': '初中', 'high': '高中'}


def tidy(s):
    r"""题干清洗：只动「公式外壳」和填空位，公式本身原样保留交给 KaTeX。

    - 库里用 \textasciitilde 或 ~~~ 表示填空横线，页面没有公式环境时装不了，统一成 ＿；
    - \textbf{(2019 AIMO …)} 这种来源标注是纯文本里夹的 LaTeX，去掉外壳留文字；
    - \# \% \& 这类转义在正文里直接还原；\{ \} 和 \$ 不动，那是公式里的符号。
    """
    s = s.replace('\u00a0', ' ')
    s = re.sub(r'\\textasciitilde\s*', '＿', s)
    # \uline{＿＿} / \textbf{…} 是正文里的排版命令（不是公式），只留里面的字
    s = re.sub(r'\\(?:uline|underline|textbf|textit|textrm|mbox)\{([^{}]*)\}', r'\1', s)
    s = re.sub(r'\\(?:emph|textnormal)\{([^{}]*)\}', r'\1', s)
    s = re.sub(r'\\textsuperscript\{([^{}]*)\}', r'^\1', s)
    s = re.sub(r'\\textsubscript\{([^{}]*)\}', r'_\1', s)
    s = re.sub(r'\\(?:hspace|vspace|phantom)\*?\{[^{}]*\}', '', s)
    s = re.sub(r'\\ldots\s*', '…', s)
    s = re.sub(r'~{2,}', '＿＿＿', s)
    s = re.sub(r'~', '＿', s)
    s = re.sub(r'\\([#%&_])', r'\1', s)
    s = re.sub(r'＿{8,}', '　', s)          # 解析里成串的下划线只是原题的排版噪声
    s = re.sub(r'[ \t]{2,}', ' ', s)
    return s.strip()


def strip_english(s):
    """中英对照题（TAL 里不少）：留中文，去掉整段英文译文。"""
    if not re.search(r'[\u4e00-\u9fa5]', s):
        return s
    return re.sub(r"[A-Za-z][A-Za-z0-9 ,.'\-]{39,}", ' ', s)


def norm_key(s):
    """去重键：去掉所有空白与 $$ 标记，统一小写，去尾部标点。"""
    s = s.replace('$$', '').replace('$', '')
    s = re.sub(r'[\s\u3000]+', '', s)
    s = s.lower()
    s = re.sub(r'[。．.、，,；;：:]+$', '', s)
    return s


def diff_of(d, topic):
    """难度归一：MATH 的 Level 1–5 直接用；NCERT 用 medium/hard；TAL 的 0–3 档拉伸到 1–5。"""
    d = (d or '').strip()
    m = re.fullmatch(r'[Ll]evel\s*([1-5])', d)
    if m:
        return int(m.group(1))
    if d.isdigit():
        v = int(d)
        if topic == 'competition':
            return min(5, max(1, v + 2))
        return min(5, max(1, v))
    low = d.lower()
    if low in ('easy', '简单'):
        return 2
    if low in ('medium', '中等'):
        return 3
    if low in ('hard', '困难'):
        return 5
    return 3


def area_of(topic, kpath, stem):
    a = TOPIC_AREA.get(topic)
    if a:
        return a
    if topic == 'competition':
        # 知识链最细层 → 题干中文关键词；这套规则在第一版里已经验证过
        return RB.area_of([kpath] if kpath else [], stem)
    low = (kpath + ' ' + stem).lower()
    best, score = '综合与其他', 0
    for name, kws in AREA_KW:
        s = sum(1 for k in kws if k in low)
        if s > score:
            best, score = name, s
    return best


def cup_of(stem):
    return RB.cup_of([stem])


def split_kp(k):
    k = re.sub(r'^\s*\[|\]\s*$', '', k or '')
    parts = [p.strip() for p in re.split(r'->|>|／|/', k) if p.strip()
             and p.strip() not in ('[]', 'None', 'null')]
    out = []
    for p in parts:
        if p not in out:
            out.append(p)
    return out[:3]


def stage_grade(g, topic, stem):
    g = (g or '').strip()
    if g in GRADE_MAP:
        return GRADE_MAP[g], STAGE_MAP[g]
    if g in STAGE_MAP:
        return '', STAGE_MAP[g]
    if topic == 'competition':
        m = re.search(r'([一二三四五六])年级', stem)
        if m:
            return m.group(1) + '年级', '小学'
        m = re.search(r'(初[一二三])', stem)
        if m:
            return m.group(1), '初中'
        m = re.search(r'(高[一二三])', stem)
        if m:
            return m.group(1), '高中'
        if '小学' in stem:
            return '', '小学'
        return '', '未标注'
    return '', '未标注'


def year_of(stem):
    return RB.year_of([stem])


def load_existing():
    """只取 rows 数组：外层是 JS 对象字面量（键没引号），JSON 解析不了。"""
    raw = open(OUT, encoding='utf-8').read()
    i = raw.index('rows:[')
    j = raw.rindex(']};')
    return json.loads(raw[i + len('rows:'):j + 1])


def main():
    rows = load_existing()
    print('现有行：', len(rows))
    seen = set()
    for r in rows:
        seen.add(norm_key(r[7]))

    zh_only = '--all' not in sys.argv
    added_zh, added_en, dup, skip, dropped = [], [], 0, 0, 0
    with gzip.open(SRC, 'rt', encoding='utf-8') as f:
        for line in f:
            r = json.loads(line)
            if zh_only and r.get('lang') != 'zh':
                dropped += 1
                continue
            raw_stem = (r.get('q') or '').strip()
            if len(raw_stem) < 8:
                skip += 1
                continue
            stem = tidy(strip_english(raw_stem))
            key = norm_key(stem)
            if key in seen:
                dup += 1
                continue
            seen.add(key)
            topic = r.get('t') or ''
            kpath = r.get('k') or ''
            opts = [tidy(o.get('v', '')) for o in (r.get('o') or [])]
            ans = (r.get('a') or '').strip()
            if opts:
                # 选择题：答案统一成字母
                if ans and ans in 'ABCDEFGH' and len(ans) == 1:
                    pass
                else:
                    idx = -1
                    for i, o in enumerate(opts):
                        if o.strip() == ans:
                            idx = i
                            break
                    ans = 'ABCDEFGH'[idx] if idx >= 0 else 'A'
            grade, stage = stage_grade(r.get('g'), topic, raw_stem)
            cup = cup_of(raw_stem) if topic == 'competition' else NON_CUP
            row = [
                '',                                            # id 占位，最后统一编号
                'cn' if r.get('lang') == 'zh' else 'en',
                grade,
                year_of(raw_stem) if topic == 'competition' else 0,
                cup,
                area_of(topic, kpath, stem),
                diff_of(r.get('d'), topic),
                stem,
                opts,
                ans,
                split_kp(kpath),
                tidy(strip_english((r.get('e') or '').strip())),
                stage,
            ]
            (added_zh if row[1] == 'cn' else added_en).append(row)
    print('新增中文：', len(added_zh), ' 新增英文：', len(added_en),
          ' 重复：', dup, ' 过短跳过：', skip, ' 非中文丢弃：', dropped)

    # 编号顺延；顺序保持「原库 → 新增中文 → 新增英文」，第 1 页先看到中文题
    merged = list(rows) + added_zh + (added_en if not zh_only else [])
    for i, r in enumerate(merged):
        r[0] = 'T%05d' % (i + 1)

    areas = sorted({r[5] for r in merged})
    cups = sorted({r[4] for r in merged})
    grades = sorted({r[2] for r in merged if r[2]})

    # ---- 统计写进 meta：工作台/筛选项不必把 3 万行拉下来才算得出总数 ----
    def tally(idx):
        c = collections.Counter()
        for r in merged:
            c[r[idx]] += 1
        return dict(c)

    stats = {
        'byArea': tally(5), 'byCup': tally(4), 'byStage': tally(12),
        'byDiff': {str(k): v for k, v in tally(6).items()}, 'byLang': tally(1),
        'byGrade': tally(2),
        'byYear': {str(k): v for k, v in tally(3).items() if k},
        'withAnalysis': sum(1 for r in merged if r[11]),
        'withOptions': sum(1 for r in merged if r[8]),
        'total': len(merged),
        'competition': sum(1 for r in merged if r[4] != NON_CUP),
        'exercise': sum(1 for r in merged if r[4] == NON_CUP),
    }

    # ---- 分片：46k 行 32MB，单文件在题库页一次解析会卡住首屏 ----
    # 按字节切片（英文题解析长，按行数切会切出 5MB 的大块），每片约 2MB；
    # 页面进题库页后再并发拉取，其余页面只读 meta。
    TARGET = 2 * 1024 * 1024
    groups, cur, cur_size = [], [], 0
    for r in merged:
        line = json.dumps(r, ensure_ascii=False, separators=(',', ':'))
        if cur and cur_size + len(line.encode()) > TARGET:
            groups.append(cur)
            cur, cur_size = [], 0
        cur.append((r, line))
        cur_size += len(line.encode())
    if cur:
        groups.append(cur)

    names = []
    total_rows = 0
    digest = hashlib.md5(b'v2')
    for gi, part in enumerate(groups):
        name = 'p%d' % gi
        names.append(name)
        body = ',\n'.join(line for _, line in part)
        digest.update(body.encode())
        js = ('/* 真实题库分片 %s/%d（自动生成，勿手改）\n'
              '   第 %d–%d 行 / 共 %d 行，字段位见 js/realbank.meta.js\n'
              '*/\n'
              'window.REAL_CHUNKS=window.REAL_CHUNKS||{};\n'
              'window.REAL_CHUNKS["%s"]=[\n%s\n];\n') % (
            name, len(groups), total_rows + 1, total_rows + len(part), len(merged), name, body)
        with open(os.path.join(ROOT, 'js', 'realbank.%s.js' % name), 'w', encoding='utf-8') as f:
            f.write(js)
        total_rows += len(part)

    stamp = digest.hexdigest()[:12]
    meta = {
        'v': 2, 'stamp': stamp, 'total': len(merged),
        'chunks': names, 'areas': areas, 'cups': cups, 'grades': grades,
        'stats': stats,
    }
    head = '''/* 真实题库索引（自动生成，勿手改）
   来源：TAL-SCQ5K（好未来数学竞赛题集，MIT）+ CMATH 小学应用题（中文题）
        （英文卷 Hendrycks MATH / NCERT / MM_Math 未纳入：界面是中文的，用不上）
   共 %d 道（竞赛题 %d + 公开习题 %d），已按题干归一化去重（跨库去重 %d 条）
   题目行分在 js/realbank.p*.js 里，进入题库页时才按需加载；本文件只放索引与统计。
   字段位：[编号,语种,年级,年份,赛事,知识域,难度,题干,选项,答案,知识点链末级,解析,学段]
   生成脚本：build-bank-merge.py
*/
''' % (len(merged), stats['competition'], stats['exercise'], dup)
    with open(os.path.join(ROOT, 'js', 'realbank.meta.js'), 'w', encoding='utf-8') as f:
        f.write(head + 'window.REAL_META=' +
                json.dumps(meta, ensure_ascii=False, separators=(',', ':')) + ';\n')

    old = os.path.join(ROOT, 'js', 'realbank.data.js')
    if os.path.exists(old):
        os.remove(old)

    tot = sum(os.path.getsize(os.path.join(ROOT, 'js', 'realbank.%s.js' % n)) for n in names)
    print('分片：%d 个，共 %.1f MB；meta %.1f KB' % (len(names), tot / 1048576,
                                                os.path.getsize(os.path.join(ROOT, 'js', 'realbank.meta.js')) / 1024))
    print('知识域分布：', sorted(stats['byArea'].items(), key=lambda x: -x[1]))


if __name__ == '__main__':
    main()
