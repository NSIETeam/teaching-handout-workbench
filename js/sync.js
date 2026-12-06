/* ============ 工作区草稿同步 ============
   讲义、设置、自己加的题以前只写 localStorage：手机上改完，电脑打开还是旧的；
   换台设备等于从头来。这里把整份工作区按 rev 存到服务端（批注服务的 /api/draft），
   本地先落盘保证不卡，随后防抖推上去；版本对不上就摆出两条路，不偷偷覆盖。

   - 载荷只带「会变的部分」：讲义、设置、非种子题（上传/AI 打标加的）、打标记录。
     题库 12 万条是构建产物，不进载荷。
   - 身份：带 Authorization: Bearer <siyue_web_token>；服务端按 token 派生 owner，
     各人各一份命名空间，同一个 'workspace' id 不会互相覆盖。
   - 首次同步只拉不推：服务端比本机新就采用线上那版（本机 dirty 则摆冲突）；
     只有本机确实更新才推。老浏览器第一次打开不会再拿旧稿强推线上。
   - 未登录（401）：状态变成「未登录 · 仅本机」，点击去登录，不再定时刷错误提示。
   - 冲突（409）：另一台先写过了，顶部出现一条提示，选「用线上」还是「用本机」。
   - 闲置 45s 拉一次，别的设备改过就悄悄换过来（本机没有未保存改动时）。
*/
window.DraftSync = (function () {
  var API = (function () {
    if (window.__DRAFT_API__) return String(window.__DRAFT_API__).replace(/\/+$/, '');
    try {
      var s = document.currentScript, all, i;
      if (!s || !s.src) {
        all = document.getElementsByTagName('script');
        for (i = all.length - 1; i >= 0; i--) {
          if (/(^|\/)sync\.js(\?|$)/.test(all[i].src || '')) { s = all[i]; break; }
        }
      }
      if (s && s.src) {
        var m = new URL(s.src, location.href).pathname.match(/^(.*)\/js\/sync\.js$/);
        if (m) return (m[1] || '') + '/api';
      }
    } catch (e) { /* 老内核没有 URL 构造器 */ }
    return '/api';
  })();

  var ID = 'workspace';
  var REV_KEY = 'tr_draft_rev';
  var DIRTY_KEY = 'tr_draft_dirty';
  var LOCAL_AT_KEY = 'tr_local_at';       /* 本机最后一次真正改动的时间（ms） */
  var TOKEN_KEY = 'siyue_web_token';      /* 与 js/real.js 共用同一份凭据 */

  var rev = parseInt(localStorage.getItem(REV_KEY) || '0', 10) || 0;
  var dirty = localStorage.getItem(DIRTY_KEY) === '1';
  var timer = null, busy = false, remote = null, status = 'idle', lastErr = '';
  var retry = 0, retryTimer = null;
  var failedToken = '';                   /* 401 时的 token，换 token 才重新尝试 */

  var TEXT = {
    idle: '本地', saving: '同步中', synced: '已同步',
    offline: '离线', conflict: '待处理', error: '同步失败',
    auth: '未登录 · 仅本机'
  };

  /* ---------- 身份 ---------- */
  function token() {
    try {
      if (window.Real && typeof Real.token === 'function') {
        var t = Real.token();
        if (t) return t;
      }
    } catch (e) { /* 忽略 */ }
    try {
      return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || '';
    } catch (e) { return ''; }
  }

  function openLogin() {
    /* 顶栏账号弹窗由 App.account 提供（它内部调 Real.login）；没有就提示 */
    try {
      if (window.App && typeof App.account === 'function') { App.account(); return; }
    } catch (e) { /* 落到下面的提示 */ }
    toast('请点顶栏的「未登录」登录后再同步', 'err');
  }

  function toast(msg, kind) {
    try { if (window.Utils && Utils.toast) Utils.toast(msg, kind); } catch (e) {}
  }

  /* ---------- 载荷 ---------- */
  function payload() {
    var s = window.Store ? Store.get() : null;
    if (!s) return null;
    var seed = (window.Seed && Seed.questions) || [];
    var isSeed = {};
    seed.forEach(function (q) { isSeed[q.id] = 1; });
    var extra = (s.questions || []).filter(function (q) { return !isSeed[q.id]; });
    return {
      v: 1,
      at: Date.now(),
      handouts: s.handouts || [],
      settings: s.settings || {},
      extra: extra,
      tagging: s.tagging || { runs: [], lastRun: null }
    };
  }

  function setRev(n) {
    rev = n | 0;
    try { localStorage.setItem(REV_KEY, String(rev)); } catch (e) {}
  }
  function setDirty(on) {
    dirty = !!on;
    try { on ? localStorage.setItem(DIRTY_KEY, '1') : localStorage.removeItem(DIRTY_KEY); } catch (e) {}
  }
  function markLocalWrite(at) {
    try { localStorage.setItem(LOCAL_AT_KEY, String(at || Date.now())); } catch (e) {}
  }
  /* 本机最后一次改动时间：Store 里有 updatedAt 就用它，否则用 tr_local_at，没有算 0 */
  function localWriteAt() {
    var s = window.Store ? Store.get() : null;
    if (s && (s.updatedAt != null)) {
      var n = typeof s.updatedAt === 'number' ? s.updatedAt
        : Date.parse(String(s.updatedAt).replace(' ', 'T'));
      if (isFinite(n) && n > 0) return n;
    }
    var v = parseInt(localStorage.getItem(LOCAL_AT_KEY) || '0', 10);
    return isFinite(v) && v > 0 ? v : 0;
  }
  /* 服务端那份的时间：优先载荷里的 at（写入方时钟），退回 updatedAt */
  function serverAt(d) {
    if (!d) return 0;
    var p = d.payload;
    if (p && typeof p.at === 'number' && p.at > 0) return p.at;
    if (d.updatedAt) {
      var n = Date.parse(String(d.updatedAt).replace(' ', 'T'));
      if (isFinite(n) && n > 0) return n;
    }
    return 0;
  }
  function serverEmpty(d) {
    return !d || (!d.rev && (d.payload === null || d.payload === undefined));
  }

  /* ---------- 状态显示 ---------- */
  function chip() {
    var el = document.getElementById('syncChip');
    if (el) return el;
    var foot = document.querySelector('.sidebar-foot');
    if (!foot) return null;
    el = document.createElement('button');
    el.id = 'syncChip';
    el.className = 'sync-chip';
    el.type = 'button';
    el.innerHTML = '<i></i><span>本地</span>';
    el.addEventListener('click', function () {
      if (status === 'conflict') { showConflict(); return; }
      if (status === 'auth') { openLogin(); return; }
      if (status === 'error' || status === 'offline') { push(true); return; }
      toast(dirty ? '还在同步，稍等' : '已是最新（rev ' + rev + '）', 'ok');
    });
    foot.appendChild(el);
    return el;
  }

  function setStatus(s, msg) {
    status = s;
    lastErr = msg || '';
    var el = chip();
    if (el) {
      el.dataset.state = s;
      var box = el.querySelector('span');
      if (box) box.textContent = TEXT[s] || s;
      el.title = msg || (s === 'synced' ? '变更已存到服务端，别的设备打开就是这一份'
        : s === 'auth' ? '未登录：改动只存在这台电脑，登录后会自动同步'
        : '');
    }
  }

  /* ---------- 冲突提示 ---------- */
  function showConflict() {
    var bar = document.getElementById('syncBar');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'syncBar';
      bar.className = 'sync-bar';
      bar.innerHTML =
        '<span class="sb-txt">另一台设备改过这份稿子</span>' +
        '<button class="btn btn-sm" data-sync="theirs">用线上版本</button>' +
        '<button class="btn btn-sm btn-primary" data-sync="mine">用本机版本</button>';
      document.body.appendChild(bar);
      bar.addEventListener('click', function (e) {
        var b = e.target.closest('[data-sync]');
        if (!b) return;
        if (b.dataset.sync === 'theirs') {
          if (remote) applyRemote(remote.payload);
          setRev(remote ? remote.rev : rev);
          setDirty(false);
          markLocalWrite(remote ? serverAt(remote) : 0);
          hideConflict();
          toast('已换成线上那一版', 'ok');
        } else {
          hideConflict();
          push(true);
        }
      });
    }
    bar.hidden = false;
    setStatus('conflict');
  }
  function hideConflict() {
    var bar = document.getElementById('syncBar');
    if (bar) bar.hidden = true;
    setStatus(dirty ? 'idle' : 'synced');
  }

  /* ---------- 网络 ---------- */
  function req(path, opt) {
    opt = opt || {};
    var h = {};
    if (opt.body) h['Content-Type'] = 'application/json';
    var t = token();
    if (t) h['Authorization'] = 'Bearer ' + t;
    return fetch(API + path, {
      method: opt.method || 'GET',
      headers: h,
      body: opt.body ? JSON.stringify(opt.body) : undefined,
      credentials: 'same-origin',
      cache: 'no-store'
    }).then(function (r) {
      return r.text().then(function (txt) {
        var d = null;
        try { d = txt ? JSON.parse(txt) : null; } catch (e) { d = null; }
        return { status: r.status, data: d };
      });
    });
  }

  function applyRemote(p) {
    if (!p || !window.Store) return;
    Store.hydrate(p);
    if (window.App && App.render) {
      try { App.render(); } catch (e) { location.reload(); }
    }
  }

  /* ---------- 推送 ---------- */
  function push(force) {
    /* 「用本机版本」= 就着线上那版的 rev 再写一次，等于强制覆盖 */
    if (force && remote && remote.rev) setRev(remote.rev);
    if (busy) { dirty = true; return; }
    var t = token();
    if (!t) {                       /* 未登录：不再匿名写，改动留在本机 */
      if (dirty) setStatus('auth');
      return;
    }
    var p = payload();
    if (!p) return;
    busy = true;
    setStatus('saving');
    req('/draft/' + ID, { method: 'PUT', body: { rev: rev, payload: p } })
      .then(function (r) {
        if (r.status === 401) {
          /* 凭据过期/未登录：停下，不要反复弹错。登录后（token 变了）再续 */
          failedToken = t;
          setDirty(true);
          setStatus('auth');
          return;
        }
        if (r.status === 409 && r.data && r.data.conflict) {
          remote = r.data;
          showConflict();
          return;
        }
        if (!r.status || r.status >= 400 || !r.data || r.data.ok !== true) {
          setDirty(true);
          setStatus('error', (r.data && r.data.error) || ('HTTP ' + r.status));
          scheduleRetry();
          toast('保存失败：改动还在本机，恢复网络后会自动重试', 'err');
          return;
        }
        setRev(r.data.rev);
        setDirty(false);
        markLocalWrite(p.at);
        remote = null;
        retry = 0;
        if (retryTimer) { clearTimeout(retryTimer); retryTimer = null; }
        setStatus('synced');
      })
      .catch(function (e) {
        setDirty(true);
        setStatus('offline', String(e && e.message || e));
        scheduleRetry();
      })
      .then(function () { busy = false; });
  }

  /* 弱网/切后台失败后自己再试几次，别等人再动一下才保存。
     未登录（auth）不重试：重试也是 401，只会刷屏。 */
  function scheduleRetry() {
    if (status === 'auth' || retry >= 6 || retryTimer) return;
    retry++;
    retryTimer = setTimeout(function () {
      retryTimer = null;
      if (dirty) push();
    }, 4000 * retry);
  }

  function touch() {
    setDirty(true);
    markLocalWrite(Date.now());
    setStatus('saving');
    if (timer) clearTimeout(timer);
    timer = setTimeout(function () { timer = null; push(); }, 700);
  }

  /* ---------- 拉取 ---------- */
  function pull(first) {
    if (!token()) { setStatus('auth'); return Promise.resolve(); }
    return req('/draft/' + ID).then(function (r) {
      if (r.status === 401) {
        failedToken = token();
        setStatus('auth');
        return;
      }
      var d = r.data;
      if (!d || d.ok !== true) throw new Error('接口不可用');
      onServer(d, first);
    }).catch(function (e) {
      if (status === 'auth') return;
      setStatus('offline', String(e && e.message || e));
    });
  }

  function onServer(d, first) {
    if (serverEmpty(d)) {
      /* 服务端还没有这份：本机有内容才推（登录后才有 owner，天然是写自己那份） */
      if (window.Store && (Store.hasLocal() || dirty) && payload()) {
        markLocalWrite();
        push(false);
      }
      return;
    }

    if (first) {
      /* 首次接服务端：只拉不推，比时间戳决定用谁的 */
      var sa = serverAt(d), la = localWriteAt();
      if (sa > la) {
        if (dirty) {                 /* 本机还有没推上去的改动：摆冲突，不静默覆盖 */
          remote = d;
          showConflict();
          return;
        }
        applyRemote(d.payload);
        setRev(d.rev);
        markLocalWrite(sa);
        setStatus('synced');
        toast('已用线上版本', 'ok');
        return;
      }
      if (la > sa) {                 /* 本机确实更新：才推 */
        setRev(d.rev);
        markLocalWrite();
        push(false);
        return;
      }
      /* 时间戳打平（多为 0，老浏览器没有 tr_local_at）：不算「本机更新」，
         所以不推；采用服务端那版，本机若有未推送改动则摆冲突而不是静默吞掉 */
      if (dirty) { remote = d; showConflict(); return; }
      applyRemote(d.payload);
      setRev(d.rev);
      markLocalWrite(sa);
      setStatus('synced');
      return;
    }

    if (d.rev > rev) {
      if (dirty) {                    /* 本机有没推上去的改动，别偷偷丢 */
        remote = d;
        showConflict();
        return;
      }
      applyRemote(d.payload);
      setRev(d.rev);
      markLocalWrite(serverAt(d));
      setStatus('synced');
      return;
    }
    if (d.rev === rev) { setStatus('synced'); return; }
    push(true);                       /* 本机 rev 更靠前（离线改过） */
  }

  /* ---------- 启动 ---------- */
  function boot() {
    chip();
    if (!token()) {
      /* 未登录：不动线上数据，本机照常用；点 chip 去登录 */
      setStatus('auth');
    } else {
      setStatus(dirty ? 'idle' : 'idle');
      pull(true);                     /* 首次同步只拉，不推 */
    }

    /* 空闲时看看别的设备有没有动静；auth 态下不刷请求，换 token 才续 */
    setInterval(function () {
      if (status === 'auth') {
        var t = token();
        if (t && t !== failedToken) { failedToken = ''; pull(true); }
        return;
      }
      if (document.visibilityState !== 'visible' || dirty || busy) return;
      req('/draft/' + ID).then(function (r) {
        if (r.status === 401) { failedToken = token(); setStatus('auth'); return; }
        var d = r.data;
        if (d && d.ok && d.rev > rev && !dirty) {
          applyRemote(d.payload);
          setRev(d.rev);
          markLocalWrite(serverAt(d));
          setStatus('synced');
          toast('已拉到另一台设备的修改', 'ok');
        }
      }).catch(function () {});
    }, 45000);

    /* 切到后台（手机切 app、锁屏）前先把改动推上去 */
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden' && dirty) push(true);
    });
    window.addEventListener('pagehide', function () { if (dirty) push(true); });
  }

  return {
    boot: boot, touch: touch, push: push,
    status: function () { return status; },
    rev: function () { return rev; },
    api: API
  };
})();
