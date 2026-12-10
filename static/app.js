// 세이의 폰 화면 스크립트.
// 왜 화면에 로직이 거의 없나: 호감도·기억·규칙은 전부 서버가 판단하고,
// 화면은 서버가 준 view 데이터를 그리기만 한다. 그래야 나중에 앱(모바일)으로 바꿔도 엔진은 그대로 쓴다.
{
  const IMG = '/static/img/';
  const DEBUG = new URLSearchParams(location.search).has('debug');  // 개발자 패널은 ?debug=1 일 때만
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => '&#' + c.charCodeAt(0) + ';');

  // 로그인 대신 브라우저마다 익명 아이디 하나
  let uid = null;
  try { uid = localStorage.getItem('sei-uid'); } catch (e) {}
  if (!uid) {
    uid = crypto.randomUUID ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2);
    try { localStorage.setItem('sei-uid', uid); } catch (e) {}
  }

  let view = null;
  let current = 'home';
  let shownMsgs = 0;     // 화면에 그린 메시지 수 (새 말풍선에만 등장 애니메이션)
  let seiCount = null;   // 세이 메시지 수 (늘어나면 알림 배너)
  let tlTab = 'all';
  let busy = false;      // 선택 보내는 중 중복 클릭 막기
  const liked = new Set();  // 좋아요는 화면에서만 (서버 상태 아님)

  async function api(path, body) {
    const res = await fetch(path, {
      method: body === undefined ? 'GET' : 'POST',
      headers: { 'Content-Type': 'application/json', 'X-User-Id': uid },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || res.statusText);
    }
    view = await res.json();
    render();
  }

  // ---------- 아이콘 ----------
  const svg = (d, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" ${extra}>${d}</svg>`;
  const I = {
    talk: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 4C7 4 3 7.1 3 11c0 2.4 1.6 4.6 4 5.9l-.9 3.3 3.8-2.4c.7.1 1.4.2 2.1.2 5 0 9-3.1 9-7s-4-7-9-7z"/></svg>',
    feed: svg('<rect x="4" y="4" width="16" height="16" rx="4.5"/><path d="M8 15l2.5-3 2 2.2L15 11l2 4z" fill="currentColor" stroke="none"/>'),
    tl: '@',
    memo: '',
    phone: svg('<path d="M6.5 3.5h3l1.5 4-2 1.3a10 10 0 0 0 6.2 6.2l1.3-2 4 1.5v3a2 2 0 0 1-2.2 2A16.5 16.5 0 0 1 4.5 5.7a2 2 0 0 1 2-2.2z" fill="currentColor" stroke="none"/>'),
    cam: svg('<path d="M4 8h3l2-2.5h6L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>'),
    photo: '<svg viewBox="0 0 24 24">' + ['#ff9f0a', '#ffd60a', '#30d158', '#64d2ff', '#0a84ff', '#bf5af2', '#ff375f', '#ff453a']
      .map((c, i) => `<ellipse cx="12" cy="7" rx="2.6" ry="5" fill="${c}" opacity=".85" transform="rotate(${i * 45} 12 12)"/>`).join('') + '</svg>',
    set: svg('<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M21.5 12h-3M5.5 12h-3M18.7 5.3l-2.1 2.1M7.4 16.6l-2.1 2.1M18.7 18.7l-2.1-2.1M7.4 7.4 5.3 5.3"/>'),
    music: svg('<path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5" fill="currentColor"/><circle cx="16.5" cy="16" r="2.5" fill="currentColor"/>'),
    web: svg('<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z" fill="currentColor"/>'),
    msg: '<svg viewBox="0 0 24 24"><path fill="currentColor" d="M12 4c-5 0-9 3.4-9 7.5 0 2.3 1.3 4.4 3.3 5.8L5.5 21l4-2.2c.8.2 1.6.2 2.5.2 5 0 9-3.4 9-7.5S17 4 12 4z"/></svg>',
    weather: svg('<circle cx="9" cy="9" r="3.5" fill="#ffd60a" stroke="none"/><path d="M8 19h9a3.5 3.5 0 0 0 0-7 5 5 0 0 0-9.5 1.5A2.8 2.8 0 0 0 8 19z" fill="#fff" stroke="none"/>'),
    map: svg('<path d="M12 21s-6-5.5-6-10a6 6 0 0 1 12 0c0 4.5-6 10-6 10z" fill="currentColor" stroke="none"/><circle cx="12" cy="11" r="2.2" fill="#fff" stroke="none"/>'),
    clock: svg('<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>'),
    heart: svg('<path d="M12 21s-7.5-4.6-9.5-9.2C1 8.4 3.2 5 6.6 5c2 0 3.6 1.1 4.4 2.6h2C13.8 6.1 15.4 5 17.4 5 20.8 5 23 8.4 21.5 11.8 19.5 16.4 12 21 12 21z"/>'),
    comment: svg('<path d="M21 12a8.5 8.5 0 0 1-12.6 7.4L3 21l1.6-5.2A8.5 8.5 0 1 1 21 12z"/>'),
    share: svg('<path d="M21 3 10 14M21 3l-7 18-4-7-7-4z"/>'),
    save: svg('<path d="M6 3h12v18l-6-4.5L6 21z"/>'),
    more: svg('<circle cx="5" cy="12" r="1.2" fill="currentColor"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/><circle cx="19" cy="12" r="1.2" fill="currentColor"/>'),
    home: svg('<path d="M3 11 12 3l9 8v10h-6v-6H9v6H3z"/>'),
    search: svg('<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>'),
    plus: svg('<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><path d="M12 8v8M8 12h8"/>'),
    reel: svg('<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><path d="M3.5 8.5h17M9 3.5l3 5M14 3.5l3 5M10.5 12v5l4-2.5z"/>'),
    user: svg('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    bell: svg('<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 20a2 2 0 0 0 4 0"/>'),
    mail: svg('<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/>'),
    reply: svg('<path d="M21 12a8.5 8.5 0 0 1-12.6 7.4L3 21l1.6-5.2A8.5 8.5 0 1 1 21 12z"/>'),
    rt: svg('<path d="M7 7h10v5M17 17H7v-5M4 10l3-3 3 3M14 14l3 3 3-3"/>'),
    views: svg('<path d="M5 20V12M10 20V6M15 20v-9M20 20V9"/>'),
    lock: '<svg viewBox="0 0 24 24" width="16" height="16"><rect x="5" y="10.5" width="14" height="10" rx="2.5" fill="#ffd60a"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" fill="none" stroke="#ffd60a" stroke-width="2.2"/></svg>',
  };

  // 홈 화면 앱. open = 실제로 열리는 앱, 나머지는 '세이가 잠가둔 앱'
  const APPS = [
    { open: 'talk', name: '톡', cls: 'ic-talk', ico: I.talk },
    { open: 'feed', name: '피드', cls: 'ic-feed', ico: I.feed },
    { open: 'timeline', name: '타임라인', cls: 'ic-tl', ico: I.tl },
    { open: 'memo', name: '메모', cls: 'ic-memo', ico: I.memo },
    { name: '사진', cls: 'ic-photo', ico: I.photo },
    { name: '카메라', cls: 'ic-cam', ico: I.cam },
    { name: '날씨', cls: 'ic-weather', ico: I.weather },
    { name: '지도', cls: 'ic-map', ico: I.map },
    { name: '시계', cls: 'ic-clock', ico: I.clock },
    { name: '설정', cls: 'ic-set', ico: I.set },
  ];
  const DOCK = [
    { name: '전화', cls: 'ic-phone', ico: I.phone },
    { name: '웹', cls: 'ic-web', ico: I.web },
    { name: '메시지', cls: 'ic-msg', ico: I.msg },
    { name: '음악', cls: 'ic-music', ico: I.music },
  ];
  const appBtn = (a) => `<button class="ico-btn" ${a.open ? `data-open="${a.open}"` : `data-locked="${a.name}"`}>
    <span class="app-ico ${a.cls}">${a.ico}</span><span>${a.name}</span>${a.open ? `<em class="badge" data-badge="${a.open}"></em>` : ''}</button>`;
  $('icons').innerHTML = APPS.map(appBtn).join('');
  $('dock').innerHTML = DOCK.map(appBtn).join('');
  const tabbar = (names) => names.map(([ico, label]) => `<button class="ib tap" data-locked="${label}">${I[ico]}</button>`).join('');
  $('feed-tabs').innerHTML = tabbar([['home', '홈'], ['search', '검색'], ['plus', '새 게시물'], ['reel', '릴스'], ['user', '프로필']]);
  $('tl-tabs').innerHTML = tabbar([['home', '홈'], ['search', '검색'], ['bell', '알림'], ['mail', '쪽지']]);

  // ---------- 다이나믹 아일랜드 토스트 ----------
  // 왜: 안 되는 버튼을 눌렀을 때 아무 반응이 없으면 '고장'처럼 보인다.
  //     실제 폰처럼 아일랜드가 늘어나며 이유를 말해주면 '잠긴 앱'이라는 설정으로 읽힌다.
  let islandTimer;
  function toast(text, icon = I.lock) {
    $('island-ico').innerHTML = icon;
    $('island-txt').textContent = text;
    $('island').classList.add('open');
    clearTimeout(islandTimer);
    islandTimer = setTimeout(() => $('island').classList.remove('open'), 1800);
  }
  function nudge(el) {
    el.classList.remove('shake');
    void el.offsetWidth;  // 애니메이션 다시 시작
    el.classList.add('shake');
  }

  let bannerTimer;
  function banner(text) {
    $('banner-txt').textContent = text;
    $('banner').classList.add('show');
    clearTimeout(bannerTimer);
    bannerTimer = setTimeout(() => $('banner').classList.remove('show'), 3500);
  }

  // ---------- 앱 전환 ----------
  function open(app) {
    $('banner').classList.remove('show');
    current = app;
    document.querySelectorAll('.app-view').forEach((v) => v.classList.toggle('on', v.id === 'v-' + app));
    $('screen').dataset.app = app;
    shownMsgs = 0;
    if (app !== 'home') api('/api/read', { app }).catch(() => {});
    else render();
  }

  // ---------- 그리기 ----------
  let reading = false;
  function render() {
    if (!view) return;
    // 앱을 보고 있는 동안 새로 도착한 것도 읽음 처리 (안 하면 홈에 나갔을 때 뱃지가 남는다)
    if (current !== 'home' && view.unread[current] > 0 && !reading) {
      reading = true;
      api('/api/read', { app: current }).catch(() => {}).finally(() => { reading = false; });
    }
    $('clock').textContent = view.clock;
    notifyNew();
    renderHome();
    if (DEBUG) renderEngine();
    if (current === 'talk') renderTalk();
    if (current === 'feed') renderFeed();
    if (current === 'timeline') renderTimeline();
    if (current === 'memo') renderMemo();
  }

  function notifyNew() {
    const sei = view.messages.filter((m) => m.from === 'sei');
    if (seiCount !== null && sei.length > seiCount && current !== 'talk') banner(sei[sei.length - 1].text);
    seiCount = sei.length;
  }

  function renderHome() {
    document.querySelectorAll('[data-badge]').forEach((b) => {
      const n = view.unread[b.dataset.badge] || 0;
      b.textContent = n > 9 ? '9+' : n;
      b.classList.toggle('on', n > 0 && current !== b.dataset.badge);
    });
    if (view.feed[0]) $('w-photo').src = IMG + view.feed[0].image;
    $('w-status').textContent = '세이 · ' + view.status;
  }

  function renderTalk() {
    $('talk-status').textContent = view.status;
    const ms = view.messages;
    let html = '<div class="day">오늘</div>';
    let i = 0;
    const cls = (k) => (shownMsgs && k >= shownMsgs ? ' new' : '');
    while (i < ms.length) {
      if (ms[i].from === 'me') {
        html += `<div class="me-line${cls(i)}"><span class="t">${esc(ms[i].clock)}</span><div class="b">${esc(ms[i].text)}</div></div>`;
        i++;
        continue;
      }
      // 세이가 연달아 보낸 말풍선은 프사 하나에 묶는다 (실제 메신저처럼)
      let j = i;
      while (j < ms.length && ms[j].from === 'sei') j++;
      const group = ms.slice(i, j);
      html += `<div class="grp"><img class="pf" src="${IMG + esc(view.character.avatar)}" alt=""><div><div class="nm">${esc(view.character.name)}</div>`
        + group.map((m, k) => `<div class="line${cls(i + k)}"><div class="b">${esc(m.text)}</div>${k === group.length - 1 ? `<span class="t">${esc(m.clock)}</span>` : ''}</div>`).join('')
        + '</div></div>';
      i = j;
    }
    if (view.typing) html += '<div class="typing"><i></i><i></i><i></i></div>';
    else if (view.next_reply_in !== null && view.next_reply_in > 10) {
      const mins = Math.max(1, Math.round(view.next_reply_in / 60));
      const when = mins >= 60 ? `약 ${Math.round(mins / 60)}시간 뒤` : `약 ${mins}분 뒤`;
      html += `<div class="notice">세이는 지금 ${esc(view.status.split(' · ')[0])} · 답장은 ${when}</div>`;
    }
    const box = $('msgs');
    if (box.dataset.html !== html) {
      box.innerHTML = html;
      box.dataset.html = html;
      box.scrollTop = box.scrollHeight;  // 새 말풍선이 오면 맨 아래로
    }
    shownMsgs = ms.length;

    // 보낼 말 고르기: 세이 질문에 대한 답(choices) 또는 내가 꺼낼 화제(topics)
    const opts = view.choices || (view.can_start ? view.topics : []);
    const kind = view.choices ? 'choose' : 'start';
    const quick = $('quick');
    const key = kind + opts.join('|');
    if (quick.dataset.key !== key) {
      quick.dataset.key = key;
      quick.innerHTML = opts.length
        ? `<h5>${view.choices ? '답장 고르기' : '먼저 말 걸기'}</h5>` + opts.map((c, k) => `<button class="chip" data-${kind}="${k}">${esc(c)}</button>`).join('')
        : '';
      quick.classList.toggle('on', opts.length > 0);
    }
    $('send').classList.toggle('ready', opts.length > 0);
    $('hint').textContent = opts.length ? '위에서 보낼 말을 골라요'
      : view.typing ? '세이가 입력 중…'
      : view.next_reply_in !== null ? '답장 기다리는 중'
      : '지금은 할 말이 없어요. 나중에 다시';
  }

  function renderFeed() {
    const c = view.character;
    const stories = [['내 스토리', null], [c.handle, c.avatar], ['teammate_10', 'hero.jpg'], ['club_fc', 'night.jpg'], ['sei_daily', null]];
    let html = '<div class="stories">' + stories.map(([n, img]) =>
      `<button class="story tap" data-locked="스토리"><div class="ring">${img ? `<img src="${IMG + esc(img)}" alt="">` : '<i></i>'}</div>${esc(n)}</button>`).join('') + '</div>';
    html += view.feed.map((p, k) => `<article class="post">
      <div class="post-h"><div class="ring"><img src="${IMG + esc(c.avatar)}" alt=""></div><div><b>${esc(c.handle)}${k === 0 && view.feed.length > 1 ? '<span class="new-tag">NEW</span>' : ''}</b><small>합숙소</small></div><button class="ib tap more" data-locked="더보기">${I.more}</button></div>
      <img class="pimg" src="${IMG + esc(p.image)}" alt="" data-like="${esc(p.id)}">
      <div class="acts"><button class="ib tap like ${liked.has(p.id) ? 'on' : ''}" data-like="${esc(p.id)}">${I.heart}</button><button class="ib tap" data-locked="댓글">${I.comment}</button><button class="ib tap" data-locked="공유">${I.share}</button><button class="ib tap save" data-locked="저장">${I.save}</button></div>
      <div class="cap"><b>좋아요 ${(Number(p.likes) + (liked.has(p.id) ? 1 : 0)).toLocaleString()}개</b><br><b>${esc(c.handle)}</b> ${esc(p.text)}<br><span class="g">댓글 모두 보기</span></div>
    </article>`).join('');
    const box = $('feed');
    if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  }

  function renderTimeline() {
    // 팔로잉 탭 = 세이 본인 + 팀 동료 글만
    const list = tlTab === 'all' ? view.timeline : view.timeline.filter((t) => t.author === 'sei' || t.author === 'teammate');
    const html = list.map((t) => `<div class="tw">
      ${t.avatar ? `<img class="av" src="${IMG + esc(t.avatar)}" alt="">` : `<div class="av">${esc(t.name[0])}</div>`}
      <div style="flex:1;min-width:0"><div class="n"><b>${esc(t.name)}</b> <span>@${esc(t.handle)}</span></div>
      <p>${esc(t.text)}</p>${t.image ? `<img class="im" src="${IMG + esc(t.image)}" alt="">` : ''}
      <div class="m">
        <button class="tap" data-locked="답글">${I.reply}${Number(t.stats[0]).toLocaleString()}</button>
        <button class="tap" data-locked="재게시">${I.rt}${Number(t.stats[1]).toLocaleString()}</button>
        <button class="tap ${liked.has(t.id) ? 'liked' : ''}" data-like="${esc(t.id)}">${I.heart}${(Number(t.stats[2]) + (liked.has(t.id) ? 1 : 0)).toLocaleString()}</button>
        <button class="tap" data-locked="조회수">${I.views}${Number(t.stats[3]).toLocaleString()}</button>
      </div></div></div>`).join('');
    const box = $('timeline');
    if (box.dataset.html !== html) { box.innerHTML = html; box.dataset.html = html; }
  }

  function renderMemo() {
    const mems = view.memo.filter((m) => m.kind === 'memory');
    const notes = view.memo.filter((m) => m.kind === 'note');
    let html = `<h3>매니저</h3><div class="date">${esc(view.clock)} · 나만 보는 메모</div>`;
    if (!view.memo.length) html += '<div class="empty">아직 아는 게 없음</div>';
    if (mems.length) html += '<h4>알게 된 거</h4>' + mems.map((m) => `<div class="ck"><i></i><span>${esc(m.text)}</span></div>`).join('');
    if (notes.length) html += '<h4>할 거</h4>' + notes.map((m) => `<div class="ck todo"><i></i><span>${esc(m.text)}</span></div>`).join('');
    $('memo').innerHTML = html;
  }

  function renderEngine() {
    const d = view.debug;
    $('d-aff').textContent = d.affection;
    $('d-aff-bar').style.width = d.affection + '%';
    $('d-mood').textContent = d.mood;
    $('d-slot').textContent = d.slot + ' · ' + view.clock;
    $('d-flags').innerHTML = `<span class="tag hi">${esc(d.scene || '대화 없음')}</span>` + d.flags.map((f) => `<span class="tag">${esc(f)}</span>`).join('');
    const mem = Object.entries(d.memories);
    $('d-mem').innerHTML = mem.length ? mem.map(([k, v]) => `<span class="tag">${esc(k)}: ${esc(v)}</span>`).join('') : '<span class="small">없음</span>';
    $('d-rules').innerHTML = d.rules.length ? d.rules.slice().reverse().map((r) => `<li>${esc(r.clock)} · ${esc(r.rule)}</li>`).join('') : '<li>아직 없음</li>';
    $('d-next').textContent = `본 장면 ${d.seen} / ${d.total_scenes}` + (view.next_reply_in ? ` · 다음 답장까지 ${view.next_reply_in}초` : '');
  }

  // ---------- 이벤트 ----------
  function send(path, index, btn) {
    if (busy) return;
    busy = true;
    btn.classList.add('pressed');
    $('quick').classList.remove('on');
    $('quick').dataset.key = '';
    api(path, { index }).catch((err) => toast(err.message, '')).finally(() => { busy = false; });
  }

  document.addEventListener('click', (e) => {
    const t = e.target;
    const o = t.closest('[data-open]');
    if (o) return open(o.dataset.open);
    const lk = t.closest('[data-locked]');
    if (lk) { nudge(lk); return toast(`${lk.dataset.locked} · 세이가 잠가둔 기능`); }
    const c = t.closest('[data-choose]');
    if (c) return send('/api/talk/choose', Number(c.dataset.choose), c);
    const s = t.closest('[data-start]');
    if (s) return send('/api/talk/start', Number(s.dataset.start), s);
    const like = t.closest('[data-like]');
    if (like) {
      // 사진 더블탭 대신 한 번 탭으로도 좋아요 (데스크톱 클릭 고려)
      const id = like.dataset.like;
      liked.has(id) && like.tagName === 'BUTTON' ? liked.delete(id) : liked.add(id);
      return current === 'feed' ? renderFeed() : renderTimeline();
    }
    const tab = t.closest('[data-tl]');
    if (tab) {
      tlTab = tab.dataset.tl;
      document.querySelectorAll('[data-tl]').forEach((b) => b.classList.toggle('on', b === tab));
      return renderTimeline();
    }
    if (t.closest('#field') || t.closest('#send')) {
      // 자유 입력은 없다: 대신 고를 수 있는 말이 있으면 그쪽을 반짝여서 알려준다
      const q = $('quick');
      if (q.classList.contains('on')) { q.classList.remove('pulse'); void q.offsetWidth; q.classList.add('pulse'); }
      else { nudge($('field')); toast($('hint').textContent, ''); }
      return;
    }
    const a = t.closest('[data-adv]');
    if (a) return api('/api/debug/advance', { minutes: Number(a.dataset.adv) }).catch(() => {});
  });

  if (DEBUG) {
    $('engine').hidden = false;
    $('reset').addEventListener('click', () => { open('home'); seiCount = null; api('/api/reset', {}).catch(() => {}); });
  }

  // 화면이 작으면 기기 전체를 비율 그대로 줄인다
  const fit = () => {
    const s = Math.min(1, (innerHeight - 32) / 876, (innerWidth - (DEBUG ? 360 : 24)) / 417);
    $('device').style.setProperty('--scale', s.toFixed(3));
  };
  addEventListener('resize', fit);
  fit();

  // 답장 도착/선톡/새 게시물을 보려고 2초마다 화면 갱신
  // (WebSocket 대신 폴링: 서버가 연결을 들고 있지 않아도 되고, 무료 호스팅이 잠들었다 깨도 그대로 이어진다)
  const poll = () => api('/api/view').catch(() => {});
  poll();
  setInterval(poll, 2000);
}
