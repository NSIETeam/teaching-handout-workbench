# -*- coding: utf-8 -*-
"""把 TAL-SCQ5K（好未来开源的数学竞赛题库）转成本系统可用的 js/realbank.data.js。

用法：
    python3 build-realbanks.py            # 中文卷（默认）
    python3 build-realbanks.py --lang all # 中英双卷

数据来源：https://huggingface.co/datasets/math-eval/TAL-SCQ5K （MIT）
原始文件放在 data/TAL-SCQ5K/*.jsonl，不进 dist。

处理链：
1. 读 jsonl，按题干去重（同一道题在 train/test 里重复出现）；
2. LaTeX → 纯文本（本系统前端不带 KaTeX，公式统一转成 Unicode 记号，
   与 12 万道生成题的排版保持一致）；
3. 从 knowledge_point_routes 的**最深一层**往上找关键词，归到 13 个「竞赛知识域」，
   避免被「运算能力」「对应思想」这类上位标签带偏；
4. 从 competition_source_list 里解析赛事名与年份、年级；
5. 输出紧凑数组格式，字段用位置下标，减小体积。
"""
import json, re, os, sys, collections

try:                                    # 繁体题（港台赛事）转简体，装不上就原样保留
    import opencc
    _T2S = opencc.OpenCC('t2s')
except Exception:
    _T2S = None

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, 'data', 'TAL-SCQ5K')
OUT = os.path.join(ROOT, 'js', 'realbank.data.js')

# ---------------- LaTeX → 纯文本 ----------------
SUP = str.maketrans('0123456789+-=()n', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ')
SUB = str.maketrans('0123456789+-=()', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎')

SYM = {
    'times': '×', 'div': '÷', 'cdot': '·', 'pm': '±', 'mp': '∓', 'ast': '∗',
    'le': '≤', 'leq': '≤', 'leqslant': '≤', 'ge': '≥', 'geq': '≥', 'geqslant': '≥',
    'ne': '≠', 'neq': '≠', 'approx': '≈', 'equiv': '≡', 'sim': '∽', 'cong': '≌',
    'propto': '∝', 'lt': '<', 'gt': '>',
    'pi': 'π', 'alpha': 'α', 'beta': 'β', 'gamma': 'γ', 'theta': 'θ', 'lambda': 'λ',
    'mu': 'μ', 'omega': 'ω', 'Delta': 'Δ', 'Omega': 'Ω', 'phi': 'φ', 'sigma': 'σ',
    'Rightarrow': '⇒', 'rightarrow': '→', 'to': '→', 'leftarrow': '←',
    'Leftrightarrow': '⇔', 'infty': '∞', 'angle': '∠', 'triangle': '△',
    'square': '□', 'circ': '°', 'degree': '°', 'parallel': '∥', 'perp': '⊥',
    'in': '∈', 'notin': '∉', 'subset': '⊂', 'subseteq': '⊆', 'cup': '∪', 'cap': '∩',
    'emptyset': '∅', 'varnothing': '∅', 'sum': '∑', 'prod': '∏', 'int': '∫',
    'because': '∵', 'therefore': '∴', 'cdots': '…', 'ldots': '…', 'dots': '…',
    'textbar': '|', 'textless': '<', 'textgreater': '>', 'textasciitilde': '~',
    'qquad': '  ', 'quad': ' ', 'colon': '：', 'prime': '′',
    'sin': 'sin', 'cos': 'cos', 'tan': 'tan', 'cot': 'cot', 'log': 'log', 'ln': 'ln',
    'lg': 'lg', 'max': 'max', 'min': 'min', 'lim': 'lim',
}
DROP = {'left', 'right', 'displaystyle', 'limits', 'nolimits', 'large', 'Large', 'big',
        'Big', 'bigg', 'Bigg', 'textstyle', 'scriptstyle', 'mathstrut', 'strut', '!',
        ',', ';', ':', ' ', 'thinspace', 'medspace', 'thickspace', 'negthinspace'}
WRAP = {'text', 'mathrm', 'mathbf', 'mathit', 'textrm', 'textit', 'textbf', 'mbox',
        'operatorname', 'mathnormal', 'mathsf', 'mathtt', 'textnormal'}


def _group(s, i):
    """s[i] 应为 '{'，返回 (组内文本, 组后下标)。"""
    if i >= len(s) or s[i] != '{':
        return '', i
    depth, j = 0, i
    while j < len(s):
        if s[j] == '{':
            depth += 1
        elif s[j] == '}':
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def _need_paren(x):
    x = x.strip()
    return len(x) > 1 and any(c in x for c in '+- ')


def conv(s):
    out = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\':
            m = re.match(r'\\([a-zA-Z]+|.)', s[i:])
            if not m:
                i += 1
                continue
            name = m.group(1)
            i += m.end()
            if name in ('frac', 'dfrac', 'tfrac'):
                a, i = _group(s, i)
                b, i = _group(s, i)
                A, B = conv(a).strip(), conv(b).strip()
                out.append('(' + A + ')/(' + B + ')' if (_need_paren(A) or _need_paren(B)) else A + '/' + B)
            elif name == 'sqrt':
                k = ''
                if i < n and s[i] == '[':
                    j = s.find(']', i)
                    if j > 0:
                        k, i = s[i + 1:j], j + 1
                a, i = _group(s, i)
                A = conv(a).strip()
                out.append(('√' + '(' + A + ')') if _need_paren(A) or k else '√' + A)
            elif name in WRAP:
                a, i = _group(s, i)
                out.append(conv(a))
            elif name in ('overline', 'underline', 'uline', 'bar', 'widehat', 'hat', 'tilde'):
                a, i = _group(s, i)
                out.append(conv(a))
            elif name in ('overrightarrow', 'vec', 'overleftarrow'):
                a, i = _group(s, i)
                out.append('向量' + conv(a))
            elif name == 'binom':
                a, i = _group(s, i)
                b, i = _group(s, i)
                out.append('C(' + conv(a) + ',' + conv(b) + ')')
            elif name in ('begin', 'end'):
                a, i = _group(s, i)
                if i < n and s[i] == '{':            # 列格式说明，丢掉
                    _, i = _group(s, i)
                if a.strip() in ('array', 'matrix', 'pmatrix', 'vmatrix', 'cases'):
                    out.append(' ')
            elif name == '\\':
                out.append('；')
            elif name in SYM:
                out.append(SYM[name])
            elif name in DROP:
                pass
            elif name in ('%', '$', '{', '}', '_', '&', '#', ' '):
                out.append(name)
            else:
                out.append('')                        # 未知命令直接丢
            continue
        if c == '^':
            i += 1
            if i < n and s[i] == '{':
                a, i = _group(s, i)
            elif i < n:
                a, i = s[i], i + 1
            else:
                a = ''
            A = conv(a).strip()
            if A in ('°', '′'):
                out.append(A)
            elif re.fullmatch(r'[0-9+\-=()n]+', A):
                out.append(A.translate(SUP))
            else:
                out.append('^' + A)
            continue
        if c == '_':
            i += 1
            if i < n and s[i] == '{':
                a, i = _group(s, i)
            elif i < n:
                a, i = s[i], i + 1
            else:
                a = ''
            A = conv(a).strip()
            out.append(A.translate(SUB) if re.fullmatch(r'[0-9+\-=()]+', A) else '_' + A)
            continue
        if c in '$&':
            i += 1
            continue
        if c == '{' or c == '}':
            i += 1
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def clean(s):
    s = conv(s or '')
    s = s.replace('\u00a0', ' ')
    s = re.sub(r'[ \t]{2,}', ' ', s)
    s = re.sub(r'\s*\n\s*', ' ', s)
    s = re.sub(r'（\s+', '（', s)
    s = re.sub(r'\s+）', '）', s)
    s = re.sub(r'\s+([，。；：、？！])', r'\1', s)
    # 原题里的填空位常用一串 \textasciitilde 表示，转成统一的下划线空位
    s = re.sub(r'~{2,}', '＿＿＿', s)
    s = s.replace('~', '＿')
    s = re.sub(r'＿[\s]+＿', '＿＿', s)
    s = s.replace('``', '“').replace("''", '”')
    return s.strip()


ZH = re.compile(r'[\u4e00-\u9fa5]')
EN_RUN = re.compile(r"[A-Za-z][A-Za-z0-9 ,.'\-]{39,}")


def norm_text(s):
    """中英混排的题目保留中文、去掉整段英文译文；繁体转简体。"""
    if ZH.search(s):
        s = EN_RUN.sub(' ', s)
    if _T2S:
        s = _T2S.convert(s)
    return re.sub(r'\s{2,}', ' ', s).strip()


# ---------------- 知识域归类 ----------------
# 两遍：先看知识链里**内容性**的标签（运算能力/对应思想这类上位标签不参与，
# 否则「逻辑分析」会把一半应用题吸走）；看不出来再看题干关键词。
ROUTE_AREAS = [
    ('行程问题', ['行程', '相遇', '追及', '流水', '过桥', '跑道']),
    ('数论', ['数论', '整除', '质数', '合数', '约数', '倍数', '余数', '同余', '奇偶',
              '进位制', '因数', '公因数', '公倍数', '数论模块']),
    ('计数与组合', ['计数', '组合', '排列', '容斥', '抽屉', '染色', '图论', '握手', '枚举']),
    ('几何', ['几何', '三角形', '四边形', '圆', '面积', '周长', '体积', '立体', '角度',
              '相似', '全等', '格点', '展开图', '对称', '扇形', '弧']),
    ('方程与不等式', ['方程', '不等式', '等式']),
    ('函数与图像', ['函数', '图像', '坐标', '抛物线', '反比例']),
    ('应用题', ['应用题模块', '应用题', '经济', '利润', '浓度', '工程', '比例应用', '盈亏',
                '鸡兔', '周期问题', '归一']),
    ('计算与巧算', ['计算模块', '计算', '巧算', '速算', '简算', '四则', '小数', '分数']),
    ('数列与规律', ['数列', '规律', '递推', '周期', '等差', '等比', '数表']),
    ('概率统计', ['概率', '统计', '中位数', '众数', '方差', '可能性', '抽样']),
    ('三角函数', ['三角函数', '正弦', '余弦', '正切', '解三角形']),
    ('集合与向量', ['集合', '向量', '复数', '交集', '并集', '补集', '子集']),
    ('数与式', ['数与式', '整式', '分式', '因式分解', '根式', '绝对值', '幂', '代数式',
                '化简', '有理数', '实数', '符号代换']),
]
STEM_AREAS = [
    ('行程问题', ['相遇', '追及', '相向', '同向', '速度', '车速', '船速', '往返', '全程',
                  '米/秒', '千米/时']),
    ('数论', ['质数', '合数', '因数', '约数', '倍数', '余数', '整除', '奇数', '偶数',
              '数码', '数字和', '数位', '进位制', '完全平方', '连续自然数', '连续整数',
              '二进制', '十进制', '转换成']),
    ('计数与组合', ['多少种', '几种', '不同的方法', '不同的取法', '共有多少', '排列', '组合',
                    '握手', '染色']),
    ('几何', ['三角形', '正方形', '长方形', '梯形', '平行四边形', '圆', '面积', '周长',
              '体积', '表面积', '角度', '相似', '全等', '阴影', '格点']),
    ('概率统计', ['概率', '中位数', '众数', '方差', '可能性', '平均数']),
    ('三角函数', ['sin', 'cos', 'tan', '∠A', '正弦', '余弦']),
    ('集合与向量', ['集合', '向量', '复数', '子集', '交集', '并集']),
    ('方程与不等式', ['方程', '不等式', '解集', '未知数', '等式']),
    ('函数与图像', ['函数', '抛物线', '坐标', '图像', '定义域', '值域']),
    ('数列与规律', ['数列', '规律', '第n项', '递推', '数表']),
    ('数字谜与数阵', ['数字谜', '竖式', '数阵', '幻方', '填数', '算式谜', '24点', '凑24',
                      '数独', '方格中填', '填上']),
    ('应用题', ['元', '钱', '买', '卖', '售价', '进价', '原价', '折扣', '打折', '优惠',
                '年龄', '排队', '间隔', '植树', '方阵', '做操', '队伍', '剩下',
                '收费', '费用', '单价', '总价', '千克', '公斤', '溶液', '糖水', '浓度',
                '盈利', '利润', '工程', '工作效率']),
    ('逻辑推理', ['逻辑', '推理', '真话', '假话', '说谎', '博弈', '策略', '最值', '至少',
                  '至多', '构造', '是真的', '最高', '排名', '谁说']),
    ('计算与巧算', ['计算', '简便', '巧算', '化简', '求值', '的值是']),
    ('数与式', ['绝对值', '因式分解', '整式', '分式', '根式', '有理数', '实数', '幂']),
]

CUPS = ['华罗庚金杯', '华杯赛', '希望杯', '迎春杯', '走美杯', '世界少年奥林匹克', '世奥赛',
        '世少赛', '美国数学大联盟', '全美数学竞赛', '全国高中数学联赛', '全国初中数学联赛',
        '创新杯', '新希望杯', '小机灵杯', '中环杯', '数学花园探秘', '学而思杯', '时代杯',
        '睿达杯', '我爱数学', '亚洲杯', '奥校杯', '日奥赛', '陈省身杯', 'IMAS', '亚太杯',
        '五羊杯', '鹏程杯', '联合杯', '豫才杯', '长江杯', '羊排赛', '华数之星', '卓越杯']


def area_of(routes, stem):
    """先按知识链里最细的内容标签定域，定不下来再按题干关键词打分（同分取靠前的）。"""
    for r in routes:
        parts = [p for p in re.split(r'->', r) if p.strip()]
        for p in reversed(parts):
            for name, kws in ROUTE_AREAS:
                if any(k in p for k in kws):
                    return name
    best, bestscore = '综合与其他', 0
    for name, kws in STEM_AREAS:
        sc = sum(1 for k in kws if k in stem)
        if sc > bestscore:
            best, bestscore = name, sc
    return best


def cup_of(src):
    """只认有名有姓的赛事，其余归「其他赛事」——来源串里「2017年竞赛」「小学高年级竞赛」
    这种不是赛事名，混进下拉框只会让筛选变噪音。"""
    s = ' '.join(src or [])
    for c in CUPS:
        if c in s:
            return c
    return '其他赛事'


def stage_of(src):
    """年级 + 学段：竞赛题来源里写死了很多「小学高年级」「初一」「全国高中数学联赛」。"""
    s = ' '.join(src or [])
    m = re.search(r'([一二三四五六])年级', s)
    if m:
        return m.group(1) + '年级', '小学'
    m = re.search(r'([七八九])年级', s)
    if m:
        return { '七': '初一', '八': '初二', '九': '初三' }[m.group(1)], '初中'
    m = re.search(r'(初[一二三])', s)
    if m:
        return m.group(1), '初中'
    m = re.search(r'(高[一二三])', s)
    if m:
        return m.group(1), '高中'
    if '小学' in s:
        return '', '小学'
    if '高中' in s or '联赛' in s:
        return '', '高中'
    if '初中' in s or '中考' in s or '小升初' in s:
        return '', '初中'
    return '', '未标注'


def year_of(src):
    m = re.search(r'(20\d\d)年', ' '.join(src or []))
    return int(m.group(1)) if m else 0


def main():
    langs = ['CN'] if '--lang' not in sys.argv or 'all' not in sys.argv else ['CN', 'EN']
    rows, seen, dup = [], set(), 0
    stat = collections.Counter()
    for lang in langs:
        for split in ['train', 'test']:
            path = os.path.join(SRC, f'{lang}-{split}.jsonl')
            if not os.path.exists(path):
                continue
            for line in open(path, encoding='utf-8'):
                r = json.loads(line)
                stem = norm_text(clean(r.get('problem')))
                key = re.sub(r'\s+', '', stem)
                if not stem or len(ZH.findall(stem)) < 5 or key in seen:
                    dup += 1
                    continue
                seen.add(key)
                opts = []
                for o in r.get('answer_option_list') or []:
                    opts.append(norm_text(' '.join(clean(x.get('content')) for x in o).strip()))
                if len(opts) < 2:
                    continue
                ans = str(r.get('answer_value') or '').strip()
                if not ans or ans not in 'ABCDEFGH':
                    k = 'ABCDEFGH'.find(ans) if ans else -1
                    ans = 'ABCDEFGH'[k] if k >= 0 else 'A'
                ana = norm_text(' '.join(clean(x) for x in (r.get('answer_analysis') or [])))
                if ana and not ZH.search(ana):
                    ana = ''                      # 个别题解析是英文，中文界面里留着反而突兀
                src = r.get('competition_source_list') or []
                routes = r.get('knowledge_point_routes') or []
                kp = []
                for route in routes:
                    parts = [p.strip() for p in re.split(r'->', route) if p.strip()]
                    if parts and parts[-1] not in kp:
                        kp.append(parts[-1])
                stage = stage_of(src)
                rows.append([
                    lang.lower(),                    # 0 语种
                    stage[0],                        # 1 年级
                    year_of(src),                    # 2 年份
                    cup_of(src),                     # 3 赛事
                    area_of(routes, stem),           # 4 知识域
                    int(r.get('difficulty') or 0) + 1,   # 5 难度 1-5
                    stem,                            # 6 题干
                    opts,                            # 7 选项
                    ans,                             # 8 答案
                    kp,                              # 9 知识点（知识链末级）
                    ana,                             # 10 解析
                    stage[1],                        # 11 学段
                ])
                stat[rows[-1][4]] += 1

    # 按 年级 → 知识域 → 年份 排序，编号与插入顺序稳定（重新构建不会改 id）
    rows.sort(key=lambda x: (['', '一年级', '二年级', '三年级', '四年级', '五年级', '六年级'].index(x[1])
                             if x[1] in ('', '一年级', '二年级', '三年级', '四年级', '五年级', '六年级') else 9,
                             x[4], -x[2]))
    for i, r in enumerate(rows):
        r.insert(0, 'T%05d' % (i + 1))

    areas = sorted({r[5] for r in rows})
    cups = sorted({r[4] for r in rows})
    grades = [g for g in ['一年级', '二年级', '三年级', '四年级', '五年级', '六年级'] if g in {r[2] for r in rows}]

    body = ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in rows)
    js = (
        '/* 竞赛真题题库（自动生成，勿手改）\n'
        '   来源：TAL-SCQ5K（好未来开源数学竞赛题集，MIT 许可） 共 %d 道，已按题干去重 %d 条\n'
        '   字段位：[编号,语种,年级,年份,赛事,知识域,难度,题干,选项,答案,知识点链末级,解析,学段]\n'
        '   生成脚本：build-realbanks.py\n'
        '*/\n'
        'window.REAL_RAW={\n'
        '  v:1,\n'
        '  total:%d,\n'
        '  areas:%s,\n'
        '  cups:%s,\n'
        '  grades:%s,\n'
        '  rows:[\n%s\n]};'
    ) % (len(rows), dup, len(rows),
         json.dumps(areas, ensure_ascii=False), json.dumps(cups, ensure_ascii=False),
         json.dumps(grades, ensure_ascii=False), body)
    with open(OUT, 'w', encoding='utf-8') as f:
        f.write(js)
    print('写出', OUT, '%.2f MB' % (os.path.getsize(OUT) / 1048576.0))
    print('题目数', len(rows), '去重丢弃', dup, '语种', langs)
    print('知识域分布:', stat.most_common())
    print('赛事数', len(cups), '| 年级', grades, '| 未标注年级', sum(1 for r in rows if not r[2]))
    L = sorted(len(r[7]) for r in rows)
    print('题干长度 min/中位/max', L[0], L[len(L) // 2], L[-1])


if __name__ == '__main__':
    main()
