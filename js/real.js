/* ============ 真实接口接入 ============
   与旧工作台共用一套凭据：token 存在同域 sessionStorage 的 siyue_web_token，
   所以老师在旧站登录过，这里直接就是登录态，不用再登一次。
   数据只读：讲义库、题库、统计都走线上，编辑与导出仍用本地稿件。
*/
(function () {
  const API = '/miniapp/api';
  const TOKEN_KEY = 'siyue_web_token';
  const USER_KEY = 'siyue_web_user';

  /* token 优先读 localStorage：手机 app 的 webview 一关，sessionStorage 就没了，
     每次都要重新登录，谈不上「随时改」。旧站写进 sessionStorage 的照样认。 */
  function token() {
    try { return localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY) || ''; } catch (e) { return ''; }
  }
  function user() {
    try { return JSON.parse(localStorage.getItem(USER_KEY) || sessionStorage.getItem(USER_KEY) || 'null'); } catch (e) { return null; }
  }
  function setSession(t, u) {
    try {
      localStorage.setItem(TOKEN_KEY, t);
      sessionStorage.setItem(TOKEN_KEY, t);
      if (u) {
        localStorage.setItem(USER_KEY, JSON.stringify(u));
        sessionStorage.setItem(USER_KEY, JSON.stringify(u));
      }
    } catch (e) {}
  }
  function clear() {
    try {
      localStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(USER_KEY);
      localStorage.removeItem(USER_KEY);
    } catch (e) {}
  }

  class ApiError extends Error {
    constructor(message, status) { super(message); this.status = status; }
  }

  async function call(path, options) {
    const opt = options || {};
    const headers = Object.assign({ Accept: 'application/json' }, opt.headers || {});
    const t = token();
    if (t) headers.Authorization = 'Bearer ' + t;
    if (opt.body) headers['Content-Type'] = 'application/json';
    const res = await fetch(API + path, {
      method: opt.method || 'GET',
      headers,
      body: opt.body ? JSON.stringify(opt.body) : undefined,
      credentials: 'same-origin',
    });
    if (res.status === 401) { clear(); throw new ApiError('登录已过期，请重新登录', 401); }
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }
    if (!res.ok) throw new ApiError((data && (data.message || data.error)) || ('接口错误 ' + res.status), res.status);
    return data;
  }

  async function login(account, password) {
    const res = await fetch(API + '/auth/password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ account, password }),
      credentials: 'same-origin',
    });
    const data = await res.json().catch(() => null);
    if (!res.ok || !data || !data.token) {
      throw new ApiError((data && (data.message || data.error)) || '账号或密码不正确', res.status);
    }
    setSession(data.token, data.user);
    return data.user;
  }

  async function me() {
    if (!token()) return null;
    try { return await call('/me'); } catch (e) { if (e.status === 401) return null; throw e; }
  }

  async function logout() {
    clear();
    try { await fetch(API + '/auth/password', { method: 'DELETE', credentials: 'same-origin' }); } catch (e) {}
  }

  /* 讲义库：277 份上传讲义，按老师/班级/状态筛 */
  function handoutLibrary(params) {
    const p = params || {};
    const qs = new URLSearchParams();
    qs.set('page', p.page || 1);
    qs.set('pageSize', p.pageSize || 20);
    if (p.keyword) qs.set('keyword', p.keyword);
    if (p.status) qs.set('status', p.status);
    if (p.staffName) qs.set('staffName', p.staffName);
    return call('/handout-library?' + qs.toString());
  }

  /* 题库：公共题与上传题，带知识点标签 */
  function questionBank(params) {
    const p = params || {};
    const qs = new URLSearchParams();
    qs.set('page', p.page || 1);
    qs.set('pageSize', p.pageSize || 20);
    if (p.keyword) qs.set('keyword', p.keyword);
    if (p.grade) qs.set('grade', p.grade);
    if (p.tag) qs.set('tag', p.tag);
    return call('/material-question-bank?' + qs.toString());
  }

  /* 原稿库（拆讲来源） */
  function moduleLibrary(params) {
    const p = params || {};
    const qs = new URLSearchParams();
    qs.set('page', p.page || 1);
    qs.set('pageSize', p.pageSize || 24);
    if (p.keyword) qs.set('keyword', p.keyword);
    return call('/module-library/books?' + qs.toString());
  }

  function ready() { return !!token(); }

  window.Real = {
    ready, token, user, me, login, logout, call,
    handoutLibrary, questionBank, moduleLibrary,
    ApiError,
    /* 顶栏用户信息：登录后显示真实姓名与角色，未登录显示「未登录」 */
    label: function () {
      const u = user();
      if (u && u.name) return u.name + ' · ' + (u.role === 'admin' ? '管理员' : '教研');
      return token() ? '已登录' : '未登录';
    },
  };
})();
