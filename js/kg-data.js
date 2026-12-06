/* ============ 知识图谱数据（由课程树派生） ============
   原先这里是手写的 59 个知识点，和教材目录对不上。现在改成从 Curriculum 直接派生：
     节点 = 215 个知识模块（名称为模块名，归属章为 ch）
     边   = 同章相邻模块的前置关系（pre）+ 跨章的关联关系（rel，见 CROSS）
     域   = 数与代数 / 图形与几何 / 统计与概率 / 综合与实践
   题量由 QBank.countChapter 现算，不再扫描本地题目。
   线上接口（GET /miniapp/api/knowledge-graph）需要登录态，接入时替换本文件即可。
*/
window.KG = (function () {
  const C = window.Curriculum;

  const domains = [
    { id: 'd1', name: '数与代数' },
    { id: 'd2', name: '图形与几何' },
    { id: 'd3', name: '统计与概率' },
    { id: 'd4', name: '综合与实践' }
  ];

  function domainOf(name) {
    if (/统计|概率|随机|数据|计数|分布|回归/.test(name)) return 'd3';
    if (/集合|逻辑|常用|推理/.test(name)) return 'd4';
    if (/三角形|几何|圆|相似|平行|勾股|三角|投影|视图|旋转|轴对称|坐标|立体|空间|圆锥|直线和|平行四边形|多边形|向量|空间几何|平面向量/.test(name)) return 'd2';
    return 'd1';
  }

  const chapters = C.chapters.map(function (c) {
    return { id: c.id, name: c.name, grade: c.grade, stage: c.stage, domain: domainOf(c.name) };
  });

  /* 节点名在跨章可能重名（如「平均数」），重名的补上章名，保证图谱里可区分 */
  const nameCount = {};
  C.modules.forEach(function (m) { nameCount[m.name] = (nameCount[m.name] || 0) + 1; });
  const nodes = C.modules.map(function (m) {
    return {
      id: m.id,
      name: nameCount[m.name] > 1 ? (m.name + '·' + m.chapterName) : m.name,
      ch: m.chapter,
      grade: m.grade,
      chapterName: m.chapterName
    };
  });

  /* 同章相邻模块：前置关系 */
  const edges = [];
  C.chapters.forEach(function (c) {
    const mods = C.modulesOf(c.id);
    for (let i = 0; i + 1 < mods.length; i++) {
      const a = nodes.find(function (n) { return n.id === mods[i].id; });
      const b = nodes.find(function (n) { return n.id === mods[i + 1].id; });
      if (a && b) edges.push([a.name, b.name, 'pre']);
    }
  });

  /* 跨章关联：教材上真实存在的前后承接关系 */
  const CROSS = [
    ['有理数', '整式的加减'], ['整式的加减', '整式的乘法与因式分解'],
    ['整式的乘法与因式分解', '分式'], ['一元一次方程', '二元一次方程组'],
    ['二元一次方程组', '不等式与不等式组'], ['一元一次方程', '一元二次方程'],
    ['相交线与平行线', '三角形'], ['三角形', '全等三角形'], ['全等三角形', '轴对称'],
    ['全等三角形', '相似'], ['勾股定理', '锐角三角函数'], ['平行四边形', '相似'],
    ['一次函数', '二次函数'], ['二次函数', '反比例函数'], ['二次函数', '一元二次方程'],
    ['数据的收集、整理与描述', '数据的分析'], ['数据的分析', '概率初步'],
    ['概率初步', '概率'], ['数的分析', '统计'],
    ['集合与常用逻辑用语', '函数的概念与性质'], ['函数的概念与性质', '指数函数与对数函数'],
    ['指数函数与对数函数', '三角函数'], ['三角函数', '平面向量及其应用'],
    ['平面向量及其应用', '空间向量与立体几何'], ['数列', '一元函数的导数及其应用'],
    ['直线和圆的方程', '圆锥曲线的方程'], ['计数原理', '随机变量及其分布'],
    ['随机变量及其分布', '成对数据的统计分析'], ['一元二次函数、方程和不等式', '函数的概念与性质'],
    ['复数', '平面向量及其应用'], ['立体几何初步', '空间向量与立体几何']
  ];

  /* 跨章边：优先连两章的最后一个模块 → 下一章的第一个模块，语义上更贴近“承接” */
  function lastModule(chName) {
    const ch = chapters.find(function (c) { return c.name === chName; });
    if (!ch) return null;
    const mods = C.modulesOf(ch.id);
    return mods.length ? mods[mods.length - 1].id : null;
  }
  function firstModule(chName) {
    const ch = chapters.find(function (c) { return c.name === chName; });
    if (!ch) return null;
    const mods = C.modulesOf(ch.id);
    return mods.length ? mods[0].id : null;
  }
  const byId = {};
  nodes.forEach(function (n) { byId[n.id] = n; });

  CROSS.forEach(function (pair) {
    const a = byId[lastModule(pair[0])], b = byId[firstModule(pair[1])];
    if (a && b && a.name !== b.name) edges.push([a.name, b.name, 'rel']);
  });

  return { domains: domains, chapters: chapters, nodes: nodes, edges: edges };
})();
