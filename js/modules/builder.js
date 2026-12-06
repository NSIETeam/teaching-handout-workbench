/* ============ 自动组讲义（选教材版本 → 核对讲次与例题结构 → 生成框架） ============
   一讲 = 若干模块；每个模块 = 若干例题，每道例题后面跟固定数量的练习（例1 练1 练2 例2 …）；
   讲末再挂两组：练习题（中等）与巩固题（偏难），从本讲所有模块里挑，不重复已用题。
   这些数量都按讲记在 plan[i].mods / plan[i].practice，点表格行就能改。
*/
(function(){
  /* 默认结构取自「模型配置」里的选题策略（没配过就是 2 例 / 每例 2 练 / 讲末 3+2） */
  function defaults(){
    const m=((window.Store&&Store.settings())||{}).model||{};
    /* 只兜下限：题量没有上限，配置里填 20 例就该是 20 例，不能被悄悄压回 8 */
    const cl=(v,d,a)=>Math.max(a,parseInt(v,10)||d);
    return {ex:cl(m.ex,2,1),lp:cl(m.lp,2,0),practice:cl(m.practice,3,0),consolidate:cl(m.consolidate,2,0)};
  }
  const DEF=defaults();
  let sel={edition:'人教版',grade:'七年级',term:'上学期',year:'2025'};
  let planId=null;                    // 当前讲次表对应的教材 id
  let plan=[];                        // [{no,title,included,mods:[{id,ex,lp}],practice,consolidate}]
  let prefixUser=null;               // 用户手改过的标题前缀（重渲染后保留）
  let lastGen=null;                  // 上次生成的结果摘要（留在本页显示，别只靠 toast）
  let splitState={status:'idle',err:''};   // 讲义真题（SplitBank）加载状态
  let simIds={};                     // 靠题干相似度兜底命中的真题（关键词没命中，单独统计）

  /* 优先题源：真实键名是 Store.settings().model.prefer（模型配置页写的那份）
     取值 split（讲义真题）/ gen（生成题）/ mix（真题优先，不够补生成题），默认 split。 */
  function preferOf(){
    const s=((window.Store&&Store.settings())||{}).model||{};
    return s.prefer||'split';
  }
  function preferLabel(p){
    return p==='gen'?'生成题':(p==='mix'?'混合（真题优先，不够补生成题）':'讲义真题优先');
  }

  /* 讲义真题是按需加载的（js/splitbank.js 约 1MB）：加载失败不抛到整页，记下原因降级 */
  async function ensureSplit(){
    if(!window.SplitBank){
      splitState={status:'fail',err:'页面里没有 SplitBank（js/split.js 未加载）'};
      return false;
    }
    if(SplitBank.isLoaded()){ splitState={status:'ok',err:''}; return true; }
    try{
      await SplitBank.ensure();
      splitState={status:'ok',err:''};
      return true;
    }catch(e){
      splitState={status:'fail',err:(e&&e.message)||'讲义真题加载失败'};
      return false;
    }
  }

  /* ---------- 教材版本联动 ---------- */
  function index(){ return Seed.textbookIndex(); }
  function editions(){ return Object.keys(index()); }
  function gradesOf(ed){ const i=index(); return Object.keys(i[ed]||{}); }
  function termsOf(ed,gr){ const i=index(); return (i[ed]||{})[gr]||[]; }
  function editionLabel(ed){
    const gs=gradesOf(ed);
    return gs.some(g=>g.indexOf('高')===0)?'（高中）':'（初中）';
  }
  function normalize(){
    const eds=editions();
    if(!eds.includes(sel.edition)) sel.edition=eds[0];
    const gs=gradesOf(sel.edition);
    if(!gs.includes(sel.grade)) sel.grade=gs[0];
    const ts=termsOf(sel.edition,sel.grade);
    if(!ts.includes(sel.term)) sel.term=ts[0];
    return syncPlan();
  }
  function blank(mid){ return {id:mid,ex:DEF.ex,lp:DEF.lp}; }
  function syncPlan(){
    const t=Seed.findTextbook(sel.edition,sel.grade,sel.term);
    if(!t){ planId=null; plan=[]; return null; }
    if(planId!==t.id){
      planId=t.id;
      plan=t.lectures.map(l=>({
        no:l.no, title:l.title, included:true,
        mods:(l.modules||[]).map(blank),
        practice:DEF.practice, consolidate:DEF.consolidate
      }));
    }
    return t;
  }

  /* ---------- 题量与结构摘要 ---------- */
  function structOf(p){
    let ex=0,lp=0;
    p.mods.forEach(function(m){ ex+=m.ex; lp+=m.ex*m.lp; });
    return {ex:ex,lp:lp,end:(p.practice||0)+(p.consolidate||0),total:ex+lp+(p.practice||0)+(p.consolidate||0)};
  }
  function countQ(p){ return p.included?structOf(p).total:0; }
  function labelSeq(ex,lp){
    const out=[]; let n=0;
    for(let i=1;i<=ex;i++){
      out.push('例'+i);
      for(let j=1;j<=lp;j++) out.push('练'+(++n));
    }
    return out;
  }

  /* ---------- 页面 ---------- */
  function render(root){
    const t=normalize();
    const total=plan.filter(p=>p.included).length;
    const totalQ=plan.reduce((a,p)=>a+countQ(p),0);

    root.innerHTML=`
      <div class="page-head between">
        <div class="steps inline">
          <div class="step active"><span class="step-num">1</span>选择教材版本</div>
          <div class="step"><span class="step-num">2</span>核对讲次与例题结构</div>
          <div class="step"><span class="step-num">3</span>生成讲义框架</div>
        </div>
      </div>

      <div class="builder-grid">
        <div class="card card-pad">
          <div class="form">
            <div class="field"><label class="label">教材版本 <span class="req">*</span></label>
              <select class="select" id="edSel">${editions().map(e=>`<option value="${Utils.esc(e)}" ${e===sel.edition?'selected':''}>${Utils.esc(e)}${editionLabel(e)}</option>`).join('')}</select>
            </div>
            <div class="field"><label class="label">年级 <span class="req">*</span></label>
              <select class="select" id="grSel">${gradesOf(sel.edition).map(g=>`<option ${g===sel.grade?'selected':''}>${Utils.esc(g)}</option>`).join('')}</select>
            </div>
            <div class="field"><label class="label">学期 <span class="req">*</span></label>
              <select class="select" id="tmSel">${termsOf(sel.edition,sel.grade).map(x=>`<option ${x===sel.term?'selected':''}>${Utils.esc(x)}</option>`).join('')}</select>
            </div>
            <div class="field"><label class="label">年度</label>
              <select class="select" id="yrSel">${['2025','2026'].map(y=>`<option ${y===sel.year?'selected':''}>${y}</option>`).join('')}</select>
            </div>
            <div class="field"><label class="label">讲义标题前缀</label><input class="input" id="titlePrefix" value="${Utils.esc(prefixUser!==null?prefixUser:(t?t.grade+t.subject:'')+sel.term.replace('学期',''))}"></div>
          </div>
          <div class="notice notice-ok small">
            <div>讲次表按所选教材自动展开${t?`，共 <b>${t.lectures.length}</b> 讲`:'，当前组合暂无教材'}。点任意一行可以改这一讲放几个模块、每模块几道例题、每道例题跟几道练习。</div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><div class="row" style="gap:10px;align-items:baseline">
            <div class="card-title">讲次与例题结构</div>
            <div class="card-sub" style="margin-top:0">${t?`${Utils.esc(t.edition)} · ${Utils.esc(t.grade)} · ${Utils.esc(t.term)} · 共 ${plan.length} 讲`:'请选择教材版本'}</div>
          </div></div>
          <div class="table-scroll" style="max-height:520px">
            <table class="table">
              <thead><tr>
                <th style="width:34px"><input type="checkbox" id="ckAll" ${total===plan.length&&plan.length?'checked':''}></th>
                <th style="width:40%">讲次</th><th>模块 / 例练</th><th style="width:78px">题量</th>
              </tr></thead>
              <tbody>
                ${plan.map((p,i)=>{
                  const st=structOf(p);
                  return `<tr class="${p.included?'':'tr-off'} row-adj" data-adj="${i}" title="点击调整这一讲的例题结构">
                  <td><input type="checkbox" class="rowck" data-i="${i}" ${p.included?'checked':''}></td>
                  <td><div class="strong">第${i+1}讲</div><div class="small muted">${Utils.esc(p.title)}</div></td>
                  <td>${p.mods.length?p.mods.map(m=>`<span class="mod-chip on static">${Utils.esc(modName(m.id))}</span>`).join(' '):'<span class="small muted">未配置</span>'}
                    <div class="build-struct">${p.mods.length?`例 ${st.ex} 道 · 练习 ${st.lp} 道　讲末 练习 ${p.practice||0} + 巩固 ${p.consolidate||0}`:'—'}</div>
                  </td>
                  <td class="small muted">${countQ(p)} 题</td>
                </tr>`;
                }).join('')||'<tr><td colspan="4" class="center muted">当前组合暂无讲次</td></tr>'}
              </tbody>
            </table>
          </div>
          <div class="card-pad" style="border-top:1px solid var(--line)">
            <div class="row spread">
              <span class="small muted">已选 <b class="up">${total}</b> 讲 · 预计 <b class="up">${totalQ}</b> 题</span>
              <div class="row">
                <button class="btn btn-sm" id="resetCk">重置勾选</button>
                <button class="btn btn-primary" id="genBtn">生成讲义框架</button>
              </div>
            </div>
            <div class="small muted" style="margin-top:8px">优先题源：<b>${Utils.esc(preferLabel(preferOf()))}</b><span id="splitState">${splitStateText()}</span> · 在 <a class="link-inline" href="model.html">模型配置</a> 里改。优先真题时逐块先用讲义真题、不够再用生成题补，块上标来源。</div>
          </div>
        </div>
      </div>
      <div id="genResult"></div>
    `;
    renderResult(root);

    ['edSel','grSel','tmSel'].forEach(id=>{
      root.querySelector('#'+id).addEventListener('change',()=>{
        sel.edition=root.querySelector('#edSel').value;
        sel.grade=root.querySelector('#grSel').value;
        sel.term=root.querySelector('#tmSel').value;
        planId=null;
        plan=[];
        render(root);
      });
    });
    root.querySelector('#yrSel').addEventListener('change',e=>{ sel.year=e.target.value; });
    root.querySelector('#titlePrefix').addEventListener('input',e=>{ prefixUser=e.target.value; });

    Utils.on(root,'change','.rowck',function(e,n){
      e.stopPropagation();
      plan[+n.dataset.i].included=n.checked; render(root);
    });
    const ckAll=root.querySelector('#ckAll');
    if(ckAll) ckAll.addEventListener('change',function(){
      const v=this.checked; plan.forEach(p=>p.included=v); render(root);
    });

    /* 整行可点 = 调整（不再单独放「调整」按钮） */
    Utils.on(root,'click','tr.row-adj',function(e,n){
      if(e.target.closest('input,button,a,label')) return;
      adjust(root,+n.dataset.adj);
    });

    root.querySelector('#resetCk').onclick=function(){
      plan.forEach(p=>p.included=true); render(root);
      Utils.toast('已恢复全部讲次','ok');
    };
    root.querySelector('#genBtn').onclick=function(){
      generate(root,t).catch(function(e){ Utils.toast('生成失败：'+((e&&e.message)||e),'err'); });
    };
  }

  function modName(id){ const m=Seed.modules.find(x=>x.id===id); return m?m.name:id; }
  function modOf(id){ return Seed.modules.find(x=>x.id===id)||{id:id,name:id,grade:''}; }

  /* 数字改成 − / + 步进：手机上不用弹数字键盘，拇指也点得准。
     max 传 null 就不写 max 属性——题量没有上限，步进器只管往下不封顶。 */
  function numBox(label,val,min,max,attrs){
    return `<label class="adj-num"><span>${label}</span><span class="stepper">`
      + `<button type="button" class="st-btn" data-step="-1" aria-label="减少">−</button>`
      + `<input class="input" type="number" min="${min}"${max==null?'':` max="${max}"`} value="${val}" ${attrs}>`
      + `<button type="button" class="st-btn" data-step="1" aria-label="增加">+</button>`
      + `</span></label>`;
  }

  /* ---------- 单讲调整：模块 + 每模块例题数/练习数 + 讲末两组 ---------- */
  function adjust(root,i){
    const p=plan[i];
    const rowsHtml=()=>p.mods.map(function(m){
      const mod=modOf(m.id);
      const seq=labelSeq(m.ex,m.lp);
      return `<div class="adj-row" data-mid="${Utils.esc(m.id)}">
        <div class="adj-info">
          <div class="adj-name">${Utils.esc(mod.name)}<span class="small muted"> ${Utils.esc(mod.grade||'')}</span></div>
          <div class="adj-prev">${m.ex} 例 · ${m.ex*m.lp} 练　<span class="muted">${seq.join(' ')}</span></div>
        </div>
        ${numBox('例题',m.ex,1,null,'data-ex')}
        ${numBox('练/例',m.lp,0,null,'data-lp')}
        <button class="link-btn danger" type="button" data-del="${Utils.esc(m.id)}">移出</button>
      </div>`;
    }).join('')||'<div class="small muted" style="padding:8px 0">还没有模块，从下面选一个加进来</div>';

    const groups=Curriculum.chapters.map(function(c){
      return `<optgroup label="${Utils.esc(c.grade+' · 第'+c.no+'章 '+c.name)}">`+
        Curriculum.modulesOf(c.id).map(function(m){
          return `<option value="${m.id}" ${p.mods.some(x=>x.id===m.id)?'disabled':''}>${Utils.esc(m.name)}</option>`;
        }).join('')+`</optgroup>`;
    }).join('');

    Utils.modal(`<div class="modal-h">第${i+1}讲 · ${Utils.esc(p.title)}</div>
      <div class="card-sub" style="margin-bottom:12px">每道例题后面自动跟几道练习，按「例1 练1 练2 例2 …」排；讲末的练习题、巩固题从本讲所有模块里挑，不与例题重复。</div>
      <div class="adj-list" id="adjList">${rowsHtml()}</div>
      <div class="adj-add">
        <select class="select" id="adjPick"><option value="">加入模块…</option>${groups}</select>
        <button class="btn btn-sm" id="adjAddBtn">加入</button>
      </div>
      <div class="adj-end">
        <span class="adj-end-t">讲末</span>
        ${numBox('练习题',p.practice||0,0,null,'id="adjPractice"')}
        ${numBox('巩固题',p.consolidate||0,0,null,'id="adjConsolidate"')}
      </div>
      <div class="row mt20" style="justify-content:flex-end;gap:8px"><button class="btn" id="adjCancel">取消</button><button class="btn btn-primary" id="adjSave">确定</button></div>`);

    const list=Utils.qs('#adjList');
    /* − / + 按钮：改完派发 input，复用下面那条重排预览的逻辑 */
    const modalEl=document.getElementById('modal');
    if(modalEl && !modalEl.dataset.stepBound){
      modalEl.dataset.stepBound='1';
      modalEl.addEventListener('click',function(e){
        const b=e.target.closest('.st-btn'); if(!b) return;
        e.preventDefault();
        const inp=b.parentElement.querySelector('input'); if(!inp) return;
        const min=parseFloat(inp.min), max=parseFloat(inp.max);
        let v=(parseFloat(inp.value)||0)+(Number(b.dataset.step)||0);
        if(!isNaN(min)) v=Math.max(min,v);
        if(!isNaN(max)) v=Math.min(max,v);
        inp.value=v;
        inp.dispatchEvent(new Event('input',{bubbles:true}));
      });
    }
    /* 改例题数 / 练习数 → 立刻重排这一行的预览 */
    list.addEventListener('input',function(e){
      const row=e.target.closest('.adj-row'); if(!row) return;
      const m=p.mods.find(x=>x.id===row.dataset.mid); if(!m) return;
      const ex=row.querySelector('[data-ex]'), lp=row.querySelector('[data-lp]');
      m.ex=Math.max(1,parseInt(ex.value,10)||1);
      m.lp=Math.max(0,parseInt(lp.value,10)||0);
      const seq=labelSeq(m.ex,m.lp);
      row.querySelector('.adj-prev').innerHTML=m.ex+' 例 · '+m.ex*m.lp+' 练　<span class="muted">'
        +(seq.length>12?seq.slice(0,12).join(' ')+' …':seq.join(' '))+'</span>';
    });
    list.addEventListener('click',function(e){
      const b=e.target.closest('[data-del]'); if(!b) return;
      p.mods=p.mods.filter(x=>x.id!==b.dataset.del);
      list.innerHTML=rowsHtml();
      buildPick();
    });

    function buildPick(){
      Utils.qs('#adjPick').innerHTML='<option value="">加入模块…</option>'+Curriculum.chapters.map(function(c){
        return `<optgroup label="${Utils.esc(c.grade+' · 第'+c.no+'章 '+c.name)}">`+
          Curriculum.modulesOf(c.id).map(function(m){
            return `<option value="${m.id}" ${p.mods.some(x=>x.id===m.id)?'disabled':''}>${Utils.esc(m.name)}</option>`;
          }).join('')+`</optgroup>`;
      }).join('');
    }
    Utils.qs('#adjAddBtn').onclick=function(){
      const v=Utils.qs('#adjPick').value; if(!v) return;
      if(!p.mods.some(x=>x.id===v)) p.mods.push(blank(v));
      list.innerHTML=rowsHtml(); buildPick();
    };
    Utils.qs('#adjCancel').onclick=Utils.closeModal;
    Utils.qs('#adjSave').onclick=function(){
      /* 题量不设上限：只保「不能是负数」，填多少就按多少生成 */
      p.practice=Math.max(0,parseInt(Utils.qs('#adjPractice').value,10)||0);
      p.consolidate=Math.max(0,parseInt(Utils.qs('#adjConsolidate').value,10)||0);
      Utils.closeModal(); render(root);
    };
  }

  /* ---------- 取题 ----------
     优先真题时：每个模块先按「模块名 / 章名 / 知识点」在讲义真题里找（subject=数学，
     grade 先按本讲年级，再放宽到「未标注」），题量不够才用 QBank 的生成题补。
     每一道题都带 src（split / gen），块的 qsrc 记到题号上，块本身再给一个汇总 src。 */

  function splitPick(kwList, grade, need, exclude){
    if(!window.SplitBank || !SplitBank.isLoaded() || need<=0) return [];
    const seen={}; (exclude||[]).forEach(function(id){ seen[id]=1; });
    const out=[];
    function push(list, bySim){
      (list||[]).forEach(function(q){
        if(out.length>=need||!q||seen[q.id]) return;
        seen[q.id]=1; if(bySim) simIds[q.id]=1; out.push(q);
      });
    }
    kwList.filter(Boolean).forEach(function(kw){
      if(out.length>=need) return;
      let list=SplitBank.query({kw:kw, subject:'数学', grade:grade, size:Math.max(need*3,8), page:1}).list||[];
      if(list.length<need){
        list=list.concat(SplitBank.query({kw:kw, subject:'数学', grade:'未标注', size:Math.max(need*3,8), page:1}).list||[]);
      }
      push(list);
    });
    /* 关键词一条都没命中时才退回题干相似度（模块名 + 知识点当查询串）：
       宁可让生成题补位，也不要拿不贴合的真题充数；这类题单独计数，老师能在编辑器里换掉 */
    if(!out.length){
      /* 兜底最多占这个块的一半：另外一半交给生成题，避免整块都是「看起来像」的真题 */
      const cap=Math.min(3,Math.max(1,Math.floor(need/2)));
      const sim=SplitBank.similar(kwList.join(' '),{n:Math.max(need*4,12)})||[];
      const picked=[];
      sim.forEach(function(q){
        if(picked.length>=cap) return;
        if(q.subject&&q.subject!=='数学'&&q.subject!=='未标注') return;
        if(q.grade&&q.grade!==grade&&q.grade!=='未标注') return;
        picked.push(q);
      });
      push(picked,true);
    }
    return out;
  }

  function genPick(moduleId, want, exclude){
    if(want<=0) return [];
    const out=[];
    const seen={}; (exclude||[]).forEach(function(id){ seen[id]=1; });
    const res=QBank.query({module:moduleId,size:Math.max(want*4,12),page:1});
    (res.list||[]).forEach(function(q){
      if(out.length>=want||seen[q.id]) return;
      seen[q.id]=1; out.push(q);
    });
    return out;
  }

  function kwsOf(m){
    const mod=modOf(m.id);
    return [mod.name, mod.chapterName].concat(mod.kps||[]).filter(Boolean);
  }

  /* 一个模块的候选：先真题（若允许），再生成题 */
  function candidatesFor(m, grade, want, used, allowSplit){
    const out=[];
    if(allowSplit){
      splitPick(kwsOf(m), grade, want, used).forEach(function(q){ out.push({q:q,src:'split'}); });
    }
    if(out.length<want){
      const have=used.concat(out.map(function(x){ return x.q.id; }));
      genPick(m.id, want-out.length, have).forEach(function(q){ out.push({q:q,src:'gen'}); });
    }
    return out;
  }

  /* 难度升序；真题可能没带难度，缺省按 3（中等）算，避免出现 NaN 打乱排序 */
  function diffAsc(a,b){
    const da=Number(a&&a.q&&a.q.difficulty)||3, db=Number(b&&b.q&&b.q.difficulty)||3;
    return da-db;
  }

  function srcOfBlock(map, qids){
    let s=0,g=0;
    qids.forEach(function(id){ if(map[id]==='split') s++; else g++; });
    return s&&g?'mix':(s?'split':'gen');
  }

  function splitStateText(){
    if(splitState.status==='idle') return '';
    if(splitState.status==='ok') return '（讲义真题已载入）';
    return '（讲义真题加载失败：'+Utils.esc(splitState.err)+'）';
  }

  /* ---------- 生成：异步（要等 SplitBank），失败降级不空白 ---------- */
  async function generate(root,t){
    const chosen=plan.filter(p=>p.included&&p.mods.length);
    if(!chosen.length){ Utils.toast('请至少保留一讲并配置题目模块','err'); return; }
    const btn=root.querySelector('#genBtn');
    if(btn){ btn.disabled=true; btn.textContent='生成中…'; }

    const prefer=preferOf();
    const notes=[];
    simIds={};
    let allowSplit=prefer!=='gen';
    if(allowSplit){
      allowSplit=await ensureSplit();
      if(!allowSplit){
        notes.push('讲义真题加载失败：'+(splitState.err||'未知原因')+'，本次全部用生成题；不影响讲义生成。');
      }else{
        const ss=SplitBank.stats?SplitBank.stats():null;
        if(ss) notes.push('讲义真题库已载入：'+ss.total+' 道，按学科「数学」与年级「'+(t.grade||sel.grade)+'」筛。');
      }
    }else{
      notes.push('模型配置里的优先题源是「生成题」，本次没有取讲义真题。');
    }

    const usedAll={};   /* 全局去重：同一讲内不重复，跨讲也尽量不重复 */
    let emptyBlocks=0,splitQ=0,genQ=0,noSplitBlocks=0;
    const simUsed={};   /* 真正进了讲义的兜底真题 */
    const t0=(window.performance&&performance.now)?performance.now():Date.now();

    const lectures=chosen.map(function(p,i){
      const grade=t.grade||sel.grade;
      const blocks=[];
      const used=[];
      p.mods.forEach(function(m){
        const wantEx=m.ex, wantLp=m.ex*m.lp;
        const cands=candidatesFor(m, grade, wantEx+wantLp, used.concat(Object.keys(usedAll)), allowSplit);
        const qsrc={};
        cands.forEach(function(x){ qsrc[x.q.id]=x.src; if(x.src==='split'&&simIds[x.q.id]) simUsed[x.q.id]=1; });
        cands.forEach(function(x){ used.push(x.q.id); usedAll[x.q.id]=1; });
        if(!cands.length) emptyBlocks++;
        if(allowSplit && !cands.some(function(x){ return x.src==='split'; })) noSplitBlocks++;
        /* 评审意见：「所有题目编排的时候都需要难度递增」。
           整块按难度升序，再按 例1 练1 练2 例2 练3 练4 的顺序贴标签：
           出题顺序就是难度顺序，同时保留「例题 + 紧跟它的练习」这个原有结构。 */
        const sorted=cands.slice().sort(diffAsc);
        const qids=sorted.map(function(x){ return x.q.id; });
        const labels=[];
        let exNo=0, lpNo=0;
        while(labels.length<qids.length){
          labels.push('例'+(++exNo));
          if(labels.length>=qids.length) break;
          for(let j=0;j<(m.lp||1)&&labels.length<qids.length;j++) labels.push('练'+(++lpNo));
        }
        qids.forEach(function(id){ if(qsrc[id]==='split') splitQ++; else genQ++; });
        if(qids.length) blocks.push({module:m.id,qids:qids,labels:labels,src:srcOfBlock(qsrc,qids),qsrc:qsrc});
      });

      /* 讲末两组：本讲各模块的题池合起来（真题优先），按难度分档，跳过已用 */
      const pool=[];
      p.mods.forEach(function(m){
        const cands=candidatesFor(m, grade, 40, used.concat(Object.keys(usedAll)), allowSplit);
        cands.forEach(function(x){ pool.push(x); });
      });
      pool.sort(function(a,b){ return a.q.difficulty-b.q.difficulty; });
      const mid=Math.floor(pool.length/2);
      const easy=pool.slice(0,mid).filter(function(x){ return x.q.difficulty<=3; });
      const hard=pool.slice(mid);   /* 升序：巩固题也要从易到难，不再倒着排 */
      const pickP=(easy.length?easy:pool).slice(0,p.practice||0);
      const pickC=hard.filter(function(x){ return pickP.indexOf(x)<0; }).slice(0,p.consolidate||0);
      if(pickP.length){
        const qsrc={}; pickP.forEach(function(x){ qsrc[x.q.id]=x.src; if(x.src==='split'&&simIds[x.q.id]) simUsed[x.q.id]=1; });
        pickP.forEach(function(x){ if(x.src==='split') splitQ++; else genQ++; usedAll[x.q.id]=1; });
        blocks.push({module:'@practice',sec:'练习题',qids:pickP.map(function(x){return x.q.id;}),labels:pickP.map(function(x,k){return '习题'+(k+1);}),src:srcOfBlock(qsrc,pickP.map(function(x){return x.q.id;})),qsrc:qsrc});
      }
      if(pickC.length){
        const qsrc={}; pickC.forEach(function(x){ qsrc[x.q.id]=x.src; if(x.src==='split'&&simIds[x.q.id]) simUsed[x.q.id]=1; });
        pickC.forEach(function(x){ if(x.src==='split') splitQ++; else genQ++; usedAll[x.q.id]=1; });
        blocks.push({module:'@consolidate',sec:'巩固题',qids:pickC.map(function(x){return x.q.id;}),labels:pickC.map(function(x,k){return '巩固'+(k+1);}),src:srcOfBlock(qsrc,pickC.map(function(x){return x.q.id;})),qsrc:qsrc});
      }

      return {id:Utils.uid('l'), title:`第${i+1}讲 ${p.title}`, blocks:blocks};
    });

    const totalQ=splitQ+genQ;
    const ms=Math.round(((window.performance&&performance.now)?performance.now():Date.now())-t0);
    const simQ=Object.keys(simUsed).length;
    notes.push('题目已按难度递增排列（每块从易到难，练习题在巩固题之前）。');
    if(simQ) notes.push('真题里有 '+simQ+' 道是「题干相似度」兜底匹配的（模块名/知识点关键词没命中），可能不完全贴合，可在编辑器里换掉。');
    if(noSplitBlocks) notes.push('有 '+noSplitBlocks+' 个模块没匹配到讲义真题（关键词/相似度都没命中），这些块用生成题补。');
    if(emptyBlocks) notes.push('有 '+emptyBlocks+' 个模块两个题源都没有题，块留空待补。');

    let h=null;
    try{
      const prefixEl=root.querySelector('#titlePrefix');
      const prefix=((prefixUser!==null?prefixUser:(prefixEl&&prefixEl.value))||'').trim()||'数学讲义';
      h=Store.addHandout({
        title:`${prefix}·讲义（${chosen.length}讲）`,
        textbookId:t.id, edition:t.edition, grade:t.grade, term:t.term, year:sel.year,
        status:'draft', lectures:lectures
      });
      /* 讲义上记下这次用的是什么题源（可选字段，导出端不读，不影响版式） */
      Store.updateHandout(h.id,{srcStats:{split:splitQ,gen:genQ,prefer:prefer}});
      lastGen={handoutId:h.id,title:h.title,lessons:chosen.length,total:totalQ,split:splitQ,gen:genQ,sim:simQ,prefer:prefer,ms:ms,notes:notes,
               rows:lectures.map(function(L,li){
                 let s=0,g=0;
                 L.blocks.forEach(function(b){
                   (b.qids||[]).forEach(function(id){ if(b.qsrc&&b.qsrc[id]==='split') s++; else if(b.qsrc) g++; });
                 });
                 return {no:li+1,title:L.title,q:s+g,split:s,gen:g};
               })};
    }catch(e){
      notes.push('写入讲义失败：'+((e&&e.message)||e));
      lastGen={handoutId:null,title:'',lessons:chosen.length,total:totalQ,split:splitQ,gen:genQ,sim:simQ,prefer:prefer,ms:ms,notes:notes,rows:[]};
      Utils.toast('生成失败：'+((e&&e.message)||e),'err');
    }finally{
      if(btn){ btn.disabled=false; btn.textContent='生成讲义框架'; }
    }

    renderResult(root);
    const splitNote=allowSplit?' · 真题 '+splitQ+' / 生成 '+genQ:' · 生成 '+genQ;
    Utils.toast(`已生成 ${chosen.length} 讲 / ${totalQ} 题${splitNote}`, totalQ?'ok':'err');
  }

  /* ---------- 生成结果区（留在此页，方便核对真题/生成题比例） ---------- */
  function renderResult(root){
    const box=root.querySelector('#genResult');
    if(!box) return;
    if(!lastGen){ box.innerHTML=''; return; }
    const g=lastGen;
    box.innerHTML=`
      <div class="card mt20" id="genResultCard">
        <div class="card-head"><div><div class="card-title">上次生成结果</div>
          <div class="card-sub">${Utils.esc(g.title||'（未写入）')} · ${g.lessons} 讲 / ${g.total} 题 · 用时 ${g.ms} ms</div></div>
          ${g.handoutId?`<button class="btn btn-primary btn-sm" id="openEditor">打开讲义编辑</button>`:''}</div>
        <div class="card-pad">
          <div class="row" style="gap:22px;flex-wrap:wrap">
            <span class="small">真题 <b class="up" id="cntSplitGen">${g.split}</b> 道${g.sim?'<span class="muted">（其中相似度兜底 '+g.sim+'）</span>':''}</span>
            <span class="small">生成 <b class="up" id="cntQGen">${g.gen}</b> 道</span>
            <span class="small muted">优先题源：${Utils.esc(preferLabel(g.prefer))}</span>
          </div>
          ${g.rows.length?`<div class="table-scroll mt12"><table class="table">
            <thead><tr><th style="width:56%">讲次</th><th>题量</th><th>真题</th><th>生成</th></tr></thead>
            <tbody>${g.rows.map(function(r){ return `<tr><td class="small">${Utils.esc(r.title)}</td><td class="small">${r.q}</td><td class="small">${r.split}</td><td class="small">${r.gen}</td></tr>`; }).join('')}</tbody>
          </table></div>`:''}
          ${g.notes.length?`<div class="notice notice-warn small mt12"><div>${g.notes.map(function(n){ return Utils.esc(n); }).join('<br>')}</div></div>`:''}
        </div>
      </div>`;
    const b=box.querySelector('#openEditor');
    if(b) b.onclick=function(){ App.navigate('editor',{handoutId:g.handoutId}); };
  }

  Modules.builder={render};
})();
