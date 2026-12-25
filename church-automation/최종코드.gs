/**
 * 녹번와드 성찬식 자동화 — 이 파일 하나를 Code.gs 에 통째로 붙여넣으세요.
 *
 * 실행 메뉴에 보이는 함수
 *  · 자동실행설치        처음 한 번: 매주 월 9시 아젠다 / 월 10시 말씀 안내 / 매달 25일 반주표 예약
 *  · 이번주아젠다만들기   「성찬식 아젠다」 문서 맨 위에 이번 주 칸 추가 (이미 있으면 값만 다시 맞춤)
 *  · 시트수정반영         (자동) 감독단 시트의 성찬식 탭을 고치면, 이미 만들어 둔 그 주 아젠다 칸도 바로 고침
 *  · 다음주아젠다만들기 · 다다음주아젠다만들기   미리 만들어 보기
 *  · 말씀안내보내기       (자동) NOTICE_WEEKS 주 뒤 주제 안내 + REMIND_WEEKS 리마인드 → 메일 + 내 카톡
 *  · 주제안내_1주뒤 ~ 주제안내_6주뒤     원하는 주의 말씀·기도 부탁 문구만 지금 바로 받기
 *  · 리마인드_이번주 ~ 리마인드_6주뒤    원하는 주의 리마인드 문구만 지금 바로 받기
 *  · 반주표보내기         다음 달 지휘·반주·찬송표 이미지 → 메일
 *  · 새찬송가안내보내기   (자동) 매달 셋째 주일 며칠 전, 장로정원회·상호부조회 톡방에 올릴 새로운 찬송가 안내 → 메일 + 내 카톡
 *  · 새찬송가안내_이번주 · 새찬송가안내_다음3째주   새로운 찬송가 안내를 지금 바로 받아 보기
 *       (악보 PDF·음원·링크는 교회 홈페이지에서 번호로 자동으로 찾아 첨부)
 *  · 찬송가파일받기       HYMN_LOOKUP 번호의 악보 PDF·음원·링크를 메일로 받기
 *  · 사회양식보내기       (자동) 매주 토요일 아침, 다음 날 성찬식 사회 양식(감리·지휘·반주·찬송·기도·말씀·광고)을 메일로
 *  · 사회양식_이번주 · 사회양식_다음주   사회 양식을 지금 바로 받아 보기
 *  · 순서표보내기_다음분기 · 순서표보내기_이번분기   '주일 예배 순서표' 이미지 → 메일
 *       (자동: 2·5·8·11월 28일에 다음 분기 순서표)
 *  · 순서표보내기_다음2개월 · 순서표보내기_이번2개월   2개월 단위 '주일 예배 순서표' 이미지 → 메일
 *       (자동: 1·3·5·7·9·11월 28일에 다음 2개월 순서표 — 예: 11월 28일 → 다음 해 1~2월)
 *  · 내년순서표만들기     감독단 시트에 내년 순서표 초안 탭 (작년 횟수·주기 그대로, 셋째 주 새로운 찬송가)
 *  · 카톡로그인주소 → 카톡연결   카카오톡 '나에게 보내기' 연결 (처음 한 번)
 */
const SOURCE_URL = '여기에 감독단 시트 주소';
const AGENDA_URL = '여기에 성찬식 아젠다 문서 주소';

const SCHEDULE_TAB = '{년}년 성찬식';     // {년} → 2026, 2027 …
const HYMN_FORMAT = '{번호}장 {제목}';
const USE_TITLES = true;                  // 이름 뒤 형제님/자매님
const ROSTERS = [
  { tab: '장로정원회', title: '형제님' },
  { tab: '상호부조회', title: '자매님' },
  { tab: '청년독신성인', genderCol: '성별' },
];

// [이름표, 값] — 아젠다에서 이 이름표로 시작하는 줄·표 칸의 값을 바꿈
const AGENDA_LINES = [
  ['감리:', m => m.presiding],
  ['지휘:', m => person_(m.chorister, '자매님')],   // 명단에 없으면 '자매님'
  ['사회:', m => person_(m.conducting)],
  ['반주:', m => person_(m.organist, '자매님')],
  ['개회찬송:', m => m.hymns.openingHymn],
  ['개회기도:', m => person_(m.openingPrayer)],
  ['성찬찬송:', m => m.hymns.sacramentHymn],
  ['말씀:', m => m.speakers.map(s => person_(s)).join(', ')],
  ['회중찬송:', m => m.hymns.restHymn],
  ['마지막 연사 말씀:', m => person_(m.lastSpeaker)],
  ['마지막 말씀:', m => person_(m.lastSpeaker)],
  ['폐회찬송:', m => m.hymns.closingHymn],
  ['폐회기도:', m => person_(m.closingPrayer)],
];
const KEEP_IF_EMPTY = ['감리:'];                      // 시트에 없으면 지난주 값 유지
const AGENDA_SECTIONS = ['광고', '스테이크 행사', '와드 행사'];
const SECTION_RE = /^\d{1,2}\.\d{1,2}\s.*성찬식/;     // '10.18 녹번와드 성찬식'
const SEPARATOR_RE = /^-{3,}$/;
const FAST_REMOVE_RE = /^(회중찬송:|마지막.*말씀:)/;     // 금식간증 주에 빼는 줄

// ───────── 실행 함수 ─────────

/** 처음 한 번 실행: 자동 실행 예약 전부 (예전 예약은 지우고 새로 만듦) */
function 자동실행설치() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger('이번주아젠다만들기').timeBased().onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(9).create();
  ScriptApp.newTrigger('말씀안내보내기').timeBased().onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(10).create();
  ScriptApp.newTrigger('반주표보내기').timeBased().onMonthDay(25).atHour(9).create();
  ScriptApp.newTrigger('분기순서표자동발송').timeBased().onMonthDay(28).atHour(9).create();
  ScriptApp.newTrigger('두달순서표자동발송').timeBased().onMonthDay(28).atHour(9).create();
  ScriptApp.newTrigger('시트수정반영').forSpreadsheet(fileId_(SOURCE_URL)).onEdit().create();
  ScriptApp.newTrigger('새찬송가안내보내기').timeBased().everyDays(1).atHour(11).create();
  ScriptApp.newTrigger('사회양식보내기').timeBased().onWeekDay(HOST_SEND_DAY).atHour(HOST_SEND_HOUR).create();
  console.log('예약 완료\n· 매주 월 9시: 이번주아젠다만들기\n· 매주 월 10시: 말씀안내보내기 (메일 + 카톡)\n· 매달 25일 9시: 반주표보내기'
    + '\n· 2·5·8·11월 28일 9시: 다음 분기 주일 예배 순서표'
    + '\n· 1·3·5·7·9·11월 28일 9시: 다음 2개월 주일 예배 순서표'
    + '\n· 감독단 시트 성찬식 탭 수정 → 그 주 아젠다 칸 바로 반영'
    + '\n· 매주 토요일 ' + HOST_SEND_HOUR + '시: 다음 날 성찬식 사회 양식'
    + '\n· 매일 11시 확인: 매달 셋째 주일 ' + NEW_HYMN_SEND_DAYS_BEFORE + '일 전에 새로운 찬송가 안내');
}

/** 테스트용: 다음 주일 아젠다를 지금 바로 만들기 (일요일에 실행하면 7일 뒤 주일) */
function 다음주아젠다만들기() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  이번주아젠다만들기(d);
}

/** 테스트용: 다다음 주일 아젠다 만들기 (미리 만들어 둬도 그 주 월요일에 값만 다시 맞춤) */
function 다다음주아젠다만들기() {
  const d = new Date();
  d.setDate(d.getDate() + 8);
  이번주아젠다만들기(d);
}

/** 이번 주 주일 아젠다 추가 (이미 있으면 순서 값만 다시 맞춤) */
function 이번주아젠다만들기(base) {
  // 자동 실행 때는 날짜가 아닌 '실행 정보'가 들어오므로, 날짜일 때만 기준일로 사용
  const sunday = upcomingSunday_(base instanceof Date ? base : new Date());
  const label = fmt_(sunday, 'M/d');
  const m = getMeeting_(sunday);
  if (!m) return report_(`[확인 필요] ${label} 아젠다 생략`, `감독단 시트에서 ${label} 줄을 찾지 못했습니다.`);
  if (m.special) return console.log(`${label} ${m.special} — 아젠다 생략`);

  const doc = DocumentApp.openById(fileId_(AGENDA_URL));
  const result = insertSection_(doc.getBody(), m);
  doc.saveAndClose();
  report_(`[아젠다] ${label} 성찬식 ${result === 'added' ? '추가' : '다시 맞춤'}`,
    result === 'added'
      ? `${label} 칸을 문서 맨 위에 추가했습니다.\n감리(지난주 값 유지)·광고·행사를 확인해 주세요.`
      : `${label} 칸의 순서 값을 시트에 맞췄습니다. (광고 등은 그대로)`,
    doc.getUrl());
}

/** 감독단 시트를 고칠 때마다 자동 실행 (자동실행설치가 예약)
 *  고친 줄의 주일 칸이 아젠다 문서에 이미 있으면 그 칸 값만 다시 맞춤 (광고·행사는 그대로)
 *  아직 없는 주는 그냥 둠 → 그 주 월요일에 최신 내용으로 만들어짐 */
function 시트수정반영(e) {
  if (!e || !e.range) return console.log('시트를 고칠 때 자동으로 실행되는 함수입니다. (직접 실행할 필요 없음)');
  const sheet = e.range.getSheet();
  const year = (sheet.getName().match(/^(\d{4})년 성찬식$/) || [])[1];   // '2026년 성찬식' 탭만 ('(초안)' 탭은 제외)
  if (!year) return;

  const values = sheet.getDataRange().getValues();
  const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '날짜'));
  if (hr < 0) return;
  const dateCol = values[hr].findIndex(v => String(v).trim() === '날짜');
  const sundays = [];
  for (let r = e.range.getRow(); r <= e.range.getLastRow(); r++) {
    const md = r - 1 > hr && values[r - 1] ? monthDay_(values[r - 1][dateCol]) : '';
    if (md) sundays.push(new Date(Number(year), Number(md.slice(0, 2)) - 1, Number(md.slice(3))));
  }
  if (!sundays.length) return;

  const lock = LockService.getScriptLock();
  if (!lock.tryLock(30000)) return console.log('다른 반영이 진행 중이라 건너뜀');
  try {
    const doc = DocumentApp.openById(fileId_(AGENDA_URL));
    const body = doc.getBody();
    const done = sundays.filter(sunday => refreshSection_(body, sunday)).map(d => fmt_(d, 'M/d'));
    doc.saveAndClose();
    console.log(done.length ? `아젠다 ${done.join(', ')} 칸을 시트에 맞췄습니다.` : '아젠다에 아직 없는 주라서 건너뜀');
  } finally {
    lock.releaseLock();
  }
}

/** 아젠다 문서 전체에서 그 주일 칸을 찾아 값만 다시 맞춤 — 찾으면 true */
function refreshSection_(body, sunday) {
  const m = getMeeting_(sunday);
  if (!m || m.special) return false;
  const P = DocumentApp.ElementType.PARAGRAPH;
  const text = el => (el.getType() === P ? el.asParagraph().getText().trim() : '');
  for (let i = 0; i < body.getNumChildren(); i++) {
    const s = text(body.getChild(i));
    if (!SECTION_RE.test(s) || !s.startsWith(fmt_(sunday, 'MM.dd'))) continue;
    const section = collectSection_(body, i);
    fillSection_(section, m);
    ensureBullets_(body, section, section);
    return true;
  }
  return false;
}

function report_(subject, text, link) {
  console.log(subject + '\n' + text);
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(), subject, text + (link ? '\n\n' + link : ''));
}

// ───────── 아젠다 문서 ─────────

function insertSection_(body, m) {
  const P = DocumentApp.ElementType.PARAGRAPH;
  const T = DocumentApp.ElementType.TABLE;
  const text = el => (el.getType() === P ? el.asParagraph().getText().trim() : '');
  const n = body.getNumChildren();

  let start = -1;
  for (let i = 0; i < n; i++) if (SECTION_RE.test(text(body.getChild(i)))) { start = i; break; }
  if (start < 0) throw new Error("아젠다 문서에서 'MM.DD … 성찬식' 제목을 찾지 못했습니다.");

  // 같은 날짜 칸이 위쪽 몇 주 안에 이미 있으면 (미리 만들어 둔 경우 포함) 그 칸의 값만 다시 맞춤
  for (let i = start, seen = 0; i < n && seen < 6; i++) {
    const s = text(body.getChild(i));
    if (!SECTION_RE.test(s)) continue;
    seen++;
    if (s.startsWith(fmt_(m.sunday, 'MM.dd'))) {
      const existing = collectSection_(body, i);
      fillSection_(existing, m);
      ensureBullets_(body, existing, existing);
      return 'updated';
    }
  }

  // 복사할 칸: '회중찬송:'·'마지막 … 말씀:' 줄까지 다 있는 가장 최근 칸 (금식간증 칸은 줄이 빠져 있음)
  const complete = sec => {
    const lines = sec.map(text);
    return lines.some(s => s.startsWith('회중찬송:')) && lines.some(s => /^마지막.*말씀:/.test(s));
  };
  let section = collectSection_(body, start);
  for (let i = start + 1, seen = 0; i < n && seen < 6 && !complete(section); i++) {
    if (SECTION_RE.test(text(body.getChild(i)))) {
      seen++;
      const candidate = collectSection_(body, i);
      if (complete(candidate)) section = candidate;
    }
  }

  // 맨 위에 복사 (광고 목록·메모 줄은 빼고)
  const keep = s => s === '' || SECTION_RE.test(s) || SEPARATOR_RE.test(s)
    || AGENDA_SECTIONS.includes(s) || AGENDA_LINES.some(([l]) => s.startsWith(l));
  let at = start;
  const inserted = [];
  section.forEach(el => {
    if (el.getType() === T || (el.getType() === P && keep(text(el)))) inserted.push(insertCopy_(body, at++, el));
  });
  fillSection_(inserted, m);
  ensureBullets_(body, inserted, section);
  return 'added';
}

/** '광고' · '스테이크 행사' · '와드 행사' 바로 아래에 빈 글머리 기호(-)가 없으면 한 줄 넣기
 *  본보기: source 칸의 '같은 이름표 바로 아래 글머리 줄' → 없으면 광고 글머리를 복사해 EXTRA_INDENT 만큼 더 들여씀 */
const EXTRA_INDENT = { '광고': 0, '스테이크 행사': 36, '와드 행사': 36 }; // pt (36pt = 한 단계)

function ensureBullets_(body, section, source) {
  const P = DocumentApp.ElementType.PARAGRAPH;
  const LI = DocumentApp.ElementType.LIST_ITEM;
  const labelOf = el => (el.getType() === P ? el.asParagraph().getText().trim() : '');
  const nextOf = el => {
    const i = body.getChildIndex(el);
    return i + 1 < body.getNumChildren() ? body.getChild(i + 1) : null;
  };

  const templates = {};
  let base = null;
  source.forEach(el => {
    const label = labelOf(el);
    const next = AGENDA_SECTIONS.includes(label) && nextOf(el);
    if (next && next.getType() === LI) {
      templates[label] = next.asListItem();
      if (!base) base = templates[label];
    }
  });
  for (let i = 0; i < Math.min(body.getNumChildren(), 400) && !base; i++) {
    if (body.getChild(i).getType() === LI) base = body.getChild(i).asListItem();
  }

  section.forEach(el => {
    const label = labelOf(el);
    if (!AGENDA_SECTIONS.includes(label)) return;
    const next = nextOf(el);
    if (next && next.getType() === LI) return; // 이미 있음
    const t = templates[label] || base;
    const at = body.getChildIndex(el) + 1;
    const li = t ? insertCopy_(body, at, t) : body.insertListItem(at, ' ');
    li.setText(' '); // 완전히 빈 글자('')는 Google 문서가 거부 → 공백 한 칸
    const extra = !templates[label] && t ? EXTRA_INDENT[label] || 0 : 0;
    if (!extra) return;
    const s = t.getIndentStart(), f = t.getIndentFirstLine();
    if (s === null && f === null) return li.setNestingLevel(t.getNestingLevel() + 1);
    if (s !== null) li.setIndentStart(s + extra);
    if (f !== null) li.setIndentFirstLine(f + extra);
  });
}

/** 복사한 줄 끼워 넣기 — Google 문서는 내용이 완전히 빈 줄의 복사본을 거부하므로,
 *  거부되면 공백 한 칸을 넣어서 다시 시도 */
function insertCopy_(body, at, el) {
  const T = DocumentApp.ElementType.TABLE;
  const LI = DocumentApp.ElementType.LIST_ITEM;
  const type = el.getType();
  const copy = type === T ? el.asTable().copy() : type === LI ? el.asListItem().copy() : el.asParagraph().copy();
  const insert = c => (type === T ? body.insertTable(at, c) : type === LI ? body.insertListItem(at, c) : body.insertParagraph(at, c));
  try {
    return insert(copy);
  } catch (e) {
    if (type === T) throw e;
    copy.setText(' ');
    return insert(copy);
  }
}

function collectSection_(body, start) {
  const P = DocumentApp.ElementType.PARAGRAPH;
  const text = el => (el.getType() === P ? el.asParagraph().getText().trim() : '');
  const section = [];
  for (let i = start; i < body.getNumChildren(); i++) {
    const el = body.getChild(i);
    if (i > start && SECTION_RE.test(text(el))) break;
    section.push(el);
    if (SEPARATOR_RE.test(text(el))) break;
  }
  return section;
}

function fillSection_(elements, m) {
  const newDate = fmt_(m.sunday, 'MM.dd');
  elements.forEach(el => {
    if (el.getType() === DocumentApp.ElementType.TABLE) return fillTable_(el, m);
    if (el.getType() !== DocumentApp.ElementType.PARAGRAPH) return;
    const p = el.asParagraph();
    const s = p.getText();
    if (SECTION_RE.test(s.trim())) {
      const d = s.match(/\d{1,2}\.\d{1,2}/);
      p.editAsText().deleteText(d.index, d.index + d[0].length - 1).insertText(d.index, newDate);
      return;
    }
    if (m.fast && FAST_REMOVE_RE.test(s.trim())) return p.removeFromParent(); // 금식간증 주엔 줄 자체를 뺌
    const line = AGENDA_LINES.find(([l]) => s.trim().startsWith(l));
    if (!line) return;
    const v = line[1](m);
    if (!v && KEEP_IF_EMPTY.includes(line[0])) return;
    setAfterLabel_(p.editAsText(), line[0], v);
  });
}

function fillTable_(table, m) {
  for (let r = 0; r < table.getNumRows(); r++) {
    const row = table.getRow(r);
    for (let c = 0; c < row.getNumCells(); c++) {
      const cell = row.getCell(c);
      const s = cell.getText().trim();
      const found = AGENDA_LINES.find(([l]) => s.startsWith(l));
      if (!found) continue;
      const v = found[1](m);
      if (!v && KEEP_IF_EMPTY.includes(found[0])) continue;
      if (s === found[0] && c + 1 < row.getNumCells()) {                              // '감리:' | 값
        const vc = row.getCell(c + 1);
        vc.setText(v);
        if (v) vc.editAsText().setBold(false);                                        // 이름은 굵게 하지 않음
      }
      else setAfterLabel_(cell.editAsText(), found[0], v);                             // '지휘: 값'
    }
  }
}

function setAfterLabel_(textEl, label, value) {
  const s = textEl.getText();
  const end = s.indexOf(label) + label.length;
  if (s.length > end) textEl.deleteText(end, s.length - 1);
  if (!value) return;
  textEl.appendText(' ' + value);
  const len = textEl.getText().length;
  textEl.setBold(len - value.length, len - 1, false);
}

// ───────── 감독단 시트 읽기 (읽기만 함) ─────────

let SOURCE_ = null;
let ROSTER_ = null;

function source_() {
  return SOURCE_ || (SOURCE_ = SpreadsheetApp.openById(fileId_(SOURCE_URL)));
}

function getMeeting_(sunday) {
  const tab = source_().getSheetByName(SCHEDULE_TAB.replace('{년}', sunday.getFullYear()));
  if (!tab) return null;
  const md = fmt_(sunday, 'MM-dd');
  const row = readTable_(tab).find(r => r.md === md);
  if (!row) return null;

  const one = h => row.get(h)[0] || '';
  const hymn = h => hymnText_(row.get(h));
  const m = {
    sunday: sunday,
    presiding: one('감리'), conducting: one('사회'), chorister: one('지휘'), organist: one('반주'),
    talk5: one('5분 말씀'), talk10: one('10분 말씀'), lastSpeaker: one('마지막 연사'),
    openingPrayer: one('개회기도'), closingPrayer: one('폐회기도'),
    hymns: { openingHymn: hymn('개회찬송'), sacramentHymn: hymn('성찬찬송'), restHymn: hymn('회중찬송'), closingHymn: hymn('폐회찬송') },
    restParts: row.get('회중찬송'),                                  // [번호, 제목] 그대로 (새로운 찬송가 안내용)
  };
  m.special = /대회/.test(m.conducting) ? m.conducting : '';   // 연차대회 · 스테이크 대회 주
  // 금식간증 주: 매달 첫째 주일(1~7일) 또는 시트에 '간증'이라고 적힌 주 → 말씀 순서 없음
  m.fast = !m.special && (/간증/.test(m.talk5) || sunday.getDate() <= 7);
  if (m.fast) {
    m.talk5 = '금식간증';
    m.talk10 = m.lastSpeaker = '';
  }
  m.speakers = unique_([m.talk5, m.talk10].filter(Boolean));
  return m;
}

/** 병합 칸 펼치기 → 제목 행 찾기 → 제목별 열 묶기 (찬송 번호·제목 두 칸은 한 묶음) */
function readTable_(sheet) {
  const range = sheet.getDataRange();
  const values = range.getValues();
  range.getMergedRanges().forEach(mr => {
    const v = mr.getValue();
    for (let r = mr.getRow(); r <= mr.getLastRow(); r++)
      for (let c = mr.getColumn(); c <= mr.getLastColumn(); c++)
        if (values[r - 1] && c - 1 < values[r - 1].length) values[r - 1][c - 1] = v;
  });
  const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '날짜'));
  if (hr < 0) return [];
  const dateCol = values[hr].findIndex(v => String(v).trim() === '날짜');
  const groups = {};
  let prev = '';
  values[hr].forEach((h, c) => {
    if (c === dateCol) { prev = ''; return; }
    h = String(h).trim();
    if (h && h !== prev) { (groups[h] = groups[h] || []).push(c); prev = h; }
    else if (prev) groups[prev].push(c);
  });
  return values.slice(hr + 1).map(row => ({
    md: monthDay_(row[dateCol]),
    get: h => (groups[h] ? unique_(groups[h].map(c => String(row[c]).trim()).filter(v => v && !v.startsWith('#'))) : []),
  })).filter(r => r.md);
}

function hymnText_(parts) {
  const [num, title] = parts;
  if (!num) return '';
  if (!/^\d+$/.test(num)) return parts.join(' ');
  if (!title) return `${num}장`;
  return HYMN_FORMAT.split('{번호}').join(num).split('{제목}').join(title);
}

/** 이름 뒤 호칭: 명단(장로정원회·상호부조회…)에서 찾고, 없으면 fallback 사용 */
function person_(raw, fallback) {
  raw = String(raw || '');
  if (!USE_TITLES) return raw;
  return raw.split('/').map(s => s.trim()).filter(Boolean).map(s => {
    if (s.endsWith('님')) return s;
    const title = roster_()[s] || fallback;
    return title ? `${s} ${title}` : s;
  }).join(' / ');
}

function roster_() {
  if (ROSTER_) return ROSTER_;
  ROSTER_ = {};
  ROSTERS.forEach(cfg => {
    const sheet = source_().getSheetByName(cfg.tab);
    if (!sheet) return;
    const values = sheet.getDataRange().getValues();
    const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '이름'));
    if (hr < 0) return;
    const nameCol = values[hr].findIndex(v => String(v).trim() === '이름');
    const genderCol = cfg.genderCol ? values[hr].findIndex(v => String(v).trim() === cfg.genderCol) : -1;
    values.slice(hr + 1).forEach(row => {
      const name = String(row[nameCol]).trim();
      const title = cfg.title || { 남: '형제님', 여: '자매님' }[String(row[genderCol]).trim()];
      if (name && title && !ROSTER_[name]) ROSTER_[name] = title;
    });
  });
  if (typeof NEW_MEMBERS !== 'undefined') NEW_MEMBERS.forEach(([name, g]) => {
    if (!ROSTER_[name]) ROSTER_[name] = g === 'F' ? '자매님' : '형제님';
  });
  return ROSTER_;
}

// ───────── 도우미 ─────────

function fileId_(url) {
  const m = String(url).match(/\/d\/([\w-]+)/);
  return m ? m[1] : String(url).trim();
}

function fmt_(date, pattern) {
  return Utilities.formatDate(date, 'Asia/Seoul', pattern);
}

function upcomingSunday_(base) {
  const d = new Date(base);
  d.setDate(d.getDate() + (7 - d.getDay()) % 7);
  return d;
}

function monthDay_(v) {
  if (v instanceof Date) return fmt_(v, 'MM-dd');
  const m = String(v).match(/^\s*(\d{1,2})\s*[/.\-월]\s*(\d{1,2})/);
  return m ? `${m[1].padStart(2, '0')}-${m[2].padStart(2, '0')}` : '';
}

function unique_(arr) {
  return arr.filter((v, i) => arr.indexOf(v) === i);
}

// ═══════════════ 말씀·기도 안내 문구 ═══════════════

const CONFERENCE_URL = 'https://www.churchofjesuschrist.org/study/general-conference/2026/10?lang=kor';

const SENDER_NAME = '녹번와드 하민수 형제';
const WARD_NAME = '녹번와드';

// [말씀 주제, 참고 연차대회 말씀 연사, 말씀 제목(영어 원제), 링크]
// 링크: talk_('29eyring') = 2026년 10월 연차대회 그 말씀 주소 (…/2026/10/29eyring?lang=kor)
//   주소 끝의 숫자 = 모임 번호(1 토 오전, 2 토 오후, 4 일 오전, 5 일 오후) + 몇 번째 말씀, 그 뒤 = 연사 성
//   다른 말씀으로 바꾸려면 복음자료실 앱 → 그 말씀 → 공유 → 링크 복사 → '' 안에 통째로 붙여넣기
const TALK_BASE = 'https://www.churchofjesuschrist.org/study/general-conference/2026/10/';
function talk_(slug) { return TALK_BASE + slug + '?lang=kor'; }
const TOPICS = [
  ['성신과 함께 하기 위해서 어떻게 하고 있는지', '매튜 J. 아이어링 장로', 'Comfort From the Holy Ghost', talk_('29eyring')],
  ['주님의 집인 성전을 통해 어떻게 주님께 더 가까이 나아가고 있는지', '게리 W. 공 장로', 'Come to the Lord in His Holy House', talk_('12gong')],
  ['나의 간증을 어떻게 얻었고, 어떻게 키워 가고 있는지', '제라드 코세 장로', 'The Gift of Testimony', talk_('14causse')],
  ['살아 있는 선지자의 권고를 따르며 받은 축복', '바이앙기나 시카헤마 장로', 'Prophets, Seers and Revelators', talk_('15sikahema')],
  ['예수 그리스도께서 나를 건져 주신 경험', '케빈 J. 해서웨이 장로', 'Jesus Christ Is the Great Deliverer', talk_('16hathaway')],
  ['금식을 통해 받은 축복과 더 거룩한 금식을 하는 방법', '울리세스 소아레스 장로', 'A Higher and Holier Fast', talk_('17soares')],
  ['복음을 나누기 위해 내가 할 수 있는 일', '션 더글러스 감독', 'The Hour of Your Mission Is Come', talk_('18douglas')],
  ['주님의 권고에 지혜롭게 순종하며 받은 축복', 'D. 토드 크리스토퍼슨 회장', 'O Be Wise', talk_('19christofferson')],
  ['하나님의 약속을 믿고 의지했던 경험', '데일 G. 렌런드 장로', 'How Long Will It Be Ere They Believe Me', talk_('21renlund')],
  ['십일조와 헌금을 통해 주님을 신뢰하게 된 경험', '파트리시오 M. 주프라 장로', 'Trusting the Lord Through Tithes and Offerings', talk_('24giuffra')],
  ['성약을 지키며 경험한 하나님의 권능', '제레마이아 J. 모건 장로', 'The Infinite Power of God in Our Covenants', talk_('25morgan')],
  ['내가 하나님의 자녀임을 어떻게 느끼고 있는지', '허치 U. 팔레 장로', 'I Am a Child of God', talk_('26fale')],
  ['어려울 때 예수님께서 나를 일으켜 주신 경험', '패트릭 키어런 장로', 'Jesus Lives to Lift', talk_('27kearon')],
  ['예수님처럼 사랑하기 위해 노력하고 있는 것', '로널드 A. 래스번드 장로', 'Love Like Jesus', talk_('210rasband')],
  ['두려움 속에서 주님께서 함께하심을 느낀 경험', '헨리 B. 아이어링 회장', 'Fear Not, I Am With Thee', talk_('41eyring')],
  ['예수 그리스도를 믿는 신앙으로 용기를 낸 경험', '닐 L. 앤더슨 장로', 'Courage Born of Our Faith in Jesus Christ', talk_('43andersen')],
  ['그리스도의 이름을 받들어 살아가기 위해 하고 있는 일', '제임스 G. O. 판톤 장로', 'Take Upon Us His Name', talk_('44fantone')],
  ['매일 그리스도께 나아가기 위해 하고 있는 일', '에드워드 두베 장로', 'Come Unto Christ', talk_('45dube')],
  ['정직과 덕을 지키며 얻은 행복', '쿠엔틴 L. 쿡 장로', 'Integrity and Virtue Lead to Happiness', talk_('46cook')],
  ['가정과 와드에서 화평케 하는 자가 되는 방법', '알프레드 쿵구 장로', 'Using the Language of Peacemakers', talk_('47kyungu')],
  ['나의 생활을 돌아보고 변화하며 받은 축복', '시루 슈마일 장로', 'Consider Your Ways, and From This Day Will I Bless You', talk_('48schmeil')],
  ['복음이 모든 사람을 위한 것임을 느낀 경험', '댈린 H. 옥스 회장', 'The Gospel of Jesus Christ Is For All', talk_('49oaks')],
  ['그리스도를 중심으로 하나 되기 위해 할 수 있는 일', '디이터 F. 우흐트도르프 회장', 'Christ-centered Unity', talk_('51uchtdorf')],
  ['하나님께서 내 곁에 계심을 느낀 경험', '안드레아 무뇨스 스파나우스 자매', 'God Is at Your Side', ''],
];

// [역할 키, 몇 번째 순서, 몇 분 말씀] — 기도는 순서·시간 없이 이름만
const NOTICE_ORDER = [
  ['talk5', '첫번째', '5분', '5분 말씀'],
  ['talk10', '두번째', '10분', '10분 말씀'],
  ['lastSpeaker', '세번째', '15분', '마지막 말씀'],   // 마지막 연사 시간이 다르면 '15분'만 고치세요
  ['openingPrayer', '', '', '개회기도'],
  ['closingPrayer', '', '', '폐회기도'],
];

const GUIDE_TEXT =
  '구약, 신약, 몰몬경, 교리와 성약, 값진 진주, 리아호나, 연차대회 말씀 등을 참고하셔서 준비할 수 있습니다. '
  + '가능하다면 직접 겪으신 경험을 나눠주시면 감사하겠으며, 설득이나 권유보다는 예수 그리스도가 중심이 되는 간증을 전해주시면 감사하겠습니다.\n\n'
  + '영감에 따라서 말씀 주제는 얼마든지 변경 가능하며 다른 분들도 준비해온 말씀을 할 수 있도록 꼭 주어진 시간을 준수해주시면 감사하겠습니다.';

/** kind: 'notice' = 미리 부탁(주제·링크) / 'remind' = 리마인드(짧게), weeks = 이번 주에서 몇 주 뒤인지 */
function noticeMessages_(sunday, kind, weeks) {
  const m = getMeeting_(sunday);
  if (!m || m.special) return [];
  const date = fmt_(sunday, 'M월 d일');
  const when = `${weeks === 0 ? '이번주인' : weeks === 1 ? '다음주인' : weeks + '주 뒤인'} ${fmt_(sunday, 'M/d')}일`; // '이번주인 10/25일'
  const week = Math.floor((sunday - new Date(2026, 0, 4)) / (7 * 86400000));
  let n = 0; // 같은 주 말씀하시는 분들은 서로 다른 주제로

  return NOTICE_ORDER
    .filter(([k]) => m[k] && !NOT_PERSON_RE.test(m[k]))
    .map(([k, nth, min, role]) => {
      const name = person_(m[k], '');
      const isTalk = !!nth;

      if (kind === 'remind') {
        return `${name}, 안녕하세요, ${SENDER_NAME}입니다.\n`
          + (isTalk
            ? `${when} ${WARD_NAME} ${nth} 순서로 ${min} 말씀이십니다. 감사합니다.`
            : `${when} ${WARD_NAME} 성찬식 ${role}${josa_(role, '이십니다', '십니다')}. 감사합니다.`);
      }

      if (!isTalk) {
        return `${name}, 안녕하세요. ${SENDER_NAME}입니다.\n`
          + `${date} ${WARD_NAME} 성찬식 ${role}${josa_(role, '을', '를')} 부탁드립니다. 감사합니다.`;
      }
      const [topic, speaker, title, link] = topicFor_(sunday, week * 3 + n++);
      return `${name}, 안녕하세요. ${SENDER_NAME}입니다.\n`
        + `${date} ${WARD_NAME} 성찬식 ${nth} 순서로 ${min}말씀 주제 안내드립니다.\n\n`
        + '주제는 아래와 같으며, 참고하실 연차대회 말씀 공유드립니다.\n\n'
        + `'${topic}'\n`
        + (speaker ? `(참고: ${speaker} 말씀)\n` : '')
        + `${link || conferenceUrl_()}\n\n`
        + GUIDE_TEXT;
    });
}

/** 시트에 '말씀 주제' 열이 있으면 그 값, 없으면 TOPICS 를 돌아가며 */
function topicFor_(sunday, i) {
  const tab = source_().getSheetByName(SCHEDULE_TAB.replace('{년}', sunday.getFullYear()));
  const row = tab && readTable_(tab).find(r => r.md === fmt_(sunday, 'MM-dd'));
  const own = row && (row.get('말씀 주제')[0] || row.get('주제')[0]);
  if (own) return [own, '', '', conferenceUrl_()];
  return TOPICS[((i % TOPICS.length) + TOPICS.length) % TOPICS.length];
}

// ═══════════════ 카카오톡 '나에게 보내기' ═══════════════
// 월요일 안내를 메일 + 내 카톡(나와의 채팅)으로 사람마다 한 통씩 → 길게 눌러 [전달]
//
// 준비 (한 번만)
//  1) https://developers.kakao.com 로그인 → 내 애플리케이션 → 애플리케이션 추가 (이름: 녹번와드 안내)
//  2) 앱 키 → 'REST API 키' 복사 → 아래 KAKAO_REST_KEY 의 '' 안에 붙여넣기
//  3) 카카오 로그인 → 활성화 ON → Redirect URI 에 https://localhost 등록
//  4) 카카오 로그인 → 동의항목 → '카카오톡 메시지 전송' → 선택 동의 → 저장
//  5) 앱 설정 → 플랫폼 → Web 플랫폼 등록 → 사이트 도메인에 https://www.churchofjesuschrist.org
//  6) 저장 후 함수 '카톡로그인주소' 실행 → 실행 로그에 나온 주소를 브라우저에서 열고 로그인·동의
//     → '사이트에 연결할 수 없음' 화면이 나오면 정상! 주소창의 code= 뒤의 값을 KAKAO_CODE 에 붙여넣고 저장
//  7) 함수 '카톡연결' 실행 → 내 카톡에 '연결 완료' 메시지가 오면 끝 (code 는 한 번만 쓰이고 10분 안에 써야 함)
const KAKAO_REST_KEY = '';
const KAKAO_CODE = '';
const KAKAO_REDIRECT = 'https://localhost';
const KAKAO_LIMIT = 200; // 카톡 '나에게 보내기' 한 통 최대 글자 수

function 카톡로그인주소() {
  if (!KAKAO_REST_KEY) throw new Error('KAKAO_REST_KEY 에 REST API 키를 먼저 넣어 주세요.');
  console.log('아래 주소를 열고 로그인·동의하세요:\nhttps://kauth.kakao.com/oauth/authorize'
    + `?client_id=${KAKAO_REST_KEY}&redirect_uri=${encodeURIComponent(KAKAO_REDIRECT)}&response_type=code&scope=talk_message`);
}

function 카톡연결() {
  const code = String(KAKAO_CODE).replace(/^.*code=/, '').replace(/&.*$/, '').trim();
  if (!code) throw new Error('KAKAO_CODE 에 code= 뒤의 값을 넣어 주세요.');
  kakaoTokenRequest_({ grant_type: 'authorization_code', redirect_uri: KAKAO_REDIRECT, code: code });
  kakaoSend_('✅ 녹번와드 안내 자동화와 카카오톡이 연결되었습니다.', conferenceUrl_(), '연차대회 보기');
  console.log('연결 완료! 내 카톡을 확인하세요.');
}

function kakaoReady_() {
  return !!PropertiesService.getScriptProperties().getProperty('KAKAO_REFRESH_TOKEN');
}

function kakaoTokenRequest_(payload) {
  const props = PropertiesService.getScriptProperties();
  payload.client_id = KAKAO_REST_KEY;
  const res = UrlFetchApp.fetch('https://kauth.kakao.com/oauth/token', { method: 'post', payload: payload, muteHttpExceptions: true });
  if (res.getResponseCode() !== 200) throw new Error('카카오 토큰 오류: ' + res.getContentText());
  const data = JSON.parse(res.getContentText());
  props.setProperty('KAKAO_ACCESS_TOKEN', data.access_token);
  props.setProperty('KAKAO_ACCESS_EXPIRES', String(Date.now() + (data.expires_in - 60) * 1000));
  if (data.refresh_token) props.setProperty('KAKAO_REFRESH_TOKEN', data.refresh_token); // 만료가 가까우면 새로 내려옴
}

/** 액세스 토큰은 몇 시간마다 만료 → 리프레시 토큰으로 자동 재발급 (매주 쓰면 계속 유지됨) */
function kakaoAccessToken_() {
  const props = PropertiesService.getScriptProperties();
  if (Date.now() > Number(props.getProperty('KAKAO_ACCESS_EXPIRES') || 0)) {
    kakaoTokenRequest_({ grant_type: 'refresh_token', refresh_token: props.getProperty('KAKAO_REFRESH_TOKEN') });
  }
  return props.getProperty('KAKAO_ACCESS_TOKEN');
}

/** 내 카톡으로 한 통 (200자 넘으면 줄 단위로 나눠서) — 링크는 메시지 아래 버튼으로 */
function kakaoSend_(text, link, buttonTitle) {
  const chunks = [];
  let cur = '';
  text.split('\n').forEach(line => {
    const next = cur ? cur + '\n' + line : line;
    if (next.length > KAKAO_LIMIT && cur) { chunks.push(cur); cur = line.slice(0, KAKAO_LIMIT); }
    else cur = next.slice(0, KAKAO_LIMIT);
  });
  if (cur.trim()) chunks.push(cur);
  chunks.forEach(chunk => {
    const template = { object_type: 'text', text: chunk, link: { web_url: link, mobile_web_url: link }, button_title: buttonTitle || '자세히 보기' };
    const res = UrlFetchApp.fetch('https://kapi.kakao.com/v2/api/talk/memo/default/send', {
      method: 'post',
      headers: { Authorization: 'Bearer ' + kakaoAccessToken_() },
      payload: { template_object: JSON.stringify(template) },
      muteHttpExceptions: true,
    });
    if (res.getResponseCode() !== 200) throw new Error('카카오 전송 오류: ' + res.getContentText());
  });
}

function conferenceUrl_() {
  return typeof CONFERENCE_URL !== 'undefined' ? CONFERENCE_URL
    : 'https://www.churchofjesuschrist.org/study/general-conference/2026/10?lang=kor';
}

/** 매주 월요일 10시 자동: NOTICE_WEEKS 주 뒤 주제 안내 + REMIND_WEEKS 주 뒤 리마인드 */
function 말씀안내보내기(base) {
  sendNotices_(NOTICE_WEEKS, REMIND_WEEKS, base instanceof Date ? base : new Date());
}

// 원하는 주만 지금 바로 받기 (실행 메뉴에서 골라 실행)
function 주제안내_1주뒤() { sendNotices_([1], []); }
function 주제안내_2주뒤() { sendNotices_([2], []); }
function 주제안내_3주뒤() { sendNotices_([3], []); }
function 주제안내_4주뒤() { sendNotices_([4], []); }
function 주제안내_5주뒤() { sendNotices_([5], []); }
function 주제안내_6주뒤() { sendNotices_([6], []); }
function 리마인드_이번주() { sendNotices_([], [0]); }
function 리마인드_1주뒤() { sendNotices_([], [1]); }
function 리마인드_2주뒤() { sendNotices_([], [2]); }
function 리마인드_3주뒤() { sendNotices_([], [3]); }
function 리마인드_4주뒤() { sendNotices_([], [4]); }
function 리마인드_5주뒤() { sendNotices_([], [5]); }
function 리마인드_6주뒤() { sendNotices_([], [6]); }

/** 주제 안내·리마인드 문구 → 메일 한 통 + 내 카톡으로 사람마다 한 통씩 */
function sendNotices_(noticeWeeks, remindWeeks, today) {
  const thisSunday = upcomingSunday_(today || new Date());
  const groups = [
    ...noticeWeeks.map(w => ['주제 안내', w, 'notice']),
    ...remindWeeks.map(w => ['리마인드', w, 'remind']),
  ].map(([label, w, kind]) => {
    const sunday = plusDays_(thisSunday, 7 * w);
    const when = w === 0 ? '이번 주' : `${w}주 뒤`;
    return { title: `${fmt_(sunday, 'M/d')} ${label} (${when})`, list: noticeMessages_(sunday, kind, w) };
  });
  const all = [].concat(...groups.map(g => g.list));
  if (!all.length) return console.log('보낼 안내가 없습니다. (그 주가 시트에 없거나 대회·특별 모임 주)');

  // 1) 메일 (전체 모음)
  const block = g => `■ ${g.title}\n\n` + (g.list.length ? g.list.join('\n\n────────────\n\n') : '(보낼 분 없음)') + '\n\n';
  report_(`[말씀·기도 안내] ${groups.map(g => g.title).join(' · ')}`,
    '아래 문구를 복사해서 각자 개인톡으로 보내 주세요.\n\n' + groups.map(block).join(''));

  // 2) 내 카톡 — 사람마다 한 통 (링크는 글에서 빼고 버튼으로)
  if (!kakaoReady_()) return console.log('카카오톡이 연결되지 않아 메일로만 보냈습니다. (카톡연결 참고)');
  kakaoSend_(`📋 보낼 안내\n${groups.map(g => `· ${g.title} ${g.list.length}통`).join('\n')}\n\n아래 메시지를 하나씩 길게 눌러 [전달] → 그분을 선택하세요.`,
    conferenceUrl_(), '연차대회 보기');
  all.forEach(msg => {
    const url = (msg.match(/https?:\/\/\S+/) || [])[0];
    const text = msg.replace(/\n?https?:\/\/\S+/, '').replace('말씀 공유드립니다.', '말씀을 아래 버튼으로 공유드립니다.').trim();
    kakaoSend_(text, url || conferenceUrl_(), url ? '연차대회 말씀 보기' : '확인');
    Utilities.sleep(300);
  });
  console.log(`카톡으로 ${all.length + 1}통 보냈습니다.`);
}

// ═══════════════ 반주표 이미지 ═══════════════

const ORG_EMPTY = 'N/A';
const ORG_COLORS = {
  title: '#1F3A5F',      // 제목 · 날짜 · 찬송 번호
  header: '#1F3A5F',     // 머리글 배경
  headerText: '#FFFFFF',
  stripe: '#EEF3F9',     // 줄무늬
  plain: '#FFFFFF',
  text: '#222222',
  muted: '#A0AAB4',      // N/A · 부제목
};

function 반주표보내기(base) {
  const today = base instanceof Date ? base : new Date();
  const first = new Date(today.getFullYear(), today.getMonth() + 1, 1); // 다음 달 1일
  const month = first.getMonth();
  const header = ['날짜', '지휘', '반주', '개회찬송', '성찬찬송', '회중찬송', '폐회찬송'];
  const na = v => v || ORG_EMPTY;
  const rows = [];
  for (let d = upcomingSunday_(first); d.getMonth() === month; d = plusDays_(d, 7)) {
    const m = getMeeting_(d);
    const date = fmt_(d, 'MM/dd');
    if (!m || m.special) {                                 // 시트에 없거나 연차대회·스테이크 대회 주
      rows.push([date, ...header.slice(1).map(() => ORG_EMPTY)]);
      continue;
    }
    rows.push([date, na(person_(m.chorister, '자매님')), na(person_(m.organist, '자매님')),
      na(m.hymns.openingHymn), na(m.hymns.sacramentHymn), m.fast ? ORG_EMPTY : na(m.hymns.restHymn), na(m.hymns.closingHymn)]);
  }

  const title = `${month + 1}월 성찬식 지휘/반주/찬송가표`;
  const subtitle = `녹번와드 · ${first.getFullYear()}년 ${month + 1}월 · 매주 일요일`;
  const image = organistImage_(title, subtitle, header, rows);
  const text = rows.map(r => `${r[0]}  지휘 ${r[1]} · 반주 ${r[2]}\n   개회 ${r[3]} / 성찬 ${r[4]} / 회중 ${r[5]} / 폐회 ${r[6]}`).join('\n');
  const greeting = ORG_GREETING(month + 1);
  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    subject: `[반주표] ${title}`,
    body: `첨부한 이미지를 저장해서 아래 멘트와 함께 반주자 톡방에 올려 주세요.\n\n`
      + `▼ 반주자 톡방 멘트\n\n${greeting}\n\n────────────\n\n▼ 표 내용\n${text}`,
    attachments: [image],
  });
  // 내 카톡에도 멘트 한 통 → 길게 눌러 [전달] → 반주자 톡방 (이미지는 메일에서 저장)
  if (kakaoReady_()) kakaoSend_(greeting, 'https://mail.google.com', '메일에서 반주표 이미지 보기');
  console.log(`[반주표] ${title} 메일 보냄\n\n${greeting}\n\n${text}`);
}

/** 반주자 톡방에 올릴 멘트 ({월} 자리에 다음 달) */
function ORG_GREETING(month) {
  return '안녕하세요 여러분!\n\n'
    + '한주 잘 보내고 계실까요?\n'
    + `${month}월 반주 순서표 전달 드립니다.\n\n`
    + '참고 부탁드리고, 변경 필요하면 안내 부탁드립니다~\n'
    + '여러분의 헌신과 봉사에 항상 감사드립니다!';
}

/** 구글 슬라이드에 표를 그려 PNG 이미지로 내보내고, 슬라이드는 휴지통으로 */
function organistImage_(title, subtitle, header, rows) {
  const CENTER = SlidesApp.ParagraphAlignment.CENTER;
  const MIDDLE = SlidesApp.ContentAlignment.MIDDLE;
  const font = style => { try { style.setFontFamily('Noto Sans KR'); } catch (e) { /* 글꼴이 없으면 기본 글꼴 */ } return style; };

  const pres = SlidesApp.create(title);
  const slide = pres.getSlides()[0];
  slide.getPageElements().forEach(e => e.remove());
  slide.getBackground().setSolidFill(ORG_COLORS.plain);
  const W = pres.getPageWidth(), H = pres.getPageHeight(), M = 24;

  // 제목 · 부제목
  const t = slide.insertTextBox(title, M, 12, W - 2 * M, 34);
  font(t.getText().getTextStyle()).setFontSize(22).setBold(false).setForegroundColor(ORG_COLORS.title);
  const s = slide.insertTextBox(subtitle, M, 44, W - 2 * M, 18);
  font(s.getText().getTextStyle()).setFontSize(10).setForegroundColor(ORG_COLORS.muted);

  // 표 (구글 슬라이드는 열 너비를 코드로 못 바꿔서 칸 너비는 같게)
  const top = 70;
  const table = slide.insertTable(rows.length + 1, header.length, M, top, W - 2 * M, H - top - M);

  [header, ...rows].forEach((r, i) => r.forEach((v, j) => {
    const cell = table.getCell(i, j);
    const value = String(v || ORG_EMPTY);
    const hymn = i > 0 && j >= 3 && value.match(/^(\d+장)\s+(.+)$/);   // '25장 제목' → 번호 / 제목 두 줄
    const txt = cell.getText();
    txt.setText(hymn ? `${hymn[1]}\n${hymn[2]}` : value);
    const style = font(txt.getTextStyle()).setFontSize(i === 0 ? 12 : 10.5).setBold(false)
      .setForegroundColor(i === 0 ? ORG_COLORS.headerText : ORG_COLORS.text);
    if (i > 0 && j === 0) style.setFontSize(12).setForegroundColor(ORG_COLORS.title);
    if (value === ORG_EMPTY) style.setForegroundColor(ORG_COLORS.muted);
    if (hymn) txt.getRange(0, hymn[1].length).getTextStyle().setFontSize(12).setForegroundColor(ORG_COLORS.title);
    txt.getParagraphStyle().setParagraphAlignment(CENTER);
    cell.setContentAlignment(MIDDLE);
    cell.getFill().setSolidFill(i === 0 ? ORG_COLORS.header : i % 2 ? ORG_COLORS.plain : ORG_COLORS.stripe);
  }));
  pres.saveAndClose();

  const url = `https://docs.google.com/presentation/d/${pres.getId()}/export/png?pageid=${slide.getObjectId()}`;
  const blob = UrlFetchApp.fetch(url, { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } })
    .getBlob().setName(`${title}.png`);
  DriveApp.getFileById(pres.getId()).setTrashed(true);
  return blob;
}

// ═══════════════ 새로운 찬송가 안내 (매달 셋째 주) ═══════════════

const NEW_HYMN_SEND_DAYS_BEFORE = 6;     // 새로운 찬송가 주일의 며칠 전에 안내를 받을지 (6 = 그 주 월요일, 3 = 목요일, 7 = 앞 주일)
const NEW_HYMN_FOLDER = '새로운 찬송가';   // 드라이브 폴더 이름. 안에 '1010 악보.png', '1010 음원.mp3' 처럼 번호로 시작하는 이름으로 넣어 두면 메일에 자동 첨부
const NEW_HYMN_LINKS = {                  // 찬송가 번호 → 교회 홈페이지/앱의 그 찬송가 링크 (복사해서 붙여넣기)
  1010: 'https://www.churchofjesuschrist.org/study/music/hymns-for-home-and-church/amazing-grace?lang=kor',   // 오 놀라운 그 은혜로
  1207: 'https://www.churchofjesuschrist.org/study/music/hymns-for-home-and-church/still-still-still?lang=kor',   // 아기 예수 잠자네
};
const NEW_HYMN_GROUPS = ['장로정원회 형제님들,', '상호부조회 자매님들,'];   // 톡방마다 첫 인사
// {날짜} = '11월 21일',  {찬송가} = '1010장 오 놀라우신'  (시트 회중찬송 칸의 번호·제목)
const NEW_HYMN_TEXT =
  '이번 주일({날짜}) 성찬식에서 모든 회원들이 연습겸 새로운 찬송가인 \'{찬송가}\' 를 부르려고 합니다.\n\n'
  + '미리 악보 보고 부르실분들은 제가 보내드리는 링크 들어가시면 됩니다.\n\n'
  + '당일 화면에도 악보 원본이 비치게 될 예정입니다.';

/** 매일 11시 자동: 오늘 + NEW_HYMN_SEND_DAYS_BEFORE 일이 '매달 셋째 주일'이면 그날 안내를 보냄 (같은 주일은 한 번만) */
function 새찬송가안내보내기() {
  const sunday = plusDays_(new Date(), NEW_HYMN_SEND_DAYS_BEFORE);
  if (sunday.getDay() !== 0 || Math.ceil(sunday.getDate() / 7) !== NEW_HYMN_NTH) return console.log('오늘은 새로운 찬송가 안내 날이 아닙니다.');
  const props = PropertiesService.getScriptProperties();
  const key = 'NEWHYMN_SENT_' + fmt_(sunday, 'yyyyMMdd');
  if (props.getProperty(key)) return console.log('이미 보냈습니다.');
  sendNewHymn_(sunday);
  props.setProperty(key, '1');
}

/** 지금 바로: 이번 주일(일요일이면 오늘)의 새로운 찬송가 안내 */
function 새찬송가안내_이번주() { sendNewHymn_(upcomingSunday_(new Date())); }

/** 지금 바로: 오늘 이후 처음 오는 '셋째 주일'의 새로운 찬송가 안내 */
function 새찬송가안내_다음3째주() {
  let d = upcomingSunday_(new Date());
  while (Math.ceil(d.getDate() / 7) !== NEW_HYMN_NTH) d = plusDays_(d, 7);
  sendNewHymn_(d);
}

function sendNewHymn_(sunday) {
  const date = fmt_(sunday, 'M월 d일');
  const m = getMeeting_(sunday);
  if (!m || m.special || m.fast) return report_(`[새로운 찬송가] ${date} 순서를 확인해 주세요`, `${date} 주일은 시트에 없거나 대회·금식간증 주라서 안내를 만들지 않았습니다.`);
  const raw = (m.restParts || []).join(' ').trim();
  const num = (raw.match(/^\d+/) || [''])[0];
  if (!num) {
    return report_(`[새로운 찬송가] ${date} 찬송가가 아직 정해지지 않았습니다`,
      `감독단 시트 ${date} 줄의 회중찬송 칸에 번호와 제목을 적어 주세요. (지금은 '${raw || '비어 있음'}')\n`
      + `적고 나서 실행 메뉴의 '새찬송가안내_이번주' 또는 '새찬송가안내_다음3째주'를 실행하면 안내를 다시 만들어 드립니다.`);
  }
  const hymn = m.hymns.restHymn;                                   // '1010장 오 놀라우신'
  const drive = newHymnFiles_(num);                                // 드라이브 폴더에 올려 둔 파일이 있으면 그것을 우선
  let site = null, siteNote = '';
  try { site = hymnFromSite_(num, (m.restParts || [])[1] || ''); } catch (e) { siteNote = `교회 홈페이지에서 자동으로 받지 못했습니다 (${e.message})`; }
  const link = NEW_HYMN_LINKS[num] || (site ? site.link : '');      // 링크도 직접 적은 것이 없으면 홈페이지 주소를 씀
  const files = drive.blobs.length ? drive : { blobs: site ? site.blobs : [], skipped: drive.skipped };
  const texts = NEW_HYMN_GROUPS.map(g => `${g}\n${NEW_HYMN_TEXT.replace('{날짜}', date).replace('{찬송가}', hymn)}`);

  const body = `${date} 주일에 부를 새로운 찬송가 안내입니다. 톡방마다 아래 글을 올리고, 이어서 링크와 악보를 올려 주세요.\n\n`
    + texts.map((t, i) => `▼ 톡방 ${i + 1}\n\n${t}`).join('\n\n────────────\n\n')
    + `\n\n────────────\n\n▼ 링크 (글 다음에 따로 올리기)\n`
    + (link || `(홈페이지에서 곡을 찾지 못했습니다 — 교회 음악 앱·홈페이지에서 '${hymn}' 링크를 복사해 코드의 NEW_HYMN_LINKS 에 ${num}: '링크' 로 넣어 주세요)`)
    + `\n\n▼ 악보·음원 첨부: ${files.blobs.length ? files.blobs.map(b => b.getName()).join(', ') : '없음'}`
    + (files.blobs.length ? '' : `\n(드라이브에 '${NEW_HYMN_FOLDER}' 폴더를 만들고 '${num} 악보.png', '${num} 음원.mp3' 처럼 번호로 시작하는 이름으로 올려 두면 다음부터 자동으로 첨부됩니다)`)
    + (files.skipped.length ? `\n(용량이 커서 첨부하지 못한 파일: ${files.skipped.join(', ')} — 드라이브에서 직접 받으세요)` : '')
    + (site && !drive.blobs.length && files.blobs.length ? `\n(교회 홈페이지에서 자동으로 받은 파일입니다. 악보는 PDF이니 사진으로 올리시려면 화면을 캡처하세요)` : '')
    + (site && site.title && site.title.replace(/\s+/g, '') !== String((m.restParts || [])[1] || '').replace(/\s+/g, '') ? `\n(홈페이지의 곡 이름: ${num}장 ${site.title} — 시트의 제목과 다르면 시트를 고쳐 주세요)` : '')
    + (siteNote ? `\n(${siteNote})` : '');
  MailApp.sendEmail({ to: Session.getEffectiveUser().getEmail(), subject: `[새로운 찬송가] ${date} ${hymn} 안내`, body: body, attachments: files.blobs });
  console.log(body);

  if (!kakaoReady_()) return;
  texts.forEach(t => kakaoSend_(t, link || 'https://mail.google.com', link ? '찬송가 링크 보기' : '메일에서 악보 보기'));
}

// ───────── 교회 홈페이지에서 찬송가 악보·음원 자동으로 받기 ─────────
const HYMN_API = 'https://www.churchofjesuschrist.org/study/api/v3/language-pages/type/content?lang=kor&uri=/music/hymns-for-home-and-church';
const HYMN_PAGE = 'https://www.churchofjesuschrist.org/study/music/hymns-for-home-and-church/';
const HYMN_LOOKUP = 1207;            // 찬송가파일받기 로 받아 볼 찬송가 번호 (새 찬송가 1001번부터)

/** 번호로 홈페이지의 곡을 찾아 { link, title, blobs: [악보 PDF, 한국어 회중 음원] } 를 돌려줌 (못 찾으면 오류)
 *  곡 목록(색인)을 열고 → 곡마다 페이지를 열어 '곡 번호'가 같은 곡을 찾음 (한 번 찾으면 번호↔주소를 기억해 둠) */
function hymnFromSite_(num, sheetTitle) {
  const props = PropertiesService.getScriptProperties();
  const get = url => {
    const res = UrlFetchApp.fetch(url, { muteHttpExceptions: true, headers: { 'User-Agent': 'Mozilla/5.0' } });
    if (res.getResponseCode() !== 200) throw new Error(`홈페이지 응답 ${res.getResponseCode()}`);
    return res;
  };
  const numberOf = song => ((String(song.content.body).match(/class="song-number"[^>]*>\s*(\d+)/) || [])[1]) || '';
  let slug = props.getProperty('HYMN_SLUG_' + num), song = null;
  if (slug) song = JSON.parse(get(`${HYMN_API}/${slug}`).getContentText());
  if (!song) {
    const body = JSON.parse(get(HYMN_API).getContentText()).content.body;
    const items = Array.from(String(body).matchAll(/href="\/study\/music\/hymns-for-home-and-church\/([^"?\/]+)\?lang=kor"[^>]*>([\s\S]*?)<\/a>/g))
      .map(m => ({ slug: m[1], title: m[2].replace(/<[^>]+>/g, '').trim() }));
    const norm = s => String(s).replace(/\s+/g, '');
    items.sort((a, b) => (norm(b.title) === norm(sheetTitle)) - (norm(a.title) === norm(sheetTitle)));   // 시트 제목과 같은 곡부터
    for (let i = 0; i < items.length && !song; i += 24) {                                                     // 24곡씩 한꺼번에 열어 봄
      const part = items.slice(i, i + 24);
      const res = UrlFetchApp.fetchAll(part.map(x => ({ url: `${HYMN_API}/${x.slug}`, muteHttpExceptions: true, headers: { 'User-Agent': 'Mozilla/5.0' } })));
      res.forEach((r, k) => {
        if (song || r.getResponseCode() !== 200) return;
        const s = JSON.parse(r.getContentText());
        if (numberOf(s) === String(num)) { song = s; slug = part[k].slug; }
      });
    }
    if (!song) throw new Error(`새 찬송가에서 ${num}번을 찾지 못했습니다`);
    props.setProperty('HYMN_SLUG_' + num, slug);
  }
  const meta = song.meta || {};
  const pdfUrl = (meta.sheetMusicPdf && meta.sheetMusicPdf.source) || (meta.pdf && meta.pdf.source) || '';
  const audios = meta.audio || [];
  const vocal = audios.find(a => a.variant === 'AUDIO_VOCAL_CONGREGATION') || audios.find(a => /VOCAL/.test(a.variant || ''));
  const blobs = [];
  if (pdfUrl) blobs.push(get(pdfUrl).getBlob().setName(`${num} 악보.pdf`));
  if (vocal) blobs.push(get(vocal.mediaUrl).getBlob().setName(`${num} 음원.m4a`));
  return { link: `${HYMN_PAGE}${slug}?lang=kor`, title: meta.title || '', blobs };
}

/** 위쪽 HYMN_LOOKUP 의 번호를 바꾼 뒤 실행 → 그 찬송가의 악보 PDF·음원·링크를 메일로 받기 */
function 찬송가파일받기() {
  const song = hymnFromSite_(String(HYMN_LOOKUP), '');
  const body = `${HYMN_LOOKUP}장 ${song.title} — 악보 PDF와 한국어 음원을 첨부했습니다.\n링크: ${song.link}\n\n(첨부: ${song.blobs.map(b => b.getName()).join(', ') || '없음'})`;
  MailApp.sendEmail({ to: Session.getEffectiveUser().getEmail(), subject: `[찬송가 파일] ${HYMN_LOOKUP}장 ${song.title}`, body: body, attachments: song.blobs });
  console.log(body);
}

/** 드라이브 NEW_HYMN_FOLDER 안에서 이름이 그 번호로 시작하는 파일 (메일 첨부 25MB 한도 안에서) */
function newHymnFiles_(num) {
  const out = { blobs: [], skipped: [] };
  const re = new RegExp('^\\s*' + num + '(?!\\d)');
  const found = [];
  const folders = DriveApp.getFoldersByName(NEW_HYMN_FOLDER);
  while (folders.hasNext()) {
    const files = folders.next().getFiles();
    while (files.hasNext()) { const f = files.next(); if (re.test(f.getName())) found.push(f); }
  }
  let total = 0;
  found.sort((a, b) => (a.getName() < b.getName() ? -1 : 1)).forEach(f => {
    if (total + f.getSize() > 24 * 1024 * 1024) return out.skipped.push(f.getName());
    total += f.getSize();
    out.blobs.push(f.getBlob().setName(f.getName()));
  });
  return out;
}

// ═══════════════ 성찬식 사회 양식 (매주 메일) ═══════════════

const HOST_SEND_DAY = ScriptApp.WeekDay.SATURDAY;   // 사회 양식을 받을 요일 (토요일 아침이면 그 주 광고까지 아젠다 문서에 다 들어간 뒤)
const HOST_SEND_HOUR = 9;                           // 몇 시에 받을지
const HOST_FAST_TEXT = '오늘은 금식주입니다. 마음에서 우러난, 구세주와 그분의 가르침 그리고 회복에 대한 간증을 5분안에 짧게 전해주시면 감사하겠습니다.';
const HOST_BLANK = '○○○';                          // 시트에 아직 없는 이름·찬송가 자리에 대신 적는 표시

/** 매주 토요일 자동: 다음 날(주일) 성찬식 사회 양식을 메일로 */
function 사회양식보내기(base) { sendHostScript_(upcomingSunday_(base instanceof Date ? base : new Date())); }

/** 지금 바로: 이번 주일(일요일이면 오늘) / 그다음 주일의 사회 양식 */
function 사회양식_이번주() { sendHostScript_(upcomingSunday_(new Date())); }
function 사회양식_다음주() { sendHostScript_(plusDays_(upcomingSunday_(new Date()), 7)); }

function sendHostScript_(sunday) {
  const label = fmt_(sunday, 'M/d');
  const m = getMeeting_(sunday);
  if (!m) return report_(`[사회 양식] ${label} 줄을 찾지 못했습니다`, `감독단 시트의 '${SCHEDULE_TAB.replace('{년}', sunday.getFullYear())}' 탭에서 ${label} 주일 줄을 찾지 못했습니다. (초안 탭이면 이름에서 (초안)을 지워 주세요)`);
  if (m.special) return report_(`[사회 양식] ${label} ${m.special} — 성찬식 없음`, `${label} 주일은 ${m.special} 주라서 성찬식 사회 양식을 만들지 않았습니다.`);
  const text = buildHostScript_(m, agendaItems_(sunday));
  const blanks = (text.match(new RegExp(HOST_BLANK, 'g')) || []).length;
  report_(`[사회 양식] ${label} 성찬식${m.fast ? ' (금식주)' : ''}`,
    (blanks ? `⚠ 시트에 아직 없어서 '${HOST_BLANK}'로 비워 둔 곳이 ${blanks}군데 있습니다. 감독단 시트를 채우거나 직접 고쳐 주세요.\n\n` : '')
    + text);
  if (kakaoReady_()) kakaoSend_(`📋 ${label} 성찬식 사회 양식을 메일로 보냈습니다.${m.fast ? ' (금식주)' : ''}`, 'https://mail.google.com', '메일 열기');
}

/** 아젠다 문서에서 그 주일 칸의 '광고' · '스테이크 행사' · '와드 행사' 아래 글머리 내용 (없으면 빈 목록) */
function agendaItems_(sunday) {
  const out = { '광고': [], '스테이크 행사': [], '와드 행사': [] };
  try {
    const body = DocumentApp.openById(fileId_(AGENDA_URL)).getBody();
    const P = DocumentApp.ElementType.PARAGRAPH, LI = DocumentApp.ElementType.LIST_ITEM;
    const kind = el => el.getType();
    const text = el => (kind(el) === P ? el.asParagraph().getText() : kind(el) === LI ? el.asListItem().getText() : '').trim();
    for (let i = 0; i < body.getNumChildren(); i++) {
      if (!SECTION_RE.test(text(body.getChild(i))) || !text(body.getChild(i)).startsWith(fmt_(sunday, 'MM.dd'))) continue;
      let label = '';
      for (let j = i + 1; j < body.getNumChildren(); j++) {
        const el = body.getChild(j), s = text(el);
        if (SECTION_RE.test(s) || SEPARATOR_RE.test(s)) break;
        if (kind(el) === P && AGENDA_SECTIONS.includes(s)) label = s;
        else if (label && kind(el) === LI && s) out[label].push(s);
      }
      break;
    }
  } catch (e) { console.log('아젠다 문서에서 광고를 읽지 못했습니다: ' + e.message); }
  return out;
}

/** 시트의 그 주 순서 + 아젠다의 광고로 사회 양식 글을 만듦 (notes = agendaItems_ 결과) */
function buildHostScript_(m, notes) {
  const or = v => v || HOST_BLANK;
  const who = (raw, fallback) => or(person_(raw, fallback));
  const hon = name => (!name || name === HOST_BLANK ? HOST_BLANK + '님께서' : /님$/.test(name) ? name + '께서' : name + '님께서');   // 이름 + 께서
  const song = (title, josaA, josaB) => title ? `‘${title}’${josa_(title, josaA, josaB)}` : `‘${HOST_BLANK}’${josaB}`;
  const bullets = list => list.map(s => '· ' + s).join('\n');
  const first = notes['광고'], stake = notes['스테이크 행사'], ward = notes['와드 행사'];
  const self = who(m.conducting).replace(/(형제|자매)님$/, '$1');                      // '하민수 형제님' → '하민수 형제 제가'
  const date = fmt_(m.sunday, 'M월 d일');
  const eventLine = (stake.length ? '스테이크 행사 및 ' : '') + '와드 행사';
  const out = [];
  const add = (...lines) => lines.forEach(l => out.push(l));

  // ① 시작 · 광고 · 개회
  add(`안녕하십니까, 녹번와드 회원 여러분.`,
    `${date} 녹번와드 성찬식을 시작하도록 하겠습니다.`, '',
    `오늘 감리는 ${who(m.presiding)},`,
    `사회는 ${self} 제가 맡겠습니다.`,
    `지휘는 ${who(m.chorister, '자매님')}, 반주는 ${who(m.organist, '자매님')} 봉사해주시겠습니다.`, '',
    '⸻', '', '📢 광고사항', '',
    first.length ? '광고사항 전해드립니다.\n' + bullets(first) : '광고사항 전해드립니다.', '',
    '이제 개회찬송으로',
    `찬송가 ${song(m.hymns.openingHymn, '을', '를')} 부르시겠습니다.`, '',
    `이후 개회기도는 ${hon(who(m.openingPrayer))} 해주시겠습니다.`, '',
    `그 다음으로 ${eventLine}를 진행하겠습니다.`);
  if (stake.length) add('', '[스테이크 행사]', bullets(stake));
  if (ward.length) add('', '[와드 행사]', bullets(ward));
  add('', '( 여기까지 하고 착석 )', '');
  if (stake.length) add('(스테이크 행사 후)');
  add('(와드 행사 후)', '', '(자리에서 나와서)', '', '② 성찬식 및 말씀 순서', '',
    '개회를 이끌어주신 분들께 감사드립니다.',
    '이제 성찬식 순서로 들어가겠습니다.', '',
    `성찬찬송으로 ${song(m.hymns.sacramentHymn, '을', '를')} 부르신 뒤,`,
    '신권을 소유한 형제님들께서',
    '성찬을 축복하고 전달해주시겠습니다.', '',
    '(자리에 들어가서 앉기)', '');

  if (m.fast) {                                                              // 금식주: 간증, 회중찬송·마지막 말씀 없음
    add('(성찬이 끝난 후 나와서)', '', HOST_FAST_TEXT, '', '(말씀이 끝난 후)', '', '(자리에서 나와서)',
      '추가 광고사항 전달 드립니다.', '', '', '③ 폐회', '');
  } else {                                                                   // 보통 주: 말씀 → 회중찬송 → 마지막 말씀
    const speakers = [m.talk5, m.talk10].filter(Boolean).map(s => who(s));
    const last = m.lastSpeaker ? (/스테이크/.test(m.lastSpeaker) ? '스테이크에서 오신 분께서' : hon(who(m.lastSpeaker))) : hon(HOST_BLANK);
    add(`그런 뒤에는 ${speakers.length ? hon(speakers.join(', ')) : hon(HOST_BLANK)} 말씀을 전해주시겠습니다.`, '',
      '(말씀이 끝난 뒤)', '말씀을 전해주신 분들께 진심으로 감사드립니다.', '',
      '③ 회중찬송 및 폐회', '',
      `이제 회중찬송으로 ${song(m.hymns.restHymn, '을', '를')} 함께 부르신 후,`,
      `${last} 말씀해주시겠습니다.`, '', '말씀이 끝난 후', '');
  }
  add(`폐회찬송으로 ${song(m.hymns.closingHymn, '을', '를')} 부르신 뒤,`,
    `폐회기도는 ${hon(who(m.closingPrayer))} 해주심으로써 오늘의 성찬식을 마치겠습니다.`,
    '(여기서 추가 안내해도 괜찮다)', '', '감사합니다.');
  return out.join('\n');
}

// ═══════════════ 분기 '주일 예배 순서표' 이미지 ═══════════════

const QUARTER_TITLE = '주일 예배 순서표';
const QUARTER_REMARKS = [
  '순서상에 일정이나 개인적인 사정이 있으시면 하민수 형제에게 미리 말씀해 주시면 수정해 드리겠습니다.',
  '말씀 주제는 대략 한 달 전에 전달드릴 예정입니다. 그 전에 주제를 받아보길 희망하시거나 꼭 하시고 싶은 주제가 있으시면 하민수 형제에게 말씀해 주세요.',
];
const QUARTER_SEND_MONTHS = [2, 5, 8, 11];   // 이 달 28일에 다음 분기 순서표를 보냄 (분기의 둘째 달 끝)
const EVENT_RE = /발표|대회|행사|프로그램|시청/;   // 짙은 칸(교회 행사)으로 칠할 내용

/** 매달 28일 자동 실행 → 2·5·8·11월에만 다음 분기 순서표 발송 */
function 분기순서표자동발송() {
  const now = new Date();
  if (QUARTER_SEND_MONTHS.includes(now.getMonth() + 1)) 순서표보내기_다음분기();
}

function 순서표보내기_다음분기() { sendQuarter_(1); }
function 순서표보내기_이번분기() { sendQuarter_(0); }

/** 2개월 단위 순서표: 1~2월, 3~4월, 5~6월, 7~8월, 9~10월, 11~12월 */
const BIMONTH_SEND_MONTHS = [1, 3, 5, 7, 9, 11];   // 이 달 28일에 다음 2개월 순서표를 보냄 (예: 11월 28일 → 다음 해 1~2월)

/** 매달 28일 자동 실행 → 1·3·5·7·9·11월에만 다음 2개월 순서표 발송 */
function 두달순서표자동발송() {
  const now = new Date();
  if (BIMONTH_SEND_MONTHS.includes(now.getMonth() + 1)) 순서표보내기_다음2개월();
}

function 순서표보내기_다음2개월() { sendBimonth_(1); }
function 순서표보내기_이번2개월() { sendBimonth_(0); }

/** offset 0 = 이번 2개월, 1 = 다음 2개월 */
function sendBimonth_(offset) {
  const now = new Date();
  const start = new Date(now.getFullYear(), Math.floor(now.getMonth() / 2) * 2 + offset * 2, 1);   // 2개월 구간 첫날 (12월 넘어가면 자동으로 다음 해)
  const end = new Date(start.getFullYear(), start.getMonth() + 2, 0);                               // 구간 마지막 날
  sendPeriod_(start, end, '2개월');
}

/** offset 0 = 이번 분기, 1 = 다음 분기 */
function sendQuarter_(offset) {
  const now = new Date();
  const q = Math.floor(now.getMonth() / 3) + offset;
  const start = new Date(now.getFullYear(), q * 3, 1);          // 분기 첫날 (12월 넘어가면 자동으로 다음 해)
  const end = new Date(start.getFullYear(), start.getMonth() + 3, 0); // 분기 마지막 날
  sendPeriod_(start, end, '분기');
}

/** start ~ end 사이 주일 순서표 이미지를 만들어 메일로 보냄 (분기·2개월 공통) */
function sendPeriod_(start, end, kind) {
  const rows = quarterRows_(start, end);
  if (!rows.length) return report_('[순서표] 보낼 주가 없습니다', `${fmt_(start, 'yyyy년 M월')} ${kind} 주일을 시트에서 찾지 못했습니다.`);

  const first = rows[0].sunday, last = rows[rows.length - 1].sunday;
  const subtitle = `${fmt_(first, 'yyyy년 M월 d일')} ~ ${fmt_(last, first.getFullYear() === last.getFullYear() ? 'M월 d일' : 'yyyy년 M월 d일')}`;
  const image = quarterImage_(QUARTER_TITLE, subtitle, rows);
  const text = rows.map(r => `${r.date}  ${r.cells.join(' / ')}`).join('\n');
  MailApp.sendEmail({
    to: Session.getEffectiveUser().getEmail(),
    subject: `[순서표] ${QUARTER_TITLE} ${subtitle}`,
    body: `첨부한 이미지를 저장해서 공유해 주세요.\n\n${text}`,
    attachments: [image],
  });
  console.log(`[순서표] ${subtitle} 메일 보냄\n${text}`);
}

/** 분기 안의 주일마다 한 줄: { date, cells[5칸], span(합칠 칸 수), event(짙은 줄) } */
function quarterRows_(start, end) {
  const rows = [];
  for (let d = upcomingSunday_(start); d <= end; d = plusDays_(d, 7)) {
    const m = getMeeting_(d);
    const date = fmt_(d, 'MM/dd');
    if (!m) continue;                                        // 시트에 없는 주는 뺌
    if (m.special) {                                         // 연차대회 · 스테이크 대회: 줄 전체
      rows.push({ sunday: new Date(d), date, cells: [m.special, '', '', '', ''], span: 5, event: true });
      continue;
    }
    const pray = [m.openingPrayer || '-', m.closingPrayer || '-'];
    if (m.fast || EVENT_RE.test(m.talk5)) {                  // 금식간증 · 초등회 발표 등: 말씀 3칸 합침
      const label = m.fast ? '금식간증' : m.talk5.replace(/\?$/, '');
      rows.push({ sunday: new Date(d), date, cells: [label, '', '', ...pray], span: 3, event: !m.fast });
      continue;
    }
    rows.push({ sunday: new Date(d), date, cells: [m.talk5 || '-', m.talk10 || '-', m.lastSpeaker || '-', ...pray], span: 1, event: false });
  }
  return rows;
}

/** 슬라이드에 표를 그려 PNG 로. 칸마다 사각형을 직접 그려서 (합친 칸 = 넓은 사각형 하나) 구글 슬라이드 API 없이도 칸이 합쳐지고 열 너비도 맞음 */
function quarterImage_(title, subtitle, rows) {
  const BLACK = '#000000', DARK = '#262626', WHITE = '#FFFFFF', TEXT = '#111111', MUTED = '#555555', LINE = '#BBBBBB';
  const CENTER = SlidesApp.ParagraphAlignment.CENTER;
  const MIDDLE = SlidesApp.ContentAlignment.MIDDLE;
  const font = st => { try { st.setFontFamily('Noto Sans KR'); } catch (e) { /* 기본 글꼴 */ } return st; };
  const header = ['날짜', '5분 말씀', '10분 말씀', '마지막 연사', '개회기도', '폐회기도'];

  const pres = SlidesApp.create(title);
  const id = pres.getId();
  const slide = pres.getSlides()[0];
  slide.getPageElements().forEach(e => e.remove());
  const W = pres.getPageWidth(), H = pres.getPageHeight(), M = 18;
  const top = 52, remarkH = 16 + QUARTER_REMARKS.length * 15, legendH = 14;
  const tableH = H - top - legendH - remarkH - 10;

  // 1) 표: 열 너비대로 칸 경계(xs)를 잡고, 칸 하나(또는 합친 칸)마다 사각형 하나
  const widths = [60, 135, 135, 105, 115, 115];
  const scale = (W - 2 * M) / widths.reduce((a, b) => a + b, 0);
  const xs = [M];
  widths.forEach(w => xs.push(xs[xs.length - 1] + w * scale));
  const rowH = tableH / (rows.length + 1);
  const size = rowH >= 22 ? 11 : 10;
  const cell = (c1, c2, r, value, bg, color) => {            // c1~c2 열을 합친 칸 하나 (r = 0 은 머리글)
    const shape = slide.insertShape(SlidesApp.ShapeType.RECTANGLE, xs[c1], top + r * rowH, xs[c2 + 1] - xs[c1], rowH);
    shape.getFill().setSolidFill(bg);
    shape.getBorder().getLineFill().setSolidFill(LINE);
    shape.getBorder().setWeight(0.5);
    if (value !== '') {                                      // 빈 칸은 글자 꾸미기를 건너뜀
      const txt = shape.getText();
      txt.setText(value);
      font(txt.getTextStyle()).setFontSize(size).setBold(false).setForegroundColor(color);
      txt.getParagraphStyle().setParagraphAlignment(CENTER);
    }
    shape.setContentAlignment(MIDDLE);
  };
  header.forEach((h, j) => cell(j, j, 0, h, BLACK, WHITE));
  rows.forEach((r, i) => {
    const bg = r.event ? DARK : WHITE, color = r.event ? WHITE : TEXT;
    cell(0, 0, i + 1, r.date, bg, color);
    if (r.span > 1) {                                        // 합친 칸: 1열부터 span 개 열을 한 칸으로, 남은 열(기도)은 그대로
      cell(1, r.span, i + 1, r.cells[0], bg, color);
      for (let j = r.span + 1; j <= 5; j++) cell(j, j, i + 1, r.cells[j - 1], bg, color);
    } else {
      for (let j = 1; j <= 5; j++) cell(j, j, i + 1, r.cells[j - 1], bg, color);
    }
  });

  // 2) 제목 · 기간 · 표시 안내 · 리마크
  const box = (text, x, y, w, h, size, bold, color) => {
    const b = slide.insertTextBox(text, x, y, w, h);
    font(b.getText().getTextStyle()).setFontSize(size).setBold(bold).setForegroundColor(color);
    b.getText().getParagraphStyle().setParagraphAlignment(CENTER);
    return b;
  };
  box(title, M, 2, W - 2 * M, 30, 20, false, TEXT);
  box(subtitle, M, 30, W - 2 * M, 18, 10, false, TEXT);
  let y = top + tableH + 2;
  const legend = box('표시 안내    ■ 짙은 칸 = 교회 행사', M, y, W - 2 * M, legendH, 8, false, MUTED);
  legend.getText().getParagraphStyle().setParagraphAlignment(SlidesApp.ParagraphAlignment.START);
  y += legendH + 2;
  const bar = slide.insertShape(SlidesApp.ShapeType.RECTANGLE, M, y, W - 2 * M, 14);
  bar.getFill().setSolidFill(BLACK);
  bar.getBorder().setTransparent();
  bar.getText().setText('리마크 (Remark)');
  font(bar.getText().getTextStyle()).setFontSize(8).setBold(false).setForegroundColor(WHITE);
  y += 15;
  QUARTER_REMARKS.forEach((line, i) => {
    const b = box(`${i + 1}.  ${line}`, M, y, W - 2 * M, 14, 7.5, false, TEXT);
    b.getText().getParagraphStyle().setParagraphAlignment(SlidesApp.ParagraphAlignment.START);
    y += 15;
  });
  pres.saveAndClose();

  const blob = UrlFetchApp.fetch(`https://docs.google.com/presentation/d/${id}/export/png?pageid=${slide.getObjectId()}`,
    { headers: { Authorization: 'Bearer ' + ScriptApp.getOAuthToken() } }).getBlob().setName(`${title}.png`);
  DriveApp.getFileById(id).setTrashed(true);
  return blob;
}

/** 월간 작업: 반주표 이미지 · 내년 순서표 초안 */
const SENDER = '녹번와드 감독단';
// 매주 월요일 자동 발송: 몇 주 뒤 주일을 보낼지 (여러 개 가능 → [4, 5])
const NOTICE_WEEKS = [5];       // 주제 안내 (말씀·기도 부탁)   1~6 중 선택
const REMIND_WEEKS = [0];       // 리마인드   0 = 이번 주, 1 = 다음 주 …
const DRAFT_YEAR = 2027;        // 내년순서표만들기 로 만들 연도

const NOT_PERSON_RE = /간증|대회|스테이크|발표|선교사|장로님|성찬식|방문|\?/;

// 내년 순서표 사람 설정
const DRAFT_EXCLUDE = ['이선득', '이선희', '윤석주', '조선희', '윤미정', '이영석', '이명화', '정동찬', '정동환', '정나연'];   // 말씀·기도 모두 빼기
const FOREIGN_NAMES = ['제니퍼', '크리스', '모니카', '쉬프', '윙크필드', '크럼퍼', '맥아서', '프린시페', '열'];                  // 외국 이름은 뺌 (이름에 '장로'·'자매'가 붙은 선교사님도 자동으로 뺌)
const DRAFT_NOT_PERSON_RE = /간증|대회|스테이크|발표|선교사|장로|자매|형제|성찬식|방문|\?|[A-Za-z]/;
// 마지막 말씀 올해 횟수: 숫자 = 그 횟수 / [최소, 최대] = 칸이 남으면 최대까지
// 여기 없는 분은 마지막 말씀을 안 함. 이름이 명단에 없으면 입력한 그대로 넣고,
// 한 글자만 다른 명단 이름이 딱 한 분이면 그 분으로 봄 (예: 백연순 → 백연숙)
const LAST_QUOTA = {
  '하민수': [2, 3], '조해준': [2, 3], '이희언': [2, 3],
  '손병호': 2, '손정균': 2, '하태완': 2, '유종욱': 2,
  '김도현': 1, '강성관': 1, '이정인': 1, '백연순': 1, '안영태': 1, '김형태': 1, '이상기': 1, '박찬식': 1,
};
const NEW_MEMBERS = [                                           // 새로 추가 — 1분기 안에 한 번씩 꼭 넣음
  ['조윤', 'M'], ['임만권', 'M'], ['지준원', 'M'], ['고남현', 'M'],  // M = 형제님
  ['김명희', 'F'], ['서라정', 'F'],                                  // F = 자매님
];
const CHORISTER_PAUSE = { '강경숙': 3 };   // 지휘에서 빼는 분: 이름 → 몇 월까지 (3 = 1분기까지). 그 뒤부터는 다시 지휘
const RECENT_GAP = 1.0;             // 작년에 최근 맡으신 분은, 평소 주기(52÷작년 횟수)의 이 비율만큼 지난 뒤에야 올해 첫 순서 (클수록 더 뒤로)
const NEW_MEMBER_CAP = { '고남현': 1 };   // 새로 오신 분 중 횟수를 따로 정할 분: 이름 → 1년에 맡을 횟수 (기도만, 말씀 없음)
const COUNT_MAP = {};                // 작년 횟수(말씀+기도 합계) → 올해 횟수로 일부러 바꾸고 싶을 때만 (예: { 1: 2, 2: 3 }). 비워 두면 작년과 비슷하게
const COUNT_MAX = 99;                // 이보다 많이 하던 분은 이 횟수로 줄임 (예: 4). 99 = 줄이지 않음
const FEWER = { '진윤기': 1, '유도연': 1 };   // 작년보다 이만큼 덜 맡길 분 (그래도 최소 1번)
const ADD_PEOPLE = { '박현민': 2 };   // 작년 기록이 없어도 꼭 넣을 분: 이름 → 1년 횟수 (기도). 작년 기록이 있으면 작년 횟수대로
const UNTIL_MONTH = { '박현민': 4 };   // 이 분은 이 달(4 = 4월)까지만 순서를 넣음
const GENDER_OVERRIDE = {};          // 성별을 직접 알려 줄 분: { '홍연재': 'F', '진윤기': 'M' }  (M = 형제님, F = 자매님). 명단에 없는 분이 많을 때 채우면 개회=형제·폐회=자매가 정확해짐
const NEW_MEMBER_MIN = 2;           // 새로 추가한 분이 1년에 맡을 최소 횟수 (기도부터 넣음)
const NEW_HYMN_NTH = 3;             // 매달 몇째 주일에 새로운 찬송가를 부르는지
const NEW_HYMN_NAME = '새로운 찬송가'; // 그 주 회중찬송 칸에 적힐 이름
const COUNT_SOURCE = 'auto';        // 작년 횟수를 어디서 셀지: 'auto' | 'tab'(작년 탭) | 'roster'(장로정원회·상호부조회 탭 횟수 열)
const FULL_YEAR_ROWS = 40;          // auto 일 때, 작년 탭 주일 줄이 이만큼 이상이면 작년 탭을 믿음
// ───────── ③ 1년치 순서표 초안 ─────────

/**
 * 규칙
 *  · 사회: 감독단(부름현황 탭의 감독 → 1보좌 → 2보좌) 순서대로
 *  · 지휘: 작년 첫째 주에 가장 많이 한 분 / 그 외 주에 가장 많이 한 분 (CHORISTER_PAUSE 의 분은 그 달까지 빼고 다음 분이 대신)
 *  · 반주: 작년 마지막 분기에 가장 많이 한 두 분이 번갈아
 *  · 첫째 주: 금식간증 (말씀 없음, 회중찬송 없음)
 *  · 4·10월 둘째 주: 연차대회 시청 / 3·9월 둘째 주: 스테이크 대회 (날짜 확인 필요)
 *  · 그 밖의 둘째 주: 마지막 연사 = 스테이크
 *  · 5월 셋째 주: 와드대회, 11월 마지막 주: 초등회 발표 (확인 필요)
 *  · 매달 셋째 주일: 회중찬송 = '새로운 찬송가'
 *  · 5분 말씀 · 10분 말씀 · 개회기도 · 폐회기도: 사람마다 '작년에 맡은 횟수'를 그대로 올해도 맡김
 *      (3번 했으면 3번, 1번 했으면 1번). 5분 말씀을 하던 분은 5분에만, 10분을 하던 분은 10분에만 넣음.
 *      - 올해 칸 수가 작년과 다르면 비율로 늘리거나 줄임 (최대잔여법: 합이 같으면 그대로).
 *      - 주기: 작년 마지막으로 맡은 시기부터 같은 간격으로 이어서 배치 (횟수 T번이면 52÷T 주 간격).
 *      - 같은 주에 두 번 안 넣고, 간격이 너무 좁으면 피하고, 한 주에 형제·자매가 섞이게 함.
 *  · 개회기도는 형제님만, 폐회기도는 자매님만 (작년에 반대로 하셨어도 올해는 맞는 쪽으로 바꿔 횟수를 이어 감)
 *  · 빈도는 작년과 비슷하게 (1번 하신 분은 1번). 개회기도는 형제님만·폐회기도는 자매님만으로 바뀐 만큼, 칸 수가 맞도록
 *      많이 하는 분부터 조금 덜고 적게 하는 분부터 조금 더함. FEWER 의 분은 작년보다 덜, ADD_PEOPLE 의 분은 기록이 없어도 넣음.
 *      (COUNT_MAP·COUNT_MAX 를 채우면 횟수를 일부러 늘리거나 줄일 수도 있음. 새로 오신 분과 감독단은 제외.)
 *  · UNTIL_MONTH 의 분은 그 달까지의 주에만 넣음.
 *  · 칸에 '1보좌 / 최길순'처럼 직책·호칭이 섞여 있거나 여러 분이 적혀 있어도 사람 이름만 뽑아서 각각 셈.
 *  · 마지막 말씀: LAST_QUOTA 에 적은 분만, 적은 횟수대로 (칸이 남으면 비워 두고 날짜 칸에 메모)
 *  · 새로 추가한 분(NEW_MEMBERS)은 1분기 안에 먼저 넣음.
 *  · 제외: DRAFT_EXCLUDE · 외국 이름(FOREIGN_NAMES) · 작년 탭 아래 '기도 & 말씀 어렵다고 하신분'과 '참고사항'에 적힌 분
 *          · 활동 중이 아닌 분 · 감독단(사회·마지막 말씀만)
 *  · 찬송: 개회 1~57 / 성찬 105~121 / 회중 58~104 / 폐회 138~195 를 섞어서 돌아가며
 *    (한 바퀴 다 쓰기 전엔 같은 찬송 안 나옴). 부활절 122~124, 12월은 성탄 찬송 125~137.
 *  · 모양: 작년 탭을 통째로 복사해서 서식·수식·병합은 그대로, 값만 바꿈. 확인할 주는 날짜 칸 메모로.
 */
function buildYearDraft_(year) {
  const ss = source_();
  const prevTab = ss.getSheetByName(SCHEDULE_TAB.replace('{년}', year - 1));
  if (!prevTab) throw new Error(`'${year - 1}년 성찬식' 탭이 없습니다.`);
  const COLS = 19; // A~S (작년 탭과 같은 열)

  // 1) 작년 탭을 통째로 복사 → 서식·수식·병합·열 너비·조건부 서식이 그대로
  const name = `${year}년 성찬식 (초안)`;
  const old = ss.getSheetByName(name);
  if (old) ss.deleteSheet(old);
  const sheet = prevTab.copyTo(ss).setName(name);
  ss.setActiveSheet(sheet);
  ss.moveActiveSheet(prevTab.getIndex() + 1);

  // 2) 작년 탭에서 주일 줄 위치와, 열마다 쓰던 수식(R1C1 = 상대 위치 수식) 찾기
  const values = prevTab.getDataRange().getValues();
  const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '날짜'));
  const dateCol = values[hr].findIndex(v => String(v).trim() === '날짜');
  const sundayRows = [];
  values.forEach((row, i) => { if (i > hr && monthDay_(row[dateCol])) sundayRows.push(i + 1); });
  const firstRow = sundayRows[0];
  const lastRow = sundayRows[sundayRows.length - 1];
  const dateIsDate = values[firstRow - 1][dateCol] instanceof Date;
  const f = prevTab.getRange(1, 1, values.length, COLS).getFormulasR1C1();
  const formulaCols = {};
  for (let c = 0; c < COLS; c++) {
    const n = {};
    sundayRows.forEach(r => { if (f[r - 1][c]) n[f[r - 1][c]] = (n[f[r - 1][c]] || 0) + 1; });
    const best = Object.keys(n).sort((x, y) => n[y] - n[x])[0];
    if (best && n[best] >= sundayRows.length / 3) formulaCols[c] = best;
  }

  // 3) 올해 내용 만들기
  const rand = seededRandom_(year);
  const prev = readTable_(prevTab);
  const bishopric = bishopric_();
  const music = musicRule_(prev);
  const book = hymnBook_();
  const range = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i).filter(n => book[n]);
  const hymn = {
    open: cycle_(range(1, 57), rand), sacrament: cycle_(range(105, 121), rand),
    rest: cycle_(range(58, 104), rand), close: cycle_(range(138, 195), rand), xmas: cycle_(range(125, 137), rand),
  };
  const h = n => (n ? [n, book[n] || ''] : ['', '']);
  const easter = fmt_(easterSunday_(year), 'MM-dd');

  const weeks = yearWeeks_(year, bishopric);
  const plan = planPeople_(weeks, prev, year - 1, prevTab, bishopric, rand);

  const rows = [], meta = [], merges = [];
  weeks.forEach((wk, w) => {
    const d = wk.d, month = wk.month;
    const r = firstRow + rows.length; // 시트 행 번호
    const row = new Array(COLS).fill('');
    const info = { special: false, note: '', textCols: [] };
    // 날짜는 DATE 수식으로 써서 시트의 시간대 기준으로 정확히 그 날이 되게 함 (아래 4)에서 값으로 바꿈)
    // (new Date 를 그대로 쓰면 스크립트 시간대와 시트 시간대가 다를 때 하루 앞당겨짐)
    const [yy, mm, dd] = [d.getFullYear(), d.getMonth() + 1, d.getDate()];
    row[2] = dateIsDate ? `=DATE(${yy},${mm},${dd})` : `${String(mm).padStart(2, '0')}/${String(dd).padStart(2, '0')}`;

    if (wk.special) {
      row[3] = wk.special;
      info.special = true;
      if (wk.special === '스테이크 대회') info.note = '스테이크 대회 날짜 확인 필요';
      merges.push([r, 4, 1, 16]);
      rows.push(row);
      meta.push(info);
      return;
    }

    const fast = wk.fast;
    row[3] = wk.social;
    const pickChor = list => list.find(n => !(CHORISTER_PAUSE[n] && month <= CHORISTER_PAUSE[n])) || '';   // 쉬는 분은 건너뛰고 다음 분
    row[4] = pickChor(fast ? music.choristersFirst : music.choristersOther);
    if (!row[4]) info.note = '지휘 미정 — 직접 배정';
    row[5] = music.organists.length ? music.organists[w % music.organists.length] : '';

    // 말씀 · 기도 (planPeople_ 가 사람별 횟수·주기에 맞춰 짜 둔 것)
    const pl = plan.weeks[w];
    if (fast || wk.program) {
      row[6] = fast ? '금식간증' : wk.program;
      merges.push([r, 7, 1, 3]);
      if (wk.program) info.note = `${wk.program} 확인 필요`;
    } else {
      row[6] = pl.talk5;
      row[7] = pl.talk10;
      row[8] = wk.nth === 2 ? '스테이크' : pl.last;
      if (wk.nth !== 2 && !pl.last) info.note = '마지막 말씀 미정 — 직접 배정';
    }
    row[9] = pl.open;
    row[10] = pl.close;

    // 찬송 (제목 칸에 작년처럼 수식이 있으면 아래 4)에서 수식으로 덮어씀)
    const isEaster = fmt_(d, 'MM-dd') === easter;
    const xmas = month === 12;
    const newHymn = wk.nth === NEW_HYMN_NTH;               // 매달 셋째 주: 새로운 찬송가
    [row[11], row[12]] = h(isEaster ? 122 : xmas ? hymn.xmas() : hymn.open());
    [row[13], row[14]] = h(hymn.sacrament());
    if (newHymn) {
      [row[15], row[16]] = ['', NEW_HYMN_NAME];
      info.textCols.push(16);                              // 이 칸은 수식으로 덮지 않음
    } else {
      [row[15], row[16]] = fast ? ['', ''] : h(isEaster ? 123 : xmas ? hymn.xmas() : hymn.rest());
    }
    [row[17], row[18]] = h(isEaster ? 124 : xmas ? hymn.xmas() : hymn.close());
    if (isEaster) info.note = '부활절';
    rows.push(row);
    meta.push(info);
  });

  // 마지막 점검: 완성된 표(사회~폐회기도 칸)에 빼기로 한 분이 들어갔는지
  const leaked = [];
  rows.forEach((row, i) => {
    for (let c = 3; c <= 10; c++) splitNames_(row[c]).forEach(n => {
      if (DRAFT_EXCLUDE.includes(n) || isForeign_(n)) leaked.push(`${fmt_(sundayOf_(year, i), 'M/d')} ${n}`);
    });
  });

  // 년도·분기 칸 (작년처럼 병합)
  rows[0][0] = year;
  merges.push([firstRow, 1, rows.length, 1]);
  [0, 1, 2, 3].forEach(q => {
    const idx = rows.map((row, i) => i).filter(i => Math.floor((Number(fmt_(sundayOf_(year, i), 'M')) - 1) / 3) === q);
    if (!idx.length) return;
    rows[idx[0]][1] = `${q + 1}분기`;
    merges.push([firstRow + idx[0], 2, idx.length, 1]);
  });

  // 4) 주일 줄 수가 작년과 다르면 줄 늘리기/비우기 → 값 쓰기 → 수식 넣기 → 병합 → 메모
  const extra = rows.length - sundayRows.length;
  if (extra > 0) {
    sheet.insertRowsAfter(lastRow, extra);
    sheet.getRange(lastRow, 1, 1, COLS).copyTo(sheet.getRange(lastRow + 1, 1, extra, COLS), { formatOnly: true });
  }
  const area = sheet.getRange(firstRow, 1, Math.max(rows.length, sundayRows.length), COLS);
  area.breakApart();
  area.clearContent();
  area.clearNote();
  sheet.getRange(firstRow, 1, rows.length, COLS).setValues(rows);
  sheet.getRange(firstRow, 4, rows.length, 8).setFontWeight('normal');   // 사회~폐회기도 이름 칸은 굵게 하지 않음 (작년 탭에서 굵게 되어 있어도 보통 글씨로)
  SpreadsheetApp.flush();
  const dates = sheet.getRange(firstRow, 3, rows.length, 1);
  dates.copyTo(dates, { contentsOnly: true }); // =DATE(…) 수식 → 날짜 값
  rows.forEach((row, i) => {
    if (meta[i].special) return;
    Object.keys(formulaCols).forEach(c => {
      if (meta[i].textCols.includes(Number(c))) return;   // '새로운 찬송가' 글자 칸
      sheet.getRange(firstRow + i, Number(c) + 1).setFormulaR1C1(formulaCols[c]);
    });
  });
  merges.forEach(([r, c, nr, nc]) => sheet.getRange(r, c, nr, nc).merge());
  meta.forEach((info, i) => { if (info.note) sheet.getRange(firstRow + i, dateCol + 1).setNote(info.note); });

  const fCols = Object.keys(formulaCols).map(c => String.fromCharCode(65 + Number(c))).join(', ') || '없음';
  report_(`[순서표 초안] ${year}년 성찬식 (초안) 탭을 만들었습니다`,
    `${year - 1}년 탭을 복사해서 서식·수식을 그대로 두고 값만 바꿨습니다. (수식을 그대로 넣은 열: ${fCols})\n\n`
    + `사회: ${bishopric.join(' → ')}\n지휘: 첫째 주 ${music.choristersFirst.slice(0, 2).join(', ')} / 그 외 ${music.choristersOther.slice(0, 2).join(', ')} (앞 분 우선)\n`
    + Object.keys(CHORISTER_PAUSE).map(n => `지휘 쉼: ${n} (${CHORISTER_PAUSE[n]}월까지, 그동안은 다음 분이 대신)\n`).join('')
    + `반주: ${music.organists.join(', ')} 번갈아\n`
    + `매달 ${NEW_HYMN_NTH}째 주일 회중찬송: ${NEW_HYMN_NAME}\n\n`
    + plan.report
    + (leaked.length ? `\n\n⚠ 빼기로 한 분이 표에 들어가 있습니다. 직접 지워 주세요: ${leaked.join(', ')}` : `\n\n빼기로 한 분 점검: 표에 없음 (DRAFT_EXCLUDE ${DRAFT_EXCLUDE.length}명 + 외국 이름 ${FOREIGN_NAMES.length}개)`)
    + `\n\n날짜 칸에 메모(오른쪽 위 작은 표시)가 달린 주를 확인하고, 다 고친 뒤 탭 이름을 '${year}년 성찬식'으로 바꾸면 아젠다 자동화가 이 탭을 읽습니다.`,
    `${ss.getUrl()}#gid=${sheet.getSheetId()}`);
}

/** year 년의 i 번째 주일 */
function sundayOf_(year, i) {
  return plusDays_(upcomingSunday_(new Date(year, 0, 1)), 7 * i);
}

/** 올해 주일 목록 + 주마다의 형태
 *  kind: 'special'(대회, 칸 없음) / 'short'(금식간증·행사: 기도만) / 'regular'(5분·10분·마지막 말씀 + 기도) */
function yearWeeks_(year, bishopric) {
  const weeks = [];
  let meetingNo = 0;
  for (let d = upcomingSunday_(new Date(year, 0, 1)); d.getFullYear() === year; d = plusDays_(d, 7)) {
    const month = d.getMonth() + 1, nth = Math.ceil(d.getDate() / 7);
    const isLast = plusDays_(d, 7).getMonth() !== d.getMonth();
    const special = (month === 4 || month === 10) && nth === 2 ? '연차대회 시청'
      : (month === 3 || month === 9) && nth === 2 ? '스테이크 대회' : '';
    const fast = !special && nth === 1;
    const program = special || fast ? '' : month === 5 && nth === 3 ? '와드대회' : month === 11 && isLast ? '초등회 발표' : '';
    weeks.push({
      d: new Date(d), month, nth, isLast, special, fast, program,
      kind: special ? 'special' : fast || program ? 'short' : 'regular',
      social: special ? '' : bishopric[meetingNo++ % bishopric.length] || '',   // 사회 (감독단 순서대로)
    });
  }
  return weeks;
}

/**
 * 말씀·기도 배치 (이 파일에서 가장 중요한 부분)
 *  1) 사람마다 작년에 몇 번 했는지 센다 (5분 말씀 / 10분 말씀 / 개회기도 / 폐회기도)
 *  2) 마지막 말씀은 LAST_QUOTA 에 적은 횟수대로
 *  3) 올해 칸 수에 맞춰 횟수를 정한다 (작년과 칸 수가 같으면 횟수도 그대로)
 *  4) 횟수 T번인 사람은 52÷T 주 간격으로, 작년 마지막 시기 다음부터 이어서 '목표 주'를 잡는다
 *     (작년 후반에 맡으신 분은 평소 주기가 지난 뒤에야 올해 첫 순서 → 중간·뒤쪽)
 *  5) 목표 주 순서대로 빈 칸에 앉힌 뒤, 같은 주 겹침·너무 좁은 간격·성별 쏠림을 서로 바꿔 가며 고친다
 */
function planPeople_(weeks, prevRows, prevYear, prevTab, bishopric, rand) {
  const N = weeks.length;
  const hist = tabHistory_(prevRows, prevYear);
  const roster = rosterInfo_();
  const useTab = COUNT_SOURCE === 'tab' || (COUNT_SOURCE === 'auto' && hist.meetings >= FULL_YEAR_ROWS);
  const known = new Set([...Object.keys(roster), ...Object.keys(hist.who), ...callingNames_()]);   // 부름현황 이름도 참고
  const memo = memoInfo_(prevTab, known);
  const newNames = NEW_MEMBERS.map(([n]) => n);
  const zero = () => ({ talk5: 0, talk10: 0, last: 0, open: 0, close: 0 });
  const notes = [];                                                        // 보고서에 적을 확인 사항

  // 마지막 말씀 명단 (이름 확인)
  const lastWant = {};                                                     // 이름 → [최소, 최대]
  Object.keys(LAST_QUOTA).forEach(key => {
    const nm = resolveName_(key, known);
    if (nm !== key) notes.push(`'${key}'은(는) 명단의 '${nm}'(으)로 봤습니다`);
    else if (!known.has(key)) notes.push(`'${key}'은(는) 장로정원회·상호부조회·부름현황에 없어 입력한 그대로 넣었습니다 (오타면 LAST_QUOTA 를 고쳐 주세요)`);
    const v = LAST_QUOTA[key];
    lastWant[nm] = Array.isArray(v) ? v : [v, v];
  });
  const lastNames = Object.keys(lastWant);
  const memoBlocked = new Set([...memo.hard, ...memo.note].filter(n => !newNames.includes(n) && !lastNames.includes(n)));

  // 1) 사람 모으기 + 작년 횟수
  const names = new Set(Object.keys(hist.who));
  if (!useTab) Object.keys(roster).forEach(n => names.add(n));
  newNames.concat(lastNames).concat(Object.keys(ADD_PEOPLE)).forEach(n => names.add(n));

  const skipped = [], unknownGender = [];
  let P = [];
  names.forEach(nm => {
    const r = roster[nm], hs = hist.who[nm];
    const isNew = newNames.includes(nm), isLast = lastNames.includes(nm), isBishop = bishopric.includes(nm);
    const c = Object.assign(zero(), useTab || !r ? hs : r.c);
    const had = c.talk5 + c.talk10 + c.last + c.open + c.close > 0;
    const why = DRAFT_EXCLUDE.includes(nm) ? '지정'
      : DRAFT_NOT_PERSON_RE.test(nm) || isForeign_(nm) ? '외국 이름·선교사'
        : memoBlocked.has(nm) ? '시트 아래 메모'
          : r && r.status !== '활동' && !isNew && !isLast && ADD_PEOPLE[nm] === undefined && UNTIL_MONTH[nm] === undefined ? `명단 상태 ${r.status}` : '';
    if (why) { if (had) skipped.push(`${nm}(${why})`); return; }
    const d = {                                                         // 올해 맡을 만큼의 '요구 횟수'
      talk5: isBishop ? 0 : c.talk5,                                    // 5분 하던 분은 5분에만
      talk10: isBishop ? 0 : c.talk10 + (isLast ? 0 : c.last),          // 10분 하던 분은 10분에만 (마지막 말씀에서 빠진 분은 10분으로)
      open: isBishop ? 0 : c.open,
      close: isBishop ? 0 : c.close,
    };
    const g = genderOf_(nm, r);
    if (!isBishop && g === 'M') { d.open += d.close; d.close = 0; }       // 개회기도는 형제님만
    else if (!isBishop && g === 'F') { d.close += d.open; d.open = 0; }   // 폐회기도는 자매님만
    else if (!isBishop && d.open + d.close > 0) unknownGender.push(nm);
    if (isNew) {
      const cap = NEW_MEMBER_CAP[nm];
      if (cap !== undefined) d.talk5 = d.talk10 = d.open = d.close = 0;   // 정해 준 횟수만큼 기도만
      const prayer = g === 'F' ? 'close' : 'open';
      for (let t = d.talk5 + d.talk10 + d.open + d.close; t < (cap !== undefined ? cap : NEW_MEMBER_MIN); t++) d[prayer]++;
    }
    if (ADD_PEOPLE[nm] !== undefined && !d.talk5 && !d.talk10 && !d.open && !d.close) d[g === 'F' ? 'close' : 'open'] = ADD_PEOPLE[nm];   // 기록이 없어도 넣을 분
    if (!isLast && !d.talk5 && !d.talk10 && !d.open && !d.close) return;  // 작년에 한 번도 안 한 분은 올해도 없음
    P.push({
      name: nm, g, isNew, isLast, isBishop, c, d, d0: Object.assign({}, d), q: zero(),
      want: isLast ? lastWant[nm] : null,
      lastWeek: hs && hs.weeks.length ? Math.max.apply(null, hs.weeks) : null,
      until: UNTIL_MONTH[nm] !== undefined ? weeks.reduce((a, wk, w) => (wk.month <= UNTIL_MONTH[nm] ? w : a), -1) : undefined,   // 이 주까지만
      tg: [],
    });
  });

  // 2) 올해 칸 수에 맞춰 횟수 정하기
  const S = { talk5: 0, talk10: 0, last: 0, open: 0, close: 0 };
  weeks.forEach(wk => {
    if (wk.kind === 'special') return;
    S.open++; S.close++;
    if (wk.kind === 'regular') { S.talk5++; S.talk10++; if (wk.nth !== 2) S.last++; }
  });
  const ROLES = ['talk5', 'talk10', 'last', 'open', 'close'];
  const demandSum = {};                                                    // 조정 전(작년 기준) 역할별 합계
  ['talk5', 'talk10', 'open', 'close'].forEach(role => { demandSum[role] = P.reduce((a, p) => a + p.d[role], 0); });
  // 마지막 말씀: 적어 준 횟수대로 (최소부터 채우고, 칸이 남으면 [최소, 최대] 분들을 최대까지 한 번씩 돌려가며)
  const lp = P.filter(p => p.isLast);
  const mins = lp.map(p => p.want[0]);
  const minSum = mins.reduce((a, b) => a + b, 0);
  let lastQ, leftover = 0;
  if (minSum >= S.last) {
    lastQ = fitQuota_(mins, S.last);
    if (minSum > S.last) notes.push(`마지막 말씀 칸(${S.last})보다 지정 횟수(${minSum})가 많아 비율로 줄였습니다`);
  } else {
    lastQ = mins.slice();
    let rest = S.last - minSum;
    for (let k = 0; rest > 0 && lastQ.some((q, i) => q < lp[i].want[1]); k++) {
      const i = k % lp.length;
      if (lastQ[i] < lp[i].want[1]) { lastQ[i]++; rest--; }
    }
    leftover = rest;
  }
  lp.forEach((p, i) => { p.q.last = lastQ[i]; });
  demandSum.last = minSum;
  if (leftover > 0) {                                                       // 남은 마지막 말씀 칸은 '미정'으로 비워 둠
    P.push({ name: '', blank: true, g: '?', isNew: false, isLast: true, c: zero(), d: zero(), q: Object.assign(zero(), { last: leftover }), want: null, lastWeek: null, tg: [] });
    notes.push(`마지막 말씀 ${leftover}칸은 지정하신 횟수로 다 채우고 남아서 비워 두었습니다 (날짜 칸에 '미정' 메모)`);
  }
  if (unknownGender.length) notes.push(`성별을 못 찾은 분(${unknownGender.join(', ')})은 개회·폐회기도 모두 가능하게 두었습니다`);
  // 작년 횟수(말씀+기도 합계)를 COUNT_MAP·COUNT_MAX 대로 늘리고 줄임 (줄일 때는 기도부터, 늘릴 때는 기도를 더함)
  const totalOf = p => p.d.talk5 + p.d.talk10 + p.d.open + p.d.close + p.q.last;
  const mapTotal = n => (n > COUNT_MAX ? COUNT_MAX : COUNT_MAP[n] !== undefined ? COUNT_MAP[n] : n);
  P.forEach(p => {
    if (p.blank || p.isNew || p.isBishop) return;                          // 새로 오신 분·감독단은 그대로
    let diff = mapTotal(totalOf(p)) - totalOf(p);
    const dropOne = () => {                                                // 한 번 덜기: 기도부터, 그다음 말씀
      const pray = ['open', 'close'].filter(r => p.d[r] > 0).sort((a, b) => p.d[b] - p.d[a]);
      const talk = ['talk5', 'talk10'].filter(r => p.d[r] > 0).sort((a, b) => p.d[b] - p.d[a]);
      const r = pray[0] || talk[0];
      if (!r) return false;
      p.d[r]--;
      return true;
    };
    while (diff < 0 && dropOne()) diff++;
    for (; diff > 0; diff--) p.d[p.g === 'F' ? 'close' : 'open']++;
    for (let k = 0; k < (FEWER[p.name] || 0) && totalOf(p) > 1; k++) dropOne();   // 진윤기·유도연처럼 줄이기로 한 분
  });
  // 역할별 칸 수에 딱 맞추기: 남으면 합계가 많은 분부터 덜고, 모자라면 합계가 적은 분부터 더함 (5분은 5분 하던 분만, 개회는 형제님만, 폐회는 자매님만)
  ['talk5', 'talk10', 'open', 'close'].forEach(role => {
    const pinned = P.filter(p => p.isNew && p.d[role] > 0);                // 새로 오신 분은 정한 횟수 그대로
    const free = P.filter(p => !p.blank && !p.isNew && !p.isBishop);
    pinned.forEach(p => { p.q[role] = p.d[role]; });
    const target = Math.max(0, S[role] - pinned.reduce((a, p) => a + p.q[role], 0));
    const byName = (a, b) => (a.name < b.name ? -1 : 1);
    const can = p => !FEWER[p.name] && (p.d[role] > 0 || ((role === 'open' ? p.g !== 'F' : role === 'close' ? p.g !== 'M' : false) && totalOf(p) < COUNT_MAX));   // 줄이기로 한 분은 더하지 않음
    let sum = free.reduce((a, p) => a + p.d[role], 0);
    for (let guard = 0; sum > target && guard < 999; guard++) {
      const c = free.filter(p => p.d[role] > 0).sort((a, b) => b.d[role] - a.d[role] || totalOf(b) - totalOf(a) || byName(a, b))[0];   // 그 역할을 가장 많이 맡던 분부터 덜음
      if (!c) break;
      c.d[role]--; sum--;
    }
    for (let guard = 0; sum < target && guard < 999; guard++) {
      const c = free.filter(can).sort((a, b) => (a.d[role] > 0 ? 0 : 1) - (b.d[role] > 0 ? 0 : 1) || a.d[role] - b.d[role] || totalOf(a) - totalOf(b) || byName(a, b))[0];   // 그 역할을 맡던 분들에게 먼저 한 번씩 고르게 더함
      if (!c) break;
      c.d[role]++; sum++;
    }
    free.forEach(p => { p.q[role] = p.d[role]; });
  });
  P = P.filter(p => ROLES.some(role => p.q[role] > 0));

  // 3) 목표 주 (주기)
  P.forEach(p => {
    const T = ROLES.reduce((a, role) => a + p.q[role], 0);
    const win = p.until !== undefined ? p.until + 1 : N;                          // 박현민처럼 몇 월까지만 넣는 분은 그 안에서만
    const interval = win / T;
    p.T = T;
    p.minGap = Math.max(2, Math.floor(interval * 0.5));
    const phase = p.until !== undefined ? interval / 2                            // 정해 준 달까지의 주 안에 고르게
      : p.isNew ? rand() * Math.min(interval, 12)                                 // 새로 온 분: 첫 번째가 1분기 안
      : p.lastWeek === null ? rand() * interval                                   // 기록이 없으면 아무 데서나
        : ((p.lastWeek % interval) + interval) % interval;                        // 작년 마지막 시기에서 이어서
    // 작년 후반에 맡으신 분은 평소 주기가 지난 뒤에야 올해 첫 순서 (주기가 길수록 더 뒤로)
    const realCount = ROLES.reduce((a, role) => a + (p.c[role] || 0), 0);
    p.minFirst = 0;
    if (!p.isNew && p.until === undefined && p.lastWeek !== null && realCount > 0)
      p.minFirst = Math.min(N - 1, Math.max(0, Math.round(RECENT_GAP * 52 / realCount) - (52 - p.lastWeek)));
    let t0 = Math.max(phase, p.minFirst);
    const step = t0 > phase && T > 1 ? Math.min(interval, (N - 1 - t0) / (T - 1)) : interval;   // 뒤로 밀렸으면 간격을 조금 줄여 올해 안에 다 들어가게
    const used = zero();
    for (let k = 0; k < T; k++) {
      let best = null, bd = -1e9;
      ROLES.forEach(role => {                                                       // 역할이 고르게 섞이도록
        const dv = p.q[role] * (k + 1) / T - used[role];
        if (used[role] < p.q[role] && dv > bd) { bd = dv; best = role; }
      });
      used[best]++;
      p.tg.push({ role: best, t: t0 + k * step });
    }
  });

  // 4) 칸 만들기 → 목표 주 순서대로 앉히기
  const slots = [];                                          // { w, role }
  weeks.forEach((wk, w) => {
    if (wk.kind === 'special') return;
    slots.push({ w, role: 'open' }, { w, role: 'close' });
    if (wk.kind === 'regular') {
      slots.push({ w, role: 'talk5' }, { w, role: 'talk10' });
      if (wk.nth !== 2) slots.push({ w, role: 'last' });
    }
  });
  const byRole = {}, slotsOfWeek = weeks.map(() => []);
  ROLES.forEach(role => { byRole[role] = []; });
  slots.forEach((s, id) => { byRole[s.role].push(id); slotsOfWeek[s.w].push(id); });
  const who = new Array(slots.length).fill(-1);
  const slotsOf = P.map(() => []);
  ROLES.forEach(role => {
    const tg = [];
    P.forEach((p, pi) => p.tg.forEach(t => { if (t.role === role) tg.push({ pi, t: t.t }); }));
    tg.sort((a, b) => a.t - b.t || a.pi - b.pi);
    tg.forEach((t, i) => { if (i < byRole[role].length) who[byRole[role][i]] = t.pi; });
  });
  who.forEach((pi, id) => { if (pi >= 0) slotsOf[pi].push(id); });

  // 5) 겹침·간격·성별 쏠림을 서로 바꿔 가며 고치기
  const q1End = weeks.reduce((a, wk, w) => (wk.month <= 3 ? w : a), 0);        // 1분기 마지막 주 번호
  const personCost = pi => {
    const p = P[pi];
    if (p.blank) return 0;                                                       // '미정' 칸은 어디든 괜찮음
    const ws = slotsOf[pi].map(id => slots[id].w).sort((a, b) => a - b);
    let c = 0;
    ws.forEach((w, k) => { c += Math.abs(w - p.tg[k].t); });                    // 목표 주에서 벗어난 만큼
    for (let k = 1; k < ws.length; k++) {
      const g = ws[k] - ws[k - 1];
      if (g === 0) c += 1000;                                                    // 같은 주에 두 번
      else if (g < p.minGap) c += 15 * (p.minGap - g);                           // 간격이 너무 좁음
    }
    if (p.until !== undefined) ws.forEach(w => { if (w > p.until) c += 500 + 20 * (w - p.until); });   // 정해 준 달을 넘기면
    if (p.minFirst > 0 && ws.length && ws[0] < p.minFirst) c += 12 * (p.minFirst - ws[0]);   // 최근에 맡은 분이 너무 일찍 나오면
    if (p.isNew && !ws.some(w => w <= q1End)) c += 800;                          // 새로 온 분은 1분기 안에
    return c;
  };
  const weekCost = w => {
    const ps = slotsOfWeek[w].map(id => who[id]).filter(pi => pi >= 0 && !P[pi].blank);
    let c = 0;
    ps.forEach(pi => { if (P[pi].name === weeks[w].social) c += 40; });          // 사회 보는 주는 가능하면 피함
    const gs = ps.map(pi => P[pi].g).filter(x => x !== '?');
    if (gs.length >= 3 && gs.every(x => x === gs[0])) c += 6;                    // 한 주가 모두 같은 성별이면 감점
    return c;
  };
  const swap = (s1, s2) => {
    const a = who[s1], b = who[s2];
    slotsOf[a][slotsOf[a].indexOf(s1)] = s2;
    slotsOf[b][slotsOf[b].indexOf(s2)] = s1;
    who[s1] = b; who[s2] = a;
  };
  const ITER = 80000;
  for (let it = 0; it < ITER; it++) {
    const temp = 6 * (1 - it / ITER) + 0.05;
    const s1 = Math.floor(rand() * slots.length);
    const ids = byRole[slots[s1].role];
    const s2 = ids[Math.floor(rand() * ids.length)];
    const a = who[s1], b = who[s2], w1 = slots[s1].w, w2 = slots[s2].w;
    if (a < 0 || b < 0 || a === b || w1 === w2) continue;
    const cost = () => personCost(a) + personCost(b) + weekCost(w1) + weekCost(w2);
    const before = cost();
    swap(s1, s2);
    const delta = cost() - before;
    if (delta > 0 && rand() >= Math.exp(-delta / temp)) swap(s2, s1);            // 나빠졌으면 되돌림
  }

  // 6) 결과 정리
  const out = weeks.map(() => ({ talk5: '', talk10: '', last: '', open: '', close: '' }));
  const got = {};
  P.forEach(p => { got[p.name] = zero(); });
  slots.forEach((s, id) => {
    const p = who[id] >= 0 ? P[who[id]] : null;
    if (!p) return;
    out[s.w][s.role] = p.name;
    got[p.name][s.role]++;
  });

  // 확인용 보고서
  let dup = 0, q1Miss = [];
  weeks.forEach((wk, w) => {
    const seen = {};
    slotsOfWeek[w].forEach(id => { const pi = who[id]; if (pi >= 0 && !P[pi].blank) { if (seen[pi]) dup++; seen[pi] = 1; } });
  });
  P.forEach((p, pi) => { if (p.isNew && !slotsOf[pi].some(id => slots[id].w <= q1End)) q1Miss.push(p.name); });
  const label = { talk5: '5분', talk10: '10분', last: '마지막', open: '개회', close: '폐회' };
  const lines = P.filter(p => !p.blank).sort((x, y) => y.T - x.T || (x.name < y.name ? -1 : 1)).map(p => {
    const g = got[p.name];
    const parts = ROLES.filter(role => (role === 'last' ? p.isLast : p.d0[role]) || g[role]).map(role => {
      const bef = role === 'last' ? (p.want[0] === p.want[1] ? p.want[0] : `${p.want[0]}~${p.want[1]}`) : p.d0[role];
      return `${label[role]} ${bef}→${g[role]}`;
    });
    return `${p.name}${p.isNew ? '(신규)' : ''}: ${parts.join(' · ')}`;
  });
  const dist = {};
  P.filter(p => !p.blank).forEach(p => { const n = ROLES.reduce((a, role) => a + got[p.name][role], 0); dist[n] = (dist[n] || 0) + 1; });
  const distText = Object.keys(dist).sort((a, b) => a - b).map(n => `${n}번 ${dist[n]}명`).join(' · ');
  const ratio = role => (demandSum[role] ? (S[role] / demandSum[role]).toFixed(2) : '-');
  const report = `■ 말씀·기도 횟수 (작년 기준 → 올해 배정)\n`
    + `기준 자료: ${useTab ? `${prevYear}년 탭 (주일 ${hist.meetings}줄)` : `장로정원회·상호부조회 탭의 횟수 열 (${prevYear}년 탭에는 주일 ${hist.meetings}줄뿐)`}\n`
    + `올해 칸 수 / 작년 기준 합계 (배율): `
    + ['talk5', 'talk10', 'open', 'close'].map(role => `${label[role]} ${S[role]}/${demandSum[role]} (×${ratio(role)})`).join(', ')
    + `, 마지막 ${S.last}칸 / 지정 ${demandSum.last}회\n`
    + '빈도는 작년과 비슷하게 했습니다. (개회=형제님·폐회=자매님으로 바뀐 만큼과 칸 수에 맞춘 만큼만 조금씩 달라짐)\n'
    + (Object.keys(FEWER).length ? `덜 맡기기로 한 분: ${Object.keys(FEWER).join(', ')}\n` : '')
    + '맡은 횟수 분포 (말씀+기도 합계): ' + distText + '\n'
    + (useTab ? '' : `⚠ ${prevYear}년 탭에 주일 줄이 ${hist.meetings}개뿐이라 명단 탭의 횟수를 칸 수에 맞춰 늘려 썼습니다. 기록이 칸보다 훨씬 적은 역할(배율이 큰 쪽)은 한 분이 여러 번 맡게 됩니다. ${prevYear}년 1월부터 12월까지 탭에 다 있으면 더 정확해집니다.\n`)
    + `\n` + lines.join('\n')
    + `\n\n같은 주 겹침: ${dup}건` + (q1Miss.length ? ` / 1분기에 못 넣은 새 분: ${q1Miss.join(', ')}` : ' / 새 분 모두 1분기 배정')
    + (skipped.length ? `\n\n■ 작년에 맡았지만 올해 뺀 분\n${skipped.join(', ')}` : '')
    + (memo.special.length ? `\n\n■ 시트 아래 '특이사항' 메모 (뺀 것은 아님, 필요하면 DRAFT_EXCLUDE 에 추가)\n${memo.special.join(', ')}` : '')
    + (notes.length ? `\n\n■ 확인해 주세요\n${notes.map(x => '· ' + x).join('\n')}` : '');
  return { weeks: out, report };
}

/** 최대잔여법: 요구 횟수(demands)를 합이 total 이 되도록 정수로 맞춤 — 합이 이미 같으면 그대로 */
function fitQuota_(demands, total) {
  const sum = demands.reduce((a, b) => a + b, 0);
  if (!sum || !total) return demands.map(() => 0);
  const exact = demands.map(d => d * total / sum);
  const q = exact.map(e => Math.floor(e + 1e-9));
  let rest = total - q.reduce((a, b) => a + b, 0);
  const order = exact.map((e, i) => [e - q[i], demands[i], i]).sort((a, b) => b[0] - a[0] || b[1] - a[1] || a[2] - b[2]);
  for (let k = 0; rest > 0; k++, rest--) q[order[k % order.length][2]]++;
  return q;
}

/** 입력한 이름이 명단에 없을 때, 한 글자만 다른 명단 이름이 딱 한 분이면 그 이름으로 (백연순 → 백연숙) */
function resolveName_(name, known) {
  if (known.has(name)) return name;
  const near = Array.from(known).filter(k => k.length === name.length && name.length >= 3
    && k.split('').filter((ch, i) => ch !== name[i]).length === 1);
  return near.length === 1 ? near[0] : name;
}

/** 외국 이름(FOREIGN_NAMES)이면 true — 한 글자('열')는 이름이 똑같을 때만, 두 글자 이상은 이름에 들어 있으면 */
function isForeign_(nm) {
  return FOREIGN_NAMES.some(w => (w.length > 1 ? nm.includes(w) : nm === w));
}

/** 칸에 '1보좌 / 최길순', '박현민 형제님', '이름(메모)'처럼 직책·호칭이 섞여 있어도 사람 이름만 뽑음 ('/' · ',' · '&' 로 나뉜 여러 분은 각각) */
function splitNames_(raw) {
  const role = /^(보좌|감독|서기|회장)$/;
  return String(raw).replace(/\([^)]*\)/g, ' ').split(/[\/,&·、+]/)
    .map(s => s.replace(/^\s*[12]?\s*(보좌|감독|서기|회장)\s+/, '').replace(/\s+[12]?\s*(보좌|감독|서기|회장)\s*$/, '')
      .replace(/\s*(자매님|형제님|자매|형제|님)\s*$/, '').replace(/\s+/g, ''))
    .filter(s => /^[가-힣]{2,4}$/.test(s) && !role.test(s));
}

/** 작년 탭에서 사람별 역할 횟수와 나온 주 번호 (첫 주일 = 0) */
function tabHistory_(prevRows, prevYear) {
  const first = upcomingSunday_(new Date(prevYear, 0, 1));
  const cols = { talk5: '5분 말씀', talk10: '10분 말씀', last: '마지막 연사', open: '개회기도', close: '폐회기도' };
  const who = {};
  let meetings = 0;
  prevRows.forEach(r => {
    const md = r.md;
    const w = Math.round((new Date(prevYear, Number(md.slice(0, 2)) - 1, Number(md.slice(3))) - first) / (7 * 86400000));
    const social = r.get('사회')[0] || '';
    if (social && !/대회/.test(social)) meetings++;
    Object.keys(cols).forEach(k => {
      const raw = r.get(cols[k])[0] || '';
      if (!raw || NOT_PERSON_RE.test(raw)) return;
      splitNames_(raw).forEach(v => {                           // '1보좌 / 최길순' → 최길순
        const e = who[v] || (who[v] = { talk5: 0, talk10: 0, last: 0, open: 0, close: 0, weeks: [] });
        e[k]++;
        e.weeks.push(w);
      });
    });
  });
  return { who, meetings };
}

/** 장로정원회(형제) · 상호부조회(자매) 탭: 이름 → { g, status, c: 작년 역할별 횟수 } */
function rosterInfo_() {
  const roles = { talk5: ['5분 말씀'], talk10: ['10분 말씀'], last: ['마지막 연사', '주연사'], open: ['개회기도'], close: ['폐회기도'] };
  const out = {};
  [['장로정원회', 'M'], ['상호부조회', 'F']].forEach(([tab, g]) => {
    const sheet = source_().getSheetByName(tab);
    if (!sheet) return;
    const values = sheet.getDataRange().getValues();
    const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '이름'));
    if (hr < 0) return;
    const col = nm => values[hr].findIndex(v => nm.includes(String(v).trim()));
    const nameCol = col(['이름']), activeCol = col(['활동화', '활동화 정도']);
    values.slice(hr + 1).forEach(row => {
      const nm = String(row[nameCol]).trim();
      if (!nm || out[nm]) return;
      const c = {};
      Object.keys(roles).forEach(k => {
        const ci = col(roles[k]);
        c[k] = ci >= 0 ? Number(row[ci]) || 0 : 0;
      });
      out[nm] = { g, status: String(row[activeCol]).trim(), c };
    });
  });
  return out;
}

/** 'M'(형제) / 'F'(자매) / '?'(모름) — 명단 탭 → 호칭 명단(청년독신성인 포함) 순서로 */
function genderOf_(name, rosterEntry) {
  if (GENDER_OVERRIDE[name]) return GENDER_OVERRIDE[name];
  if (rosterEntry) return rosterEntry.g;
  const t = roster_()[name];
  if (t) return t === '자매님' ? 'F' : t === '형제님' ? 'M' : '?';
  return guessGender_()[name] || '?';
}

let GUESS_ = null;

/** 명단에 없는 분의 성별을 다른 탭에서 짐작: 부름현황의 조직(상호부조회·청녀 = 자매 / 장로정원회·감독단 = 형제),
 *  녹번와드 120명 목표 탭의 묶음(장로정원회·남성 청년성인 = 형제 / 상호부조회·청녀 = 자매). 두 성별로 갈리면 모르는 것으로 둠 */
function guessGender_() {
  if (GUESS_) return GUESS_;
  const seen = {};
  const add = (raw, g) => {
    const name = String(raw).replace(/\s*(자매님|형제님)$/, '').replace(/\s+/g, '');
    if (!g || !/^[가-힣]{2,4}$/.test(name)) return;
    (seen[name] = seen[name] || {})[g] = 1;
  };
  const calling = source_().getSheetByName('부름현황');
  if (calling) {
    const v = calling.getDataRange().getValues();
    const hr = v.findIndex((row, i) => i < 5 && row.some(x => String(x).trim() === '성명'));
    if (hr >= 0) {
      const oc = v[hr].findIndex(x => String(x).trim() === '조직명'), nc = v[hr].findIndex(x => String(x).trim() === '성명');
      let org = '';
      v.slice(hr + 1).forEach(row => {
        if (oc >= 0 && String(row[oc]).trim()) org = String(row[oc]).trim();
        add(row[nc], /상호부조회|청녀/.test(org) ? 'F' : /장로정원회|감독단|대제사/.test(org) ? 'M' : '');
      });
    }
  }
  const goal = source_().getSheetByName('녹번와드 120명 목표');
  if (goal) {
    const v = goal.getDataRange().getValues();
    let label = '';
    const groups = v[0].map(x => { if (String(x).trim()) label = String(x).trim(); return label; });
    v.slice(2).forEach(row => row.forEach((x, c) => add(x, /상호부조회|청녀/.test(groups[c] || '') ? 'F' : /장로정원회|남성/.test(groups[c] || '') ? 'M' : '')));
  }
  GUESS_ = {};
  Object.keys(seen).forEach(n => { const g = Object.keys(seen[n]); if (g.length === 1) GUESS_[n] = g[0]; });
  return GUESS_;
}

/** 부름현황 탭의 이름들 (이름 확인용) */
function callingNames_() {
  const sheet = source_().getSheetByName('부름현황');
  if (!sheet) return [];
  const values = sheet.getDataRange().getValues();
  const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '성명'));
  if (hr < 0) return [];
  const col = values[hr].findIndex(v => String(v).trim() === '성명');
  return values.slice(hr + 1).map(row => String(row[col]).trim().replace(/\s*(자매님|형제님)$/, '')).filter(Boolean);
}

/** 작년 탭 아래쪽 메모
 *  hard    = '기도 & 말씀 어렵다고 하신분' 아래 이름들 (끝의 s 는 자매 표시라 뺌)
 *  note    = 같은 줄의 '참고사항' 칸 아래 글에 들어 있는 명단 이름들
 *  special = '특이사항' 아래 이름들 */
function memoInfo_(sheet, known) {
  const values = sheet.getDataRange().getValues();
  const out = { hard: [], note: [], special: [] };
  let r0 = -1, c0 = -1;
  for (let r = 0; r < values.length && r0 < 0; r++) {
    const c = values[r].findIndex(v => String(v).includes('어렵다고'));
    if (c >= 0) { r0 = r; c0 = c; }
  }
  if (r0 < 0) return out;
  const cNote = values[r0].findIndex(v => String(v).trim() === '참고사항');
  const clean = t => String(t).trim().replace(/\s*(자매님|형제님|자매|형제|님|s)$/i, '');
  const add = (list, nm) => { if (nm && !list.includes(nm)) list.push(nm); };
  let section = 'hard';
  for (let i = r0 + 1; i < values.length; i++) {
    const cell = String(values[i][c0]).trim();
    if (/특이사항/.test(cell)) section = 'special';
    else if (!cell) section = '';
    else if (section) add(out[section], clean(cell));
    if (cNote >= 0) String(values[i][cNote]).split(/[^가-힣A-Za-z]+/).map(clean).forEach(t => { if (known.has(t)) add(out.note, t); });
  }
  return out;
}

/** 부름현황 탭에서 감독 → 1보좌 → 2보좌 */
function bishopric_() {
  const sheet = source_().getSheetByName('부름현황');
  if (!sheet) return [];
  const values = sheet.getDataRange().getValues();
  const hr = values.findIndex((row, i) => i < 5 && row.some(v => String(v).trim() === '구분'));
  if (hr < 0) return [];
  const kCol = values[hr].findIndex(v => String(v).trim() === '구분');
  const nCol = values[hr].findIndex(v => String(v).trim() === '성명');
  const found = {};
  values.slice(hr + 1).forEach(row => {
    const k = String(row[kCol]).trim(), n = String(row[nCol]).trim();
    if (k === '감독' && !found['감독']) found['감독'] = n;
    else if (found['감독'] && (k === '1보좌' || k === '2보좌') && !found[k]) found[k] = n;
  });
  return ['감독', '1보좌', '2보좌'].map(k => found[k]).filter(Boolean);
}

/** 작년 지휘·반주 경향 */
function musicRule_(prevRows) {
  const mode = list => {
    const n = {};
    list.filter(v => v && !NOT_PERSON_RE.test(v)).forEach(raw => splitNames_(raw)       // '쉬프 자매님' → 쉬프
      .filter(v => !DRAFT_EXCLUDE.includes(v) && !isForeign_(v))                          // 빼기로 한 분·외국 이름은 지휘·반주에서도 뺌
      .forEach(v => (n[v] = (n[v] || 0) + 1)));
    return Object.keys(n).sort((a, b) => n[b] - n[a]);
  };
  const day = r => Number(r.md.slice(3));
  const chor = r => r.get('지휘')[0] || '';
  const recent = prevRows.filter(r => r.get('반주')[0]).slice(-13);
  return {
    choristersFirst: mode(prevRows.filter(r => day(r) <= 7).map(chor)),     // 많이 한 순서대로 (쉬는 분이 있으면 다음 분이 대신)
    choristersOther: mode(prevRows.filter(r => day(r) > 7).map(chor)),
    organists: mode(recent.map(r => r.get('반주')[0])).slice(0, 2),
  };
}

/** 찬송가 탭 → { 번호: 제목 } */
function hymnBook_() {
  const sheet = source_().getSheetByName('찬송가');
  const book = {};
  if (!sheet) return book;
  sheet.getDataRange().getValues().forEach(row => {
    for (let c = 0; c + 1 < row.length; c++) {
      const n = String(row[c]).trim();
      if (/^\d{1,4}$/.test(n) && String(row[c + 1]).trim()) { book[Number(n)] = String(row[c + 1]).trim(); break; }
    }
  });
  return book;
}

/** 섞어서 한 바퀴씩 돌려주는 함수 (한 바퀴를 다 쓰기 전엔 같은 번호가 다시 안 나옴) */
function cycle_(items, rand) {
  let bag = [], last = null;
  return () => {
    if (!items.length) return '';
    if (!bag.length) {
      bag = items.slice();
      for (let i = bag.length - 1; i > 0; i--) {
        const j = Math.floor(rand() * (i + 1));
        [bag[i], bag[j]] = [bag[j], bag[i]];
      }
      if (bag.length > 1 && bag[bag.length - 1] === last) [bag[0], bag[bag.length - 1]] = [bag[bag.length - 1], bag[0]];
    }
    return (last = bag.pop());
  };
}

/** 같은 연도면 늘 같은 결과가 나오는 난수 (다시 만들어도 초안이 바뀌지 않게) */
function seededRandom_(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** 부활절 날짜 (그레고리력 계산법) */
function easterSunday_(y) {
  const a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4;
  const f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31), day = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(y, month - 1, day);
}

function plusDays_(date, n) {
  const d = new Date(date);
  d.setDate(d.getDate() + n);
  return d;
}

function 내년순서표만들기() { buildYearDraft_(DRAFT_YEAR); }

/** 받침이 있으면 a(을), 없으면 b(를) */
function josa_(word, a, b) {
  const code = word.charCodeAt(word.length - 1) - 0xac00;
  return code >= 0 && code <= 11171 && code % 28 ? a : b;
}
