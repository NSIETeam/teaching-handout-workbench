/* ============ 模拟数据层 ============
   字段与线上工作台（siyuejn.com/miniapp/workbench）对齐：
   - 维度定义取自线上 library-workspace.mjs 的 dimensions 导出
   - 题目知识点字段用线上的 knowledgePoints
   - 讲义状态沿用线上状态机：draft / review / published / superseded / library-reused
   说明：线上业务接口（/miniapp/api/*）需登录，此处为按线上契约构造的本地测试数据，
   非线上真实业务数据。接入时替换为接口返回即可。
*/
window.Seed = (function(){
  const Curriculum = window.Curriculum;

  /* 线上维度定义（与 library-workspace.mjs 的 dimensions 一致） */
  const dimensions = {
    region:'地区', year:'年度', edition:'教材版本', subject:'学科', grade:'年级',
    term:'上下学期', season:'春暑秋寒', classType:'班型', progress:'学校进度', duration:'教学进度方案'
  };

  /* 讲义状态标签（取自线上 core.mjs 的 labels，仅保留本原型用到的） */
  const statusLabels = {
    draft:'待校对', review:'待划分讲次', published:'已发布',
    superseded:'已由新版替代', 'library-reused':'已匹配讲义库'
  };

  /* 知识模块（大纲拆解后的"模块"） */
  /* 知识模块改为两级：Curriculum 里的 47 章 / 215 个模块（原先是 24 个章级"模块"）。
     tags 保留给老代码用（讲义库按 tags 显示领域）。 */
  const modules = Curriculum.modules.map(function (m) {
    return Object.assign({}, m, { tags: [m.stage, m.chapterName] });
  });

  /* 题库默认维度（各题可按需覆盖） */
  const D = {year:'2025', edition:'人教版', term:'上学期', season:'秋', classType:'提高班', duration:'16周'};
  function q(o){ return Object.assign({}, D, o); }

  /* 题库：tagged=是否已打标；owner=personal/public */
  const questions = [
    /* ---------- 七年级 ---------- */
    q({id:'q1001', stem:'计算：(-3)² − |−5| + (−1)³ 的值。', grade:'七年级', region:'北京', difficulty:2, module:'m1', knowledgePoints:['有理数运算','绝对值','乘方'], type:'解答题', owner:'public', tagged:true, progress:'第1章'}),
    q({id:'q1002', stem:'若 2x − 3 = 7，则 x 的值为（  ）', grade:'七年级', region:'江苏', difficulty:1, module:'m2', knowledgePoints:['一元一次方程','解方程'], type:'选择题', owner:'public', tagged:true, progress:'第3章'}),
    q({id:'q1003', stem:'解方程组：{ 2x + y = 7 ; x − y = 2 }', grade:'七年级', region:'广东', difficulty:2, module:'m3', knowledgePoints:['二元一次方程组','加减消元'], type:'解答题', owner:'public', tagged:true, progress:'第8章'}),
    q({id:'q1004', stem:'解不等式 3x − 2 > 4x + 1，并在数轴上表示解集。', grade:'七年级', region:'浙江', difficulty:2, module:'m4', knowledgePoints:['一元一次不等式','数轴'], type:'解答题', owner:'public', tagged:true, progress:'第9章'}),
    q({id:'q1005', stem:'如图，直线 AB∥CD，∠1=65°，求∠2 的度数。', grade:'七年级', region:'北京', difficulty:3, module:'m6', knowledgePoints:['平行线性质','同位角'], type:'解答题', owner:'public', tagged:true, progress:'第5章'}),
    q({id:'q1017', stem:'在△ABC 中，∠A=50°，∠B=60°，则∠C=______。', grade:'七年级', region:'陕西', difficulty:1, module:'m5', knowledgePoints:['三角形内角和'], type:'填空题', owner:'public', tagged:true, progress:'第4章'}),
    q({id:'q1019', stem:'计算：(−2)³ + (−3)² 的值是（  ）', grade:'七年级', region:'山东', difficulty:1, module:'m1', knowledgePoints:['有理数乘方','有理数加法'], type:'选择题', owner:'public', tagged:true, progress:'第1章', season:'秋'}),
    q({id:'q1020', stem:'若 |x| = 5，则 x 的值为______。', grade:'七年级', region:'河南', difficulty:1, module:'m1', knowledgePoints:['绝对值','分类讨论'], type:'填空题', owner:'public', tagged:true, progress:'第1章'}),
    q({id:'q1021', stem:'解方程：x² − 9 = 0。', grade:'七年级', region:'河北', difficulty:2, module:'m2', knowledgePoints:['一元二次方程','直接开平方'], type:'解答题', owner:'public', tagged:true, progress:'第3章', classType:'尖子班'}),
    q({id:'q1022', stem:'解方程：2(x + 3) = 5x − 6。', grade:'七年级', region:'江苏', difficulty:2, module:'m2', knowledgePoints:['一元一次方程','去括号','移项'], type:'解答题', owner:'public', tagged:true, progress:'第3章'}),
    q({id:'q1023', stem:'解方程组：{ x + y = 5 ; x − y = 1 }', grade:'七年级', region:'广东', difficulty:1, module:'m3', knowledgePoints:['二元一次方程组','代入消元'], type:'解答题', owner:'public', tagged:true, progress:'第8章'}),
    q({id:'q1024', stem:'解不等式 2x − 1 < 5，解集为（  ）', grade:'七年级', region:'浙江', difficulty:1, module:'m4', knowledgePoints:['一元一次不等式','不等号方向'], type:'选择题', owner:'public', tagged:true, progress:'第9章'}),
    q({id:'q1025', stem:'一个角的补角比它的余角大______度。', grade:'七年级', region:'北京', difficulty:2, module:'m5', knowledgePoints:['补角','余角'], type:'填空题', owner:'public', tagged:true, progress:'第4章'}),
    q({id:'q1026', stem:'如图，AB∥CD，∠1=70°，则内错角∠2=______。', grade:'七年级', region:'湖北', difficulty:1, module:'m6', knowledgePoints:['平行线性质','内错角'], type:'填空题', owner:'public', tagged:true, progress:'第5章'}),
    q({id:'q1014', stem:'计算：−2³ ÷ (−2)² × (−1/2)。', grade:'七年级', region:'河北', difficulty:2, module:'m1', knowledgePoints:['有理数混合运算','乘方'], type:'解答题', owner:'personal', tagged:false, progress:'第1章'}),
    q({id:'q1015', stem:'解方程：3(x − 1) = 2x + 5。', grade:'七年级', region:'河南', difficulty:1, module:'m2', knowledgePoints:['一元一次方程','去括号'], type:'解答题', owner:'personal', tagged:false, progress:'第3章'}),

    /* ---------- 八年级 ---------- */
    q({id:'q1006', stem:'已知 a−b=3，ab=2，求 a²+b² 的值。', grade:'八年级', region:'上海', difficulty:3, module:'m8', knowledgePoints:['完全平方公式','代数式求值'], type:'填空题', owner:'public', tagged:true, progress:'第12章', classType:'尖子班'}),
    q({id:'q1007', stem:'分解因式：x³ − 4x。', grade:'八年级', region:'山东', difficulty:2, module:'m8', knowledgePoints:['因式分解','提公因式','平方差'], type:'解答题', owner:'public', tagged:true, progress:'第12章', season:'春', term:'下学期'}),
    q({id:'q1008', stem:'若分式 (x−1)/(x+2) 有意义，则 x 的取值范围是（  ）', grade:'八年级', region:'四川', difficulty:1, module:'m9', knowledgePoints:['分式有意义条件'], type:'选择题', owner:'public', tagged:false, progress:'第15章'}),
    q({id:'q1009', stem:'计算：√12 − √3 + √(1/3)。', grade:'八年级', region:'江苏', difficulty:2, module:'m10', knowledgePoints:['二次根式化简','同类二次根式'], type:'解答题', owner:'public', tagged:false, progress:'第16章'}),
    q({id:'q1010', stem:'一次函数 y=2x−4 的图像与 x 轴交点坐标为（  ）', grade:'八年级', region:'北京', difficulty:1, module:'m11', knowledgePoints:['一次函数','截距'], type:'选择题', owner:'public', tagged:true, progress:'第19章'}),
    q({id:'q1018', stem:'已知正比例函数图像过点(2,−6)，求其解析式。', grade:'八年级', region:'福建', difficulty:1, module:'m11', knowledgePoints:['正比例函数','待定系数法'], type:'解答题', owner:'public', tagged:true, progress:'第19章'}),
    q({id:'q1027', stem:'三角形两边长分别为 3 和 5，则第三边 x 的取值范围是______。', grade:'八年级', region:'安徽', difficulty:2, module:'m7', knowledgePoints:['三角形三边关系','不等式'], type:'填空题', owner:'public', tagged:true, progress:'第11章'}),
    q({id:'q1028', stem:'下列条件中，不能判定两个三角形全等的是（  ）', grade:'八年级', region:'江西', difficulty:2, module:'m7', knowledgePoints:['全等三角形判定','SSA 不成立'], type:'选择题', owner:'public', tagged:true, progress:'第12章'}),
    q({id:'q1029', stem:'分解因式：a² − 2ab + b² = ______。', grade:'八年级', region:'湖南', difficulty:1, module:'m8', knowledgePoints:['完全平方公式','因式分解'], type:'填空题', owner:'public', tagged:true, progress:'第14章', edition:'北师大版'}),
    q({id:'q1030', stem:'化简：(x² − 1) ÷ (x + 1)。', grade:'八年级', region:'上海', difficulty:2, module:'m9', knowledgePoints:['平方差','分式约分'], type:'解答题', owner:'public', tagged:true, progress:'第15章'}),
    q({id:'q1031', stem:'解分式方程：1/x = 2/(x + 1)。', grade:'八年级', region:'江苏', difficulty:2, module:'m9', knowledgePoints:['分式方程','增根检验'], type:'解答题', owner:'public', tagged:true, progress:'第15章', classType:'尖子班'}),
    q({id:'q1032', stem:'计算：√8 + √18 = ______。', grade:'八年级', region:'浙江', difficulty:2, module:'m10', knowledgePoints:['二次根式化简','合并同类二次根式'], type:'填空题', owner:'public', tagged:true, progress:'第16章'}),
    q({id:'q1033', stem:'一次函数 y = −3x + 6 的图像与 y 轴交点坐标为（  ）', grade:'八年级', region:'山东', difficulty:1, module:'m11', knowledgePoints:['一次函数','y 轴截距'], type:'选择题', owner:'public', tagged:true, progress:'第19章', season:'春'}),
    q({id:'q1040', stem:'若二次根式 √(x − 2) 有意义，则 x 的取值范围是______。', grade:'八年级', region:'广东', difficulty:1, module:'m10', knowledgePoints:['二次根式有意义条件'], type:'填空题', owner:'public', tagged:false, progress:'第16章'}),

    /* ---------- 九年级 ---------- */
    q({id:'q1011', stem:'抛物线 y=x²−2x−3 的顶点坐标为______，对称轴为______。', grade:'九年级', region:'广东', difficulty:2, module:'m12', knowledgePoints:['二次函数','顶点','对称轴'], type:'填空题', owner:'public', tagged:true, progress:'第22章', season:'秋'}),
    q({id:'q1012', stem:'如图，AB 是⊙O 的直径，点 C 在圆上，∠BOC=70°，求∠A 的度数。', grade:'九年级', region:'北京', difficulty:3, module:'m13', knowledgePoints:['圆周角定理','直径'], type:'解答题', owner:'public', tagged:true, progress:'第24章'}),
    q({id:'q1013', stem:'已知△ABC∽△DEF，相似比为 2:3，则面积比为（  ）', grade:'九年级', region:'浙江', difficulty:2, module:'m14', knowledgePoints:['相似三角形','面积比'], type:'选择题', owner:'public', tagged:true, progress:'第27章'}),
    q({id:'q1016', stem:'若关于 x 的方程 x² − 4x + k = 0 有两个相等的实根，则 k=______。', grade:'九年级', region:'湖北', difficulty:3, module:'m12', knowledgePoints:['一元二次方程','判别式'], type:'填空题', owner:'personal', tagged:false, progress:'第21章'}),
    q({id:'q1034', stem:'二次函数 y = (x − 2)² + 1 的最小值为（  ）', grade:'九年级', region:'江苏', difficulty:1, module:'m12', knowledgePoints:['二次函数','顶点式','最值'], type:'选择题', owner:'public', tagged:true, progress:'第22章'}),
    q({id:'q1035', stem:'抛物线 y = x² − 4x + 3 与 x 轴交点坐标为______。', grade:'九年级', region:'上海', difficulty:2, module:'m12', knowledgePoints:['二次函数','图像与坐标轴交点','因式分解'], type:'填空题', owner:'public', tagged:true, progress:'第22章', classType:'尖子班'}),
    q({id:'q1036', stem:'⊙O 的半径为 5，弦 AB 长为 8，则圆心 O 到 AB 的距离为______。', grade:'九年级', region:'山东', difficulty:2, module:'m13', knowledgePoints:['垂径定理','勾股定理'], type:'填空题', owner:'public', tagged:true, progress:'第24章'}),
    q({id:'q1037', stem:'扇形半径为 6，圆心角为 60°，则其弧长为______。', grade:'九年级', region:'河南', difficulty:2, module:'m13', knowledgePoints:['弧长公式','扇形'], type:'填空题', owner:'public', tagged:true, progress:'第24章'}),
    q({id:'q1038', stem:'两个相似三角形的相似比为 3:4，则它们的周长比为（  ）', grade:'九年级', region:'河北', difficulty:1, module:'m14', knowledgePoints:['相似三角形','周长比'], type:'选择题', owner:'public', tagged:true, progress:'第27章'}),
    q({id:'q1039', stem:'直角三角形两直角边为 3 和 4，则斜边上的中线长为______。', grade:'九年级', region:'安徽', difficulty:2, module:'m7', knowledgePoints:['勾股定理','直角三角形斜边中线'], type:'填空题', owner:'public', tagged:true, progress:'第17章', edition:'北师大版'}),

    /* ---------- 高中 ---------- */
    q({id:'q2001', stem:'已知集合 A={x | −1<x<3}，B={x | x≥2}，则 A∩B=（  ）', grade:'高一', region:'北京', difficulty:2, module:'m15', knowledgePoints:['集合的交集','不等式解集'], type:'选择题', owner:'public', tagged:true, progress:'必修一 第1章'}),
    q({id:'q2002', stem:'命题“∀x∈R，x²+x+1>0”的否定是______。', grade:'高一', region:'上海', difficulty:2, module:'m15', knowledgePoints:['全称量词','命题的否定'], type:'填空题', owner:'public', tagged:true, progress:'必修一 第1章'}),
    q({id:'q2003', stem:'若 a>b>0，则下列不等式一定成立的是（  ）', grade:'高一', region:'江苏', difficulty:2, module:'m16', knowledgePoints:['不等式性质','作差比较'], type:'选择题', owner:'public', tagged:true, progress:'必修一 第2章'}),
    q({id:'q2004', stem:'已知 x>0，求 x + 4/x 的最小值，并说明取到最小值时 x 的取值。', grade:'高一', region:'浙江', difficulty:1, module:'m16', knowledgePoints:['基本不等式','最值'], type:'解答题', owner:'public', tagged:true, progress:'必修一 第2章'}),
    q({id:'q2005', stem:'函数 f(x)=1/(x−2) 的定义域为______。', grade:'高一', region:'山东', difficulty:1, module:'m17', knowledgePoints:['函数定义域','分式有意义'], type:'填空题', owner:'public', tagged:true, progress:'必修一 第3章'}),
    q({id:'q2006', stem:'已知 f(x) 是定义在 R 上的奇函数，当 x>0 时 f(x)=x²−2x，则 f(−1)=______。', grade:'高一', region:'湖北', difficulty:2, module:'m17', knowledgePoints:['奇函数','函数求值'], type:'填空题', owner:'public', tagged:true, progress:'必修一 第3章'}),
    q({id:'q2007', stem:'计算：log₂8 + (1/2)⁻² = ______。', grade:'高一', region:'广东', difficulty:1, module:'m18', knowledgePoints:['对数运算','负指数幂'], type:'填空题', owner:'public', tagged:true, progress:'必修一 第4章'}),
    q({id:'q2008', stem:'函数 y=2ˣ 与 y=log₂x 的图像关于______对称。', grade:'高一', region:'河南', difficulty:2, module:'m18', knowledgePoints:['指数函数','对数函数','互为反函数'], type:'填空题', owner:'public', tagged:true, progress:'必修一 第4章'}),
    q({id:'q2009', stem:'已知 sinα=3/5，且 α∈(π/2, π)，则 cosα=______。', grade:'高一', region:'北京', difficulty:2, module:'m19', knowledgePoints:['同角三角函数关系','三角函数符号'], type:'填空题', owner:'public', tagged:true, progress:'必修二 第5章'}),
    q({id:'q2010', stem:'在△ABC 中，a=3，b=4，C=60°，则 c=______。', grade:'高一', region:'四川', difficulty:2, module:'m19', knowledgePoints:['余弦定理','解三角形'], type:'填空题', owner:'public', tagged:true, progress:'必修二 第6章'}),
    q({id:'q2011', stem:'已知向量 a=(1,2)，b=(−2,1)，则 a·b=______。', grade:'高一', region:'江苏', difficulty:1, module:'m20', knowledgePoints:['数量积','坐标运算'], type:'填空题', owner:'public', tagged:true, progress:'必修二 第6章'}),
    q({id:'q2012', stem:'已知 |a|=2，|b|=3，a 与 b 的夹角为 60°，则 |a+b|=______。', grade:'高一', region:'湖南', difficulty:2, module:'m20', knowledgePoints:['向量模','数量积'], type:'填空题', owner:'public', tagged:false, progress:'必修二 第6章'}),
    q({id:'q2013', stem:'等差数列 {aₙ} 中，a₁=2，d=3，则 a₁₀=______。', grade:'高二', region:'安徽', difficulty:1, module:'m21', knowledgePoints:['等差数列通项'], type:'填空题', owner:'public', tagged:true, progress:'选择性必修二 第4章'}),
    q({id:'q2014', stem:'函数 f(x)=x³−3x 的极大值为______。', grade:'高二', region:'江西', difficulty:2, module:'m23', knowledgePoints:['导数与极值','单调性'], type:'填空题', owner:'public', tagged:true, progress:'选择性必修二 第5章'})
  ];

  /* ============ 教材版本 → 讲次 ============
     讲次由 Curriculum 按章自动编排（每讲 2 个知识模块），不再手写 9 套讲次表。
  */
  const textbooks = Curriculum.textbooks;

  /* 教材版本的年级/学期索引，供下拉联动 */
  function textbookIndex(){ return Curriculum.textbookIndex; }
  function findTextbook(edition,grade,term){ return Curriculum.findTextbook(edition,grade,term); }

  /* 预置讲义：状态沿用线上状态机 */
  const handouts = [
    {id:'h1001', title:'七年级上册·第3讲 一元一次方程', outlineId:'o1', grade:'七年级', status:'draft', createdAt:Date.now()-86400000*3,
     lectures:[{id:'l1',title:'第3讲 一元一次方程',blocks:[{module:'m2',qids:['q1002','q1015']}]}]},
    {id:'h1002', title:'八年级上册·第1讲 因式分解', outlineId:'o3', grade:'八年级', status:'published', createdAt:Date.now()-86400000,
     lectures:[{id:'l2',title:'第1讲 因式分解',blocks:[{module:'m8',qids:['q1007','q1006']}]}]},
    {id:'h1003', title:'九年级上册·第2讲 二次函数图像', outlineId:'o4', grade:'九年级', status:'review', createdAt:Date.now()-3600000*5,
     lectures:[{id:'l3',title:'第2讲 二次函数图像',blocks:[{module:'m12',qids:['q1011','q1034']}]}]}
  ];

  /* 老师们上传过的历史讲义文件 —— 模板的真实来源。
     线上「讲义模板」不是抽象版式：老师把以前用的 Word/PDF 传上来，解析出讲次与题号，
     这份文件的排版就是后来新讲义要沿用的样子。字段对齐线上：fileName / version / state / uploader。 */
  const templateFiles = [
    {id:'tf1', fileName:'七年级上册·第3讲 一元一次方程.docx', teacher:'王莉', grade:'七年级',
     lecture:'第3讲 一元一次方程', subject:'数学', pages:6, size:'1.8 MB', kind:'docx',
     layout:'one', note:'单栏；讲次标题单独一行，题号「例1：」「练1：」，每讲新起一页',
     module:'m2', qids:['q1002','q1015','q1016'], versions:[
       {v:3, at:'2025-09-02', by:'王莉', pages:6, state:'当前使用'},
       {v:2, at:'2024-09-05', by:'王莉', pages:6, state:'已归档'},
       {v:1, at:'2023-08-28', by:'李芳', pages:5, state:'已归档'}]},
    {id:'tf2', fileName:'七年级上册·第5讲 整式的加减（教研组统稿）.pdf', teacher:'李芳', grade:'七年级',
     lecture:'第5讲 整式的加减', subject:'数学', pages:8, size:'2.4 MB', kind:'pdf',
     layout:'one', note:'单栏；例题与随堂练交替，页脚带页码与校名',
     module:'m1', qids:['q1001','q1010','q1018'], versions:[
       {v:2, at:'2025-03-14', by:'李芳', pages:8, state:'当前使用'},
       {v:1, at:'2024-03-20', by:'李芳', pages:7, state:'已归档'}]},
    {id:'tf3', fileName:'八年级上册·第1讲 因式分解.docx', teacher:'张建国', grade:'八年级',
     lecture:'第1讲 因式分解', subject:'数学', pages:5, size:'1.5 MB', kind:'docx',
     layout:'one', note:'单栏；公式独立成行，讲次页眉含章节名',
     module:'m8', qids:['q1007','q1006','q1022'], versions:[
       {v:4, at:'2025-09-08', by:'张建国', pages:5, state:'当前使用'},
       {v:3, at:'2024-09-10', by:'张建国', pages:5, state:'已归档'}]},
    {id:'tf4', fileName:'八年级上册·第4讲 一次函数（分层版）.pdf', teacher:'周敏', grade:'八年级',
     lecture:'第4讲 一次函数', subject:'数学', pages:10, size:'3.1 MB', kind:'pdf',
     layout:'two', note:'两栏；A 层/B 层分开排版，答案统一放页末',
     module:'m11', qids:['q1013','q1026','q1029'], versions:[
       {v:2, at:'2025-04-02', by:'周敏', pages:10, state:'当前使用'},
       {v:1, at:'2024-04-11', by:'周敏', pages:9, state:'已归档'}]},
    {id:'tf5', fileName:'九年级上册·第2讲 二次函数图像.docx', teacher:'陈晓东', grade:'九年级',
     lecture:'第2讲 二次函数图像', subject:'数学', pages:7, size:'2.0 MB', kind:'docx',
     layout:'one', note:'单栏；图形居中，配「想一想」小栏目',
     module:'m12', qids:['q1011','q1034','q1036'], versions:[
       {v:3, at:'2025-09-11', by:'陈晓东', pages:7, state:'当前使用'},
       {v:2, at:'2024-09-12', by:'陈晓东', pages:7, state:'已归档'}]},
    {id:'tf6', fileName:'九年级中考专题·圆的综合（讲义）.pdf', teacher:'陈晓东', grade:'九年级',
     lecture:'中考专题 · 圆的综合', subject:'数学', pages:12, size:'3.6 MB', kind:'pdf',
     layout:'two', note:'两栏专题稿；例、练、变式三段式，页眉标专题名',
     module:'m13', qids:['q1031','q1038','q1040'], versions:[
       {v:1, at:'2025-05-06', by:'陈晓东', pages:12, state:'当前使用'}]}
  ];


  /* ---- 老模块 id（m1…m24，章级）→ 新知识模块 id ----
     历史题目与讲义块写的是老 id，这里一次性映射到细化后的模块上，避免逐条改数据。 */
  const Q_MODULE = {
    q1001:'c01-7', q1019:'c01-6', q1020:'c01-3', q1014:'c01-7',
    q1002:'c03-2', q1021:'c21-2', q1022:'c03-3', q1015:'c03-3',
    q1003:'c08-3', q1023:'c08-3',
    q1004:'c09-2', q1024:'c09-2',
    q1005:'c05-4', q1026:'c05-4',
    q1017:'c11-3', q1025:'c04-5', q1027:'c11-1', q1028:'c12-2',
    q1006:'c14-5', q1029:'c14-5', q1007:'c14-6',
    q1008:'c15-1', q1030:'c15-2', q1031:'c15-5',
    q1009:'c16-3', q1032:'c16-3', q1040:'c16-1',
    q1010:'c19-3', q1033:'c19-3', q1018:'c19-2',
    q1011:'c22-2', q1034:'c22-2', q1035:'c22-4', q1016:'c21-3',
    q1012:'c24-4', q1036:'c24-2', q1037:'c24-7',
    q1013:'c27-4', q1038:'c27-4', q1039:'c17-1',
    q2001:'h01-3', q2002:'h01-5', q2003:'h02-1', q2004:'h02-2',
    q2005:'h03-1', q2006:'h03-4', q2007:'h04-3', q2008:'h04-4',
    q2009:'h05-2', q2010:'h06-4', q2011:'h06-2', q2012:'h06-2',
    q2013:'h14-2', q2014:'h15-3'
  };
  const BLOCK_MODULE = { m2:'c03-2', m8:'c14-6', m12:'c22-2' };
  const FILE_MODULE = { m2:'c03-2', m1:'c01-7', m8:'c14-6', m11:'c19-3', m12:'c22-2', m13:'c24-4' };

  questions.forEach(function (q) { if (Q_MODULE[q.id]) q.module = Q_MODULE[q.id]; });
  handouts.forEach(function (h) {
    h.lectures.forEach(function (L) {
      L.blocks.forEach(function (b) { if (BLOCK_MODULE[b.module]) b.module = BLOCK_MODULE[b.module]; });
    });
  });
  templateFiles.forEach(function (f) { if (FILE_MODULE[f.module]) f.module = FILE_MODULE[f.module]; });

  const config = {
    aiProvider:'九章大模型(MathGPT) · 经百度千帆接入',
    aiStatus:'待核实计费',
    watermarkDefault:{enabled:true, text:'教研内部资料 · 禁止外传'},
    dimensions:dimensions,
    statusLabels:statusLabels,
    dataSource:'按线上工作台字段契约（dimensions / knowledgePoints / 状态机）构造的本地测试数据；线上业务接口需登录，非真实业务数据。'
  };

  return {modules,questions,textbooks,textbookIndex,findTextbook,handouts,templateFiles,config,dimensions,statusLabels};
})();

/* ============ 思跃讲义封面/页眉的共用文案 ============
   与导出引擎 js/export/style.mjs 的 SIYUE_INTRO 保持同一份（六段），
   模板预览与讲义编辑都用这一份，避免三处各写一小段。 */
window.SIYUE_INTRO = {
  title: '思跃教育 简介',
  brand: '思跃培优',
  paragraphs: [
    '北京思跃教育科技集团有限公司于2018年创立，立足于北京，辐射全国，是致力于全国中小学学生全面成长的综合性教育集团，现已开设济南分校、青岛分校、西安分校和广州分校。目前拥有思跃培优和思跃素养2大品牌，思跃素养专注于科学实验、机器人、编程、思维培优等素质课程，思跃培优专注于学科培训和高考志愿填报等内容。',
    '思跃集团独创“以周为单位”的循环学习理念，将整个学习过程分为“课上+课后+周中+考前”四大阶段；每个阶段又分解为若干教学环节，形成独具特色的“15步教学法”，通过对每一环节的精细把控，实现了教学过程可管控、学习效果有保障！',
    '思跃集团坚持“教研本地化”，让最优秀、最有经验的师资全身心投入本地化教研中，针对本地城市的考向，针对各学校的教学特色，开设A班、S班、S+班、清北班4个班型，用最匹配的、最优质的教研内容帮助学生高效进步。',
    '思跃集团坚持“关注学生、效果为先”的教育理念，坚持线上和线下小班教学，关注每一个学生，让孩子都能听懂、能学会。思跃不仅教会孩子课上要“学”，还教会孩子课后要“习”：上课—作业—改错—周中巩固—考前二刷错题与模拟测试，通过完善的学习流程，让孩子不仅学会知识，更要学会规划和管理自己的学习！',
    '思跃集团坚持“学霸老师成就学生”的选聘理念，老师均来自于985/211/双一流学校，经过“初试-复试-培训-考核-录取-体系培训-师傅帮带”7大严格的筛选培训，每周坚持“备课刷题-统一备课-课程录制-主管质检-定期测试-管控落实”6大教学服务环节，让专业的、有责任心的学霸老师，去成就学生。',
    '思跃集团死磕教育，以“成就学生”为使命，以“成为孩子受益，家长放心的教育机构”为愿景，以“科学的教育理念、本地化的教研体系、完善的教学流程、优质的师资队伍”为优势，为广大学子提供高品质的教学和服务，为广大家长创造更多教育价值，为社会培养优秀人才，为全国教育贡献力量！'
  ]
};
