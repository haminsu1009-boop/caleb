// =====================================================================
// 유니패스 통관 상태 알림 - 멀티유저 웹앱 + 텔레그램 봇 + 카카오 + 디스코드
// =====================================================================

var CONFIG = {
  UNIPASS_API_KEY: 'n250i296j006s253p060c040h5',
  TELEGRAM_BOT_TOKEN: '8901206831:AAF2cPkHwSVjaqFyNqvO-ke5B-ubXFLYveg',
  KAKAO_REST_API_KEY: '3785705a2781022b8a44c6475b0176a1',
  BL_YEAR: '2026',
  DEFAULT_INTERVAL: 10,
};

var UNIPASS_URL = 'https://unipass.customs.go.kr:38010/ext/rest/cargCsclPrgsInfoQry/retrieveCargCsclPrgsInfo';
var UNIPASS_WRHS_URL = 'https://unipass.customs.go.kr:38010/ext/rest/bntbWrhsQry/retrieveBntbWrhsInfo';

var WAREHOUSE_MAP = {
  '02010755': { phone: '032-888-5011', addr: '인천광역시 제물포구 축항대로290번길 13' },
  '02012007': { phone: '', addr: '' },
  '02012016': { phone: '032-202-4900', addr: '인천광역시 연수구 인천신항대로 777' },
};

// =====================================================================
// 창고 정보
// =====================================================================
function getWarehouseInfo_(shedSgn) {
  var raw = PropertiesService.getScriptProperties().getProperty('WRHS_' + shedSgn);
  if (raw) { try { return JSON.parse(raw); } catch(e) {} }
  var entry = WAREHOUSE_MAP[shedSgn];
  if (entry && (entry.phone || entry.addr)) return entry;
  return null;
}

function saveWarehouseInfo(shedSgn, phone, addr) {
  if (!shedSgn) return { success: false, message: '창고코드 없음' };
  PropertiesService.getScriptProperties().setProperty('WRHS_' + shedSgn, JSON.stringify({ phone: phone || '', addr: addr || '' }));
  return { success: true };
}

// =====================================================================
// 초대 코드
// =====================================================================
function getInviteCodes_() {
  var raw = PropertiesService.getScriptProperties().getProperty('INVITE_CODES');
  return raw ? JSON.parse(raw) : {};
}
function saveInviteCodes_(codes) {
  PropertiesService.getScriptProperties().setProperty('INVITE_CODES', JSON.stringify(codes));
}
function issueInviteCode(code, label) {
  if (!code) return;
  var codes = getInviteCodes_();
  codes[String(code).toUpperCase()] = { label: label || '', used: false, usedBy: null };
  saveInviteCodes_(codes);
  Logger.log('발급: ' + code + ' (' + (label || '') + ')');
}
function verifyAndUseInviteCode(code, userId) {
  if (!code) return { success: false, message: '초대 코드를 입력하세요.' };
  var codes = getInviteCodes_();
  var entry = codes[String(code).trim().toUpperCase()];
  if (!entry) return { success: false, message: '존재하지 않는 초대 코드입니다.' };
  if (entry.used) return { success: false, message: '이미 사용된 초대 코드입니다.' };
  entry.used = true;
  entry.usedBy = userId || 'unknown';
  codes[String(code).trim().toUpperCase()] = entry;
  saveInviteCodes_(codes);
  return { success: true };
}

// =====================================================================
// 관리자용 (에디터에서 직접 실행)
// =====================================================================
function 코드발급() {
  issueInviteCode('HAMIN2026', '하민수');
  issueInviteCode('EUNJAE2026', '김은재');
  issueInviteCode('BOSEOK2026', '손보석');
  issueInviteCode('CHUL2026', '장철훈');
  Logger.log('발급 완료');
}

function 디스코드디버그() {
  var users = getAllUsers_();
  Logger.log('전체 유저: ' + users.length + '명');
  users.forEach(function(uid) {
    var d = getUserData_(uid);
    Logger.log('userId: ' + uid);
    Logger.log('  discordWebhook: ' + (d.discordWebhook || '없음'));
    Logger.log('  telegramChatId: ' + (d.telegramChatId || '없음'));
    Logger.log('  kakaoToken: ' + (d.kakaoToken ? 'O' : 'X'));
    Logger.log('  BL수: ' + (d.bls||[]).length);
    if (d.discordWebhook) {
      var resp = UrlFetchApp.fetch(d.discordWebhook, {
        method: 'post', contentType: 'application/json',
        payload: JSON.stringify({ content: '🔧 디버그 테스트 — ' + new Date().toLocaleString('ko-KR') }),
        muteHttpExceptions: true
      });
      Logger.log('  Discord 응답코드: ' + resp.getResponseCode());
      Logger.log('  Discord 응답: ' + resp.getContentText());
    }
  });
}

function 유저목록() {
  var users = getAllUsers_();
  users.forEach(function(uid) {
    var d = getUserData_(uid);
    Logger.log(uid + ' | 카카오: ' + (d.kakaoNickname||'-') + ' | TG: ' + (d.telegramChatId||'-')
      + ' | Discord: ' + (d.discordWebhook?'O':'X') + ' | BL: ' + (d.bls||[]).length + '개'
      + (d.banned?' | [차단]':''));
  });
}

function 유저차단(userId) {
  var d = getUserData_(String(userId));
  d.banned = true;
  saveUserData_(String(userId), d);
  Logger.log('차단: ' + userId);
}

function 유저차단해제(userId) {
  var d = getUserData_(String(userId));
  d.banned = false;
  saveUserData_(String(userId), d);
  Logger.log('차단 해제: ' + userId);
}

function 계정병합() {
  var src = getUserData_('8624472047');
  var dst = getUserData_('K5081869227');
  var srcBLs = src.bls || [];
  var dstBLs = dst.bls || [];
  srcBLs.forEach(function(bl) {
    if (!dstBLs.some(function(b) { return b.blNo === bl.blNo; })) {
      dstBLs.push(bl);
      Logger.log('이동: ' + bl.blNo);
    } else {
      Logger.log('이미 있음: ' + bl.blNo);
    }
  });
  dst.bls = dstBLs;
  saveUserData_('K5081869227', dst);

  // ALL_USERS 정리: undefined·8624472047 제거
  var users = getAllUsers_().filter(function(u) {
    return u && u !== 'undefined' && u !== '8624472047';
  });
  if (users.indexOf('K5081869227') === -1) users.unshift('K5081869227');
  saveAllUsers_(users);
  Logger.log('병합 완료. 유저 목록: ' + JSON.stringify(users));
  Logger.log('K5081869227 BL 총 ' + dst.bls.length + '개');
}

function 트리거재설정() {
  ScriptApp.getProjectTriggers().forEach(function(t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('checkAllBLs').timeBased().everyMinutes(1).create();
  Logger.log('트리거 재설정 완료 — checkAllBLs 1분마다 실행');
}

// =====================================================================
// 웹앱 진입점
// =====================================================================
function doGet(e) {
  if (e && e.parameter && e.parameter.code) {
    var code = e.parameter.code;
    var html = '<!DOCTYPE html><html><head><style>body{margin:0;background:#000;}</style></head><body>'
      + '<script>try{localStorage.setItem("kakaoCode","' + code + '");}catch(ex){}'
      + 'window.close();</script></body></html>';
    return HtmlService.createHtmlOutput(html);
  }
  return HtmlService.createHtmlOutputFromFile('Index')
    .setTitle('유니패스 통관 알림')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}

// =====================================================================
// 텔레그램 봇 Webhook
// =====================================================================
function doPost(e) {
  try {
    var data = JSON.parse(e.postData.contents);
    var message = data.message || data.edited_message;
    if (!message) return ContentService.createTextOutput('ok');
    var chatId = String(message.chat.id);
    var text = (message.text || '').trim();
    // 텔레그램 chatId → UUID userId 역방향 조회
    var userId = PropertiesService.getScriptProperties().getProperty('TG_' + chatId) || chatId;

    if (text.startsWith('/start')) {
      if (userId === chatId) registerUser_(chatId);
      sendTelegram_(chatId, '👋 유니패스 통관 알림 봇입니다.\n\n'
        + '/add BL번호 — BL 추가 (여러 개: 줄바꿈으로 구분)\n'
        + '/remove BL번호 — BL 삭제\n'
        + '/list — BL 목록\n'
        + '/status — 전체 현재 상태 조회\n'
        + 'BL번호만 입력 — 해당 BL 즉시 조회\n'
        + '/interval BL번호 분 — 알림 주기 변경\n'
        + '/clear — BL 전체 삭제');
    } else if (text.startsWith('/add ')) {
      var blNos = text.replace('/add ', '').trim().toUpperCase().split(/[\n,]+/).map(function(s){ return s.trim(); }).filter(Boolean);
      var msgs = blNos.map(function(blNo) { return addBL(userId, blNo, CONFIG.DEFAULT_INTERVAL).message; });
      sendTelegram_(chatId, msgs.join('\n'));
    } else if (text.startsWith('/remove ')) {
      var blNo = text.replace('/remove ', '').trim().toUpperCase();
      var r = removeBL(userId, blNo);
      sendTelegram_(chatId, r.message);
    } else if (text === '/clear') {
      var r = clearAllBL(userId);
      sendTelegram_(chatId, r.message);
    } else if (text === '/list') {
      var ud = getUserData_(userId);
      var bls = ud.bls || [];
      sendTelegram_(chatId, bls.length === 0 ? '등록된 BL이 없습니다.' :
        '📋 BL 목록:\n' + bls.map(function(b, i) { return (i+1) + '. ' + b.blNo + ' (' + b.interval + '분)'; }).join('\n'));
    } else if (text === '/status') {
      checkAndNotifyUser_(userId, true);
    } else if (text.startsWith('/interval ')) {
      var parts = text.split(' ');
      if (parts.length >= 3) {
        var r = setBlInterval(userId, parts[1].toUpperCase(), parseInt(parts[2], 10));
        sendTelegram_(chatId, r.message);
      }
    } else if (/^[A-Z]{4}\d{6,}/.test(text.toUpperCase().trim()) || /^\d{6,}/.test(text.trim())) {
      // BL번호 직접 입력 시 즉시 조회
      var blNo = text.trim().toUpperCase();
      sendTelegram_(chatId, '🔍 ' + blNo + ' 조회 중...');
      try {
        var records = fetchCargoProgress_(blNo, CONFIG.BL_YEAR);
        if (records.length === 0) {
          sendTelegram_(chatId, '❌ ' + blNo + ' 조회 결과 없음\n(BL번호 확인 또는 아직 등록 안 됨)');
        } else {
          var latest = pickLatest_(records);
          var terminal = getTerminalName_(records);
          var terminalPhone = getTerminalPhone_(records);
          var msg = formatMessage_(blNo, false, null, latest, terminal, terminalPhone);
          sendTelegram_(chatId, msg);
        }
      } catch(e) {
        sendTelegram_(chatId, '❌ 조회 오류: ' + e.message);
      }
    }
  } catch(err) { Logger.log('doPost error: ' + err); }
  return ContentService.createTextOutput('ok');
}

function setWebhook() {
  var url = 'https://api.telegram.org/bot' + CONFIG.TELEGRAM_BOT_TOKEN
    + '/setWebhook?url=' + encodeURIComponent(ScriptApp.getService().getUrl());
  Logger.log(UrlFetchApp.fetch(url, { muteHttpExceptions: true }).getContentText());
}

// =====================================================================
// 사용자 데이터
// =====================================================================
function getUserData_(userId) {
  var raw = PropertiesService.getScriptProperties().getProperty('USER_' + userId);
  return raw ? JSON.parse(raw) : { bls: [], kakaoToken: null };
}
function saveUserData_(userId, data) {
  PropertiesService.getScriptProperties().setProperty('USER_' + userId, JSON.stringify(data));
}
function getAllUsers_() {
  var raw = PropertiesService.getScriptProperties().getProperty('ALL_USERS');
  return raw ? JSON.parse(raw) : [];
}
function saveAllUsers_(users) {
  PropertiesService.getScriptProperties().setProperty('ALL_USERS', JSON.stringify(users));
}
function registerUser_(userId) {
  var users = getAllUsers_();
  if (users.indexOf(userId) === -1) { users.push(userId); saveAllUsers_(users); }
  var data = getUserData_(userId);
  if (!data.bls) data.bls = [];
  saveUserData_(userId, data);
}

// =====================================================================
// 웹앱 호출 함수
// =====================================================================
function getUserInfo(userId) {
  userId = String(userId);
  registerUser_(userId);
  var data = getUserData_(userId);
  if (data.banned) return { banned: true };
  return {
    userId: userId,
    bls: data.bls || [],
    kakaoLinked: !!(data.kakaoToken),
    telegramChatId: data.telegramChatId || null,
    discordWebhook: data.discordWebhook || null,
  };
}

// OCR/텍스트 추출: 이미지/PDF/워드/엑셀 등에서 BL번호 추출
function extractBLFromImage(base64Data, mimeType) {
  try {
    var mime = mimeType || 'image/jpeg';
    var ext = mime.split('/').pop().split('+')[0];
    var fileName = 'ocr_upload.' + ext;
    var blob = Utilities.newBlob(Utilities.base64Decode(base64Data), mime, fileName);
    var file = DriveApp.createFile(blob);
    var text = '';

    // PDF → Google Docs OCR
    if (mime === 'application/pdf') {
      var resource = { title: 'ocr_tmp', mimeType: MimeType.GOOGLE_DOCS };
      var docFile = Drive.Files.copy(resource, file.getId(), { ocr: true, ocrLanguage: 'ko' });
      text = DocumentApp.openById(docFile.id).getBody().getText();
      DriveApp.getFileById(docFile.id).setTrashed(true);

    // 이미지 → Google Docs OCR
    } else if (mime.indexOf('image/') === 0) {
      var resource = { title: 'ocr_tmp', mimeType: MimeType.GOOGLE_DOCS };
      var docFile = Drive.Files.copy(resource, file.getId(), { ocr: true, ocrLanguage: 'ko' });
      text = DocumentApp.openById(docFile.id).getBody().getText();
      DriveApp.getFileById(docFile.id).setTrashed(true);

    // 워드(.docx) → Google Docs 변환 후 텍스트
    } else if (mime === 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' || mime === 'application/msword') {
      var resource = { title: 'ocr_tmp', mimeType: MimeType.GOOGLE_DOCS };
      var docFile = Drive.Files.copy(resource, file.getId(), {});
      text = DocumentApp.openById(docFile.id).getBody().getText();
      DriveApp.getFileById(docFile.id).setTrashed(true);

    // 엑셀(.xlsx/.xls) → Google Sheets 변환 후 텍스트
    } else if (mime === 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' || mime === 'application/vnd.ms-excel') {
      var resource = { title: 'ocr_tmp', mimeType: MimeType.GOOGLE_SHEETS };
      var sheetFile = Drive.Files.copy(resource, file.getId(), {});
      var ss = SpreadsheetApp.openById(sheetFile.id);
      var sheets = ss.getSheets();
      sheets.forEach(function(s) { text += s.getDataRange().getValues().map(function(r){return r.join(' ');}).join('\n') + '\n'; });
      DriveApp.getFileById(sheetFile.id).setTrashed(true);

    // 텍스트 계열 → 직접 읽기
    } else {
      text = blob.getDataAsString();
    }

    DriveApp.getFileById(file.getId()).setTrashed(true);

    // BL번호 패턴 추출
    var matches = text.toUpperCase().match(/[A-Z]{4}\d{6,}|\b\d{10,}\b/g) || [];
    var unique = matches.filter(function(v,i,a){return a.indexOf(v)===i;});
    return { success: true, blNos: unique };
  } catch(e) {
    return { success: false, message: e.message, blNos: [] };
  }
}

function addBL(userId, blNo, interval) {
  userId = String(userId);
  blNo = blNo.trim().toUpperCase();
  interval = interval || CONFIG.DEFAULT_INTERVAL;
  if (!blNo) return { success: false, message: 'BL번호를 입력하세요.' };
  registerUser_(userId);
  var data = getUserData_(userId);
  if (!data.bls) data.bls = [];
  if (data.bls.some(function(b) { return b.blNo === blNo; }))
    return { success: false, message: blNo + ' 은 이미 등록되어 있습니다.', bls: data.bls };

  data.bls.push({ blNo: blNo, interval: interval });
  saveUserData_(userId, data);

  // 첫 등록 시 즉시 조회 + 전채널 알림
  try {
    var records = fetchCargoProgress_(blNo, CONFIG.BL_YEAR);
    if (records.length > 0) {
      var latest = pickLatest_(records);
      var sl = summaryLine_(latest);
      var terminal = getTerminalName_(records);
      var terminalPhone = getTerminalPhone_(records);
      var props = PropertiesService.getScriptProperties();
      props.setProperty('STATE_' + userId + '_' + blNo, JSON.stringify({ summaryLine: sl, terminalName: terminal || null, terminalPhone: terminalPhone || null }));
      if (terminal) props.setProperty('SHED_' + userId + '_' + blNo, terminal);
      if (terminalPhone) props.setProperty('SHEDTEL_' + userId + '_' + blNo, terminalPhone);
      var msg = formatMessage_(blNo, true, null, latest, terminal, terminalPhone);
      var d2 = getUserData_(userId);
      var tgId = d2.telegramChatId || null;
      if (tgId) { try { sendTelegram_(tgId, msg); } catch(e) {} }
      if (d2.kakaoToken) { try { sendKakao_(userId, msg.replace(/<[^>]+>/g, '')); } catch(e) {} }
      if (d2.discordWebhook) { try { sendDiscord_(d2.discordWebhook, blNo, latest, terminal, terminalPhone, true); } catch(e) {} }
    }
  } catch(e) {}

  ensureTrigger_();
  return { success: true, message: '✅ ' + blNo + ' 추가! ' + interval + '분마다 자동 추적 시작', bls: getUserData_(userId).bls };
}

function removeBL(userId, blNo) {
  userId = String(userId);
  blNo = blNo.trim().toUpperCase();
  var data = getUserData_(userId);
  var before = (data.bls || []).length;
  data.bls = (data.bls || []).filter(function(b) { return b.blNo !== blNo; });
  if (data.bls.length === before) return { success: false, message: blNo + ' 을 찾을 수 없습니다.', bls: data.bls };
  saveUserData_(userId, data);
  var props = PropertiesService.getScriptProperties();
  ['STATE_', 'LASTCHECK_', 'SHED_', 'SHEDTEL_', 'SHEDADDR_', 'SHEDSGN_'].forEach(function(prefix) {
    props.deleteProperty(prefix + userId + '_' + blNo);
  });
  return { success: true, message: '🗑 ' + blNo + ' 삭제 완료!', bls: data.bls };
}

function removeBLs(userId, blNos) {
  userId = String(userId);
  var msgs = blNos.map(function(blNo) { return removeBL(userId, blNo).message; });
  return { success: true, message: msgs.join('\n'), bls: getUserData_(userId).bls };
}

function clearAllBL(userId) {
  userId = String(userId);
  var data = getUserData_(userId);
  var props = PropertiesService.getScriptProperties();
  (data.bls || []).forEach(function(b) {
    ['STATE_', 'LASTCHECK_', 'SHED_', 'SHEDTEL_', 'SHEDADDR_', 'SHEDSGN_'].forEach(function(prefix) {
      props.deleteProperty(prefix + userId + '_' + b.blNo);
    });
  });
  data.bls = [];
  saveUserData_(userId, data);
  return { success: true, message: '🗑 BL 전체 삭제 완료!', bls: [] };
}

function setBlInterval(userId, blNo, interval) {
  userId = String(userId);
  blNo = blNo.trim().toUpperCase();
  if ([1, 5, 10, 30].indexOf(interval) === -1)
    return { success: false, message: '1, 5, 10, 30 중 하나를 입력하세요.' };
  var data = getUserData_(userId);
  var found = false;
  (data.bls || []).forEach(function(b) { if (b.blNo === blNo) { b.interval = interval; found = true; } });
  if (!found) return { success: false, message: blNo + ' 을 찾을 수 없습니다.' };
  saveUserData_(userId, data);
  return { success: true, message: '✅ ' + blNo + ' 알림 주기 ' + interval + '분으로 변경', bls: data.bls };
}

function checkBLNow(userId, blNo) {
  userId = String(userId);
  blNo = blNo.trim().toUpperCase();
  try {
    var records = fetchCargoProgress_(blNo, CONFIG.BL_YEAR);
    if (!records || records.length === 0) return { success: false, message: '조회 결과가 없습니다.' };
    var props = PropertiesService.getScriptProperties();
    var terminal     = getTerminalName_(records)  || props.getProperty('SHED_'    + userId + '_' + blNo) || null;
    var terminalPhone= getTerminalPhone_(records) || props.getProperty('SHEDTEL_' + userId + '_' + blNo) || null;
    var terminalAddr = getTerminalAddr_(records)  || props.getProperty('SHEDADDR_'+ userId + '_' + blNo) || null;
    var shedSgn      = getShedSgn_(records)       || props.getProperty('SHEDSGN_' + userId + '_' + blNo) || null;
    if (shedSgn && (!terminalPhone || !terminalAddr)) {
      var wrhsInfo = getWarehouseInfo_(shedSgn);
      if (wrhsInfo) {
        if (!terminalPhone && wrhsInfo.phone) terminalPhone = wrhsInfo.phone;
        if (!terminalAddr  && wrhsInfo.addr)  terminalAddr  = wrhsInfo.addr;
      }
    }
    if (terminal)      props.setProperty('SHED_'    + userId + '_' + blNo, terminal);
    if (terminalPhone) props.setProperty('SHEDTEL_' + userId + '_' + blNo, terminalPhone);
    if (terminalAddr)  props.setProperty('SHEDADDR_'+ userId + '_' + blNo, terminalAddr);
    if (shedSgn)       props.setProperty('SHEDSGN_' + userId + '_' + blNo, shedSgn);

    var cargMtNo = null, mblNo = null, hblNo = null, cntrNo = null;
    for (var i = 0; i < records.length; i++) {
      var r0 = records[i];
      if (!cargMtNo && r0.cargMtNo) cargMtNo = r0.cargMtNo;
      if (!mblNo    && r0.mblNo)    mblNo    = r0.mblNo;
      if (!hblNo    && r0.hblNo)    hblNo    = r0.hblNo;
      if (!cntrNo   && (r0.cntrNo || r0.cntNo)) cntrNo = r0.cntrNo || r0.cntNo;
    }
    var rows = records.map(function(r) {
      return {
        status: r.cargTrcnRelaBsopTpcd || r.csclPrgsStts || r.prgsStts || r.cargTrcnRsltNm || '-',
        date: formatDttm_(r.prcsDttm || r.cargTrcnPrcsDttm || r.prcsDt),
        location: r.shedNm || r.lodgOrgNm || r.trmnNm || r.lodgPlcNm || '',
        remark: r.bfhnCargWght || r.cargWght || ''
      };
    });
    rows.reverse();
    return { success: true, blNo: blNo, terminal: terminal, terminalPhone: terminalPhone, terminalAddr: terminalAddr, shedSgn: shedSgn, cargMtNo: cargMtNo, mblNo: mblNo, hblNo: hblNo, cntrNo: cntrNo, rows: rows };
  } catch(e) {
    return { success: false, message: '오류: ' + e.message };
  }
}

// =====================================================================
// 트리거 관리
// =====================================================================
function ensureTrigger_() {
  var triggers = ScriptApp.getProjectTriggers();
  var ok = triggers.some(function(t) { return t.getHandlerFunction() === 'checkAllBLs'; });
  if (!ok) {
    ScriptApp.newTrigger('checkAllBLs').timeBased().everyMinutes(1).create();
  }
}

// =====================================================================
// 자동 체크 (1분마다 트리거)
// =====================================================================
function checkAllBLs() {
  var users = getAllUsers_();
  var props = PropertiesService.getScriptProperties();
  var now = new Date().getTime();
  users.forEach(function(userId) {
    var data = getUserData_(userId);
    if (data.banned) return;
    (data.bls || []).forEach(function(blObj) {
      var blNo = blObj.blNo;
      var interval = blObj.interval || CONFIG.DEFAULT_INTERVAL;
      var key = 'LASTCHECK_' + userId + '_' + blNo;
      var lastCheck = parseInt(props.getProperty(key) || '0', 10);
      if ((now - lastCheck) / 60000 >= interval) {
        props.setProperty(key, String(now));
        checkBL_(userId, blNo);
      }
    });
  });
}

function checkAndNotifyUser_(userId, forceNotify) {
  var data = getUserData_(userId);
  (data.bls || []).forEach(function(blObj) { checkBL_(userId, blObj.blNo, forceNotify); });
}

function checkBL_(userId, blNo, forceNotify) {
  var currentData = getUserData_(userId);
  var blExists = (currentData.bls || []).some(function(b) { return b.blNo === blNo; });
  if (!blExists && !forceNotify) return;

  var stateKey = 'STATE_' + userId + '_' + blNo;
  var props = PropertiesService.getScriptProperties();
  var records;
  try { records = fetchCargoProgress_(blNo, CONFIG.BL_YEAR); } catch(e) { return; }
  if (!records || records.length === 0) return;

  var latest = pickLatest_(records);
  var sl = summaryLine_(latest);
  var prevRaw = props.getProperty(stateKey);
  var prev = prevRaw ? JSON.parse(prevRaw) : null;
  var changed = !prev || prev.summaryLine !== sl;

  var terminal = getTerminalName_(records) || (prev && prev.terminalName) || props.getProperty('SHED_' + userId + '_' + blNo) || null;
  var terminalPhone = getTerminalPhone_(records) || (prev && prev.terminalPhone) || props.getProperty('SHEDTEL_' + userId + '_' + blNo) || null;
  if (terminal) props.setProperty('SHED_' + userId + '_' + blNo, terminal);
  if (terminalPhone) props.setProperty('SHEDTEL_' + userId + '_' + blNo, terminalPhone);

  var now = Date.now();

  // 반출신고 후 5일 이상 변화 없으면 자동 삭제
  var AUTO_DELETE_MS = 5 * 24 * 60 * 60 * 1000;
  var isExportStatus = sl && (sl.indexOf('반출') !== -1 || sl.indexOf('수리') !== -1);
  if (isExportStatus && prev && !changed) {
    var lastChanged = prev.changedAt || now;
    if ((now - lastChanged) >= AUTO_DELETE_MS) {
      var delData = getUserData_(userId);
      delData.bls = (delData.bls || []).filter(function(b) { return b.blNo !== blNo; });
      saveUserData_(userId, delData);
      ['STATE_','LASTCHECK_','SHED_','SHEDTEL_','SHEDADDR_','SHEDSGN_'].forEach(function(p){
        props.deleteProperty(p + userId + '_' + blNo);
      });
      var msg = '🗑 <b>' + blNo + '</b> — 반출 후 5일 경과로 자동 삭제됐습니다.';
      var nd = getUserData_(userId);
      if (nd.telegramChatId) { try { sendTelegram_(nd.telegramChatId, msg); } catch(e) {} }
      if (nd.discordWebhook) { try { sendDiscord_(nd.discordWebhook, blNo, latest, terminal, terminalPhone, false); } catch(e) {} }
      return;
    }
  }

  if (changed || forceNotify) {
    var msg = formatMessage_(blNo, !prev && !forceNotify, forceNotify ? null : (prev ? prev.summaryLine : null), latest, terminal, terminalPhone);
    var data = getUserData_(userId);
    if (data.telegramChatId) { try { sendTelegram_(data.telegramChatId, msg); } catch(e) {} }
    if (data.kakaoToken) { try { sendKakao_(userId, msg.replace(/<[^>]+>/g, '')); } catch(e) {} }
    if (data.discordWebhook) { try { sendDiscord_(data.discordWebhook, blNo, latest, terminal, terminalPhone, !prev && !forceNotify); } catch(e) {} }
  }
  props.setProperty(stateKey, JSON.stringify({
    summaryLine: sl,
    terminalName: terminal || null,
    terminalPhone: terminalPhone || null,
    changedAt: changed ? now : (prev && prev.changedAt ? prev.changedAt : now),
  }));
}

// =====================================================================
// 유니패스 API
// =====================================================================
function fetchCargoProgress_(blNo, blYear) {
  var base = UNIPASS_URL + '?crkyCn=' + encodeURIComponent(CONFIG.UNIPASS_API_KEY);
  var yearParam = blYear ? '&blYy=' + encodeURIComponent(blYear) : '';
  var paramSets = [
    '&mblNo=' + encodeURIComponent(blNo) + yearParam,
    '&hblNo=' + encodeURIComponent(blNo) + yearParam,
  ];
  for (var i = 0; i < paramSets.length; i++) {
    for (var attempt = 0; attempt < 3; attempt++) {
      try {
        var resp = UrlFetchApp.fetch(base + paramSets[i], { muteHttpExceptions: true });
        var records = [];
        collectRecords_(XmlService.parse(resp.getContentText()).getRootElement(), records);
        if (records.length > 0) return records;
        break;
      } catch(e) { if (attempt < 2) Utilities.sleep(1000); }
    }
  }
  return [];
}

function collectRecords_(el, out) {
  var name = el.getName();
  var children = el.getChildren();
  if (name.indexOf('cargCsclPrgsInfo') !== -1 && name.indexOf('RtnVo') === -1 && children.length > 0 && !el.getChild('tCnt')) {
    var record = {};
    children.forEach(function(c) { record[c.getName()] = c.getText().trim(); });
    out.push(record);
  }
  children.forEach(function(c) { collectRecords_(c, out); });
}

function pickLatest_(records) {
  var candidates = records.filter(function(r) {
    return !!(r.cargTrcnRelaBsopTpcd || r.csclPrgsStts || r.prgsStts || r.cargTrcnRsltNm);
  });
  var pool = candidates.length > 0 ? candidates : records;
  return pool.reduce(function(best, r) { return recordTime_(r) >= recordTime_(best) ? r : best; }, pool[0]);
}

function recordTime_(r) { return r.prcsDttm || r.cargTrcnPrcsDttm || r.prcsDt || ''; }

function summaryLine_(r) {
  var status = r.cargTrcnRelaBsopTpcd || r.csclPrgsStts || r.prgsStts || r.cargTrcnRsltNm;
  var date = formatDttm_(r.prcsDttm || r.cargTrcnPrcsDttm || r.prcsDt);
  if (status) return date ? (status + '|' + date) : status;
  var parts = [];
  for (var k in r) { if (r[k]) parts.push(k + '=' + r[k]); }
  return parts.join(',');
}

function getTerminalName_(records) {
  var keys = ['shedNm', 'lodgOrgNm', 'trmnNm', 'cargMtTrmnNm', 'mtTrmnNm', 'lodgPlcNm', 'trmnOprBsnNm'];
  var pool = Array.isArray(records) ? records.slice().reverse() : [records];
  for (var i = 0; i < pool.length; i++)
    for (var j = 0; j < keys.length; j++)
      if (pool[i][keys[j]]) return pool[i][keys[j]];
  return null;
}

function getTerminalPhone_(records) {
  var keys = ['trmnTelNo', 'shedTelNo', 'lodgOrgTelNo', 'telNo', 'trmnOprBsnTelNo', 'cargMtTrmnTelNo'];
  var pool = Array.isArray(records) ? records.slice().reverse() : [records];
  for (var i = 0; i < pool.length; i++)
    for (var j = 0; j < keys.length; j++)
      if (pool[i][keys[j]]) return pool[i][keys[j]];
  return null;
}

function getTerminalAddr_(records) {
  var keys = ['shedAddr', 'trmnAddr', 'lodgOrgAddr', 'cargMtTrmnAddr', 'mtTrmnAddr', 'trmnOprBsnAddr'];
  var pool = Array.isArray(records) ? records.slice().reverse() : [records];
  for (var i = 0; i < pool.length; i++)
    for (var j = 0; j < keys.length; j++)
      if (pool[i][keys[j]]) return pool[i][keys[j]];
  return null;
}

function getShedSgn_(records) {
  var pool = Array.isArray(records) ? records.slice().reverse() : [records];
  for (var i = 0; i < pool.length; i++) {
    var sgn = pool[i].shedSgn || '';
    if (sgn) return sgn.split('/')[0].trim();
  }
  return null;
}

function formatMessage_(blNo, isFirst, prevLine, latest, terminal, terminalPhone) {
  var status = latest.cargTrcnRelaBsopTpcd || latest.csclPrgsStts || latest.prgsStts || latest.cargTrcnRsltNm || '-';
  var statusAt = formatDttm_(latest.prcsDttm || latest.cargTrcnPrcsDttm || latest.prcsDt);
  var checkedAt = Utilities.formatDate(new Date(), 'Asia/Seoul', 'MM월 dd일 HH시 mm분');
  var header = isFirst ? '📦 모니터링 시작' : (prevLine === null ? '📌 현재 상태' : '🔔 상태 변경!');
  var lines = ['<b>' + header + '</b>', '', '🚢 BL번호: <code>' + blNo + '</code>', '',
    '📌 현재 상태: <b>' + status + '</b>', '🕐 상태 발생: ' + statusAt];
  if (terminal) {
    var tl = '🏭 장치장: ' + terminal;
    if (terminalPhone) tl += ' (' + terminalPhone + ')';
    lines.push(tl);
  }
  lines.push('조회: ' + checkedAt);
  return lines.join('\n');
}

function formatDttm_(raw) {
  if (!raw || raw.length < 8) return raw || '-';
  var d = raw.substring(0,4)+'-'+raw.substring(4,6)+'-'+raw.substring(6,8);
  if (raw.length >= 12) d += ' '+raw.substring(8,10)+'시'+raw.substring(10,12)+'분';
  return d;
}

// =====================================================================
// 알림 발송
// =====================================================================
function sendTelegram_(chatId, text) {
  UrlFetchApp.fetch('https://api.telegram.org/bot' + CONFIG.TELEGRAM_BOT_TOKEN + '/sendMessage', {
    method: 'post', contentType: 'application/json',
    payload: JSON.stringify({ chat_id: chatId, text: text, parse_mode: 'HTML' }),
    muteHttpExceptions: true,
  });
}

function sendDiscord_(webhookUrl, blNo, latest, terminal, terminalPhone, isFirst) {
  var status = latest ? (latest.cargTrcnRelaBsopTpcd || latest.csclPrgsStts || latest.prgsStts || latest.cargTrcnRsltNm || '') : '';
  var color = 0x5865F2;
  if (status) {
    if (status.indexOf('수리') !== -1 || status.indexOf('반출') !== -1) color = 0x23A55A;
    else if (status.indexOf('검사') !== -1 || status.indexOf('보류') !== -1) color = 0xFEE75C;
    else if (status.indexOf('반송') !== -1 || status.indexOf('취하') !== -1) color = 0xED4245;
  }
  var statusAt = latest ? formatDttm_(latest.prcsDttm || latest.cargTrcnPrcsDttm || latest.prcsDt) : '-';
  var checkedAt = Utilities.formatDate(new Date(), 'Asia/Seoul', 'MM월 dd일 HH시 mm분');
  var fields = [
    { name: '🚢 BL번호', value: '`' + blNo + '`', inline: true },
  ];
  if (status) fields.push({ name: '📌 현재 상태', value: status, inline: true });
  if (statusAt) fields.push({ name: '🕐 상태 발생', value: statusAt, inline: false });
  if (terminal) fields.push({ name: '🏭 장치장', value: terminal + (terminalPhone ? ' (' + terminalPhone + ')' : ''), inline: false });
  fields.push({ name: '🔍 조회', value: checkedAt, inline: false });

  UrlFetchApp.fetch(webhookUrl, {
    method: 'post', contentType: 'application/json',
    payload: JSON.stringify({ embeds: [{
      title: isFirst ? '📦 모니터링 시작' : '🔔 통관 상태 변경',
      color: color, fields: fields,
    }]}),
    muteHttpExceptions: true,
  });
}

function sendKakao_(userId, text) {
  var data = getUserData_(userId);
  if (!data.kakaoToken) return;
  var payload = { template_object: JSON.stringify({
    object_type: 'text', text: text,
    link: { web_url: 'https://unipass.customs.go.kr', mobile_web_url: 'https://unipass.customs.go.kr' }
  })};
  var resp = UrlFetchApp.fetch('https://kapi.kakao.com/v2/api/talk/memo/default/send', {
    method: 'post',
    headers: { Authorization: 'Bearer ' + data.kakaoToken },
    payload: payload, muteHttpExceptions: true,
  });
  var result = JSON.parse(resp.getContentText());
  if (result.code === -401) {
    var newToken = refreshKakaoToken_(userId);
    if (newToken) {
      UrlFetchApp.fetch('https://kapi.kakao.com/v2/api/talk/memo/default/send', {
        method: 'post',
        headers: { Authorization: 'Bearer ' + newToken },
        payload: payload, muteHttpExceptions: true,
      });
    }
  }
}

function refreshKakaoToken_(userId) {
  var data = getUserData_(userId);
  if (!data.kakaoRefreshToken) return null;
  var resp = UrlFetchApp.fetch('https://kauth.kakao.com/oauth/token', {
    method: 'post',
    payload: { grant_type: 'refresh_token', client_id: CONFIG.KAKAO_REST_API_KEY, refresh_token: data.kakaoRefreshToken },
    muteHttpExceptions: true
  });
  var t = JSON.parse(resp.getContentText());
  if (t.access_token) {
    data.kakaoToken = t.access_token;
    if (t.refresh_token) data.kakaoRefreshToken = t.refresh_token;
    saveUserData_(userId, data);
    return t.access_token;
  }
  return null;
}

// =====================================================================
// 카카오 / 텔레그램 / 디스코드 연동
// =====================================================================
function getKakaoOAuthUrl() {
  return 'https://kauth.kakao.com/oauth/authorize'
    + '?client_id=' + CONFIG.KAKAO_REST_API_KEY
    + '&redirect_uri=' + encodeURIComponent(ScriptApp.getService().getUrl())
    + '&response_type=code&scope=talk_message';
}

function linkKakaoToUser(existingUserId, code) {
  var redirectUri = ScriptApp.getService().getUrl();
  var resp = UrlFetchApp.fetch('https://kauth.kakao.com/oauth/token', {
    method: 'post',
    payload: { grant_type: 'authorization_code', client_id: CONFIG.KAKAO_REST_API_KEY, redirect_uri: redirectUri, code: code },
    muteHttpExceptions: true
  });
  var token = JSON.parse(resp.getContentText());
  if (!token.access_token) return { success: false, message: '카카오 로그인 실패: ' + (token.error_description || '') };
  var meResp = UrlFetchApp.fetch('https://kapi.kakao.com/v2/user/me', {
    headers: { Authorization: 'Bearer ' + token.access_token }, muteHttpExceptions: true
  });
  var me = JSON.parse(meResp.getContentText());
  if (!me.id) return { success: false, message: '사용자 정보 가져오기 실패' };
  var nickname = (me.kakao_account && me.kakao_account.profile && me.kakao_account.profile.nickname) || '';
  var userId = existingUserId ? String(existingUserId) : ('K' + me.id);
  var data = getUserData_(userId);
  data.kakaoToken = token.access_token;
  if (token.refresh_token) data.kakaoRefreshToken = token.refresh_token;
  data.kakaoNickname = nickname;
  saveUserData_(userId, data);
  registerUser_(userId);
  ensureTrigger_();
  return { success: true, userId: userId, nickname: nickname };
}

function setupUserWithTelegram(userId, telegramChatId) {
  userId = String(userId);
  telegramChatId = String(telegramChatId);
  var data = getUserData_(userId);
  data.telegramChatId = telegramChatId;
  saveUserData_(userId, data);
  registerUser_(userId);
  PropertiesService.getScriptProperties().setProperty('TG_' + telegramChatId, userId);
  ensureTrigger_();
  return { success: true };
}

function setTelegramChatId(userId, telegramChatId) {
  userId = String(userId);
  var data = getUserData_(userId);
  data.telegramChatId = telegramChatId ? String(telegramChatId) : null;
  if (telegramChatId) PropertiesService.getScriptProperties().setProperty('TG_' + String(telegramChatId), userId);
  saveUserData_(userId, data);
  return { success: true };
}

function unlinkKakao(userId) {
  userId = String(userId);
  var data = getUserData_(userId);
  data.kakaoToken = null;
  data.kakaoRefreshToken = null;
  saveUserData_(userId, data);
  return { success: true };
}

function setDiscordWebhook(userId, webhookUrl) {
  userId = String(userId);
  var data = getUserData_(userId);
  data.discordWebhook = webhookUrl ? String(webhookUrl).trim() : null;
  saveUserData_(userId, data);
  return { success: true };
}

function unlinkDiscord(userId) {
  userId = String(userId);
  var data = getUserData_(userId);
  data.discordWebhook = null;
  saveUserData_(userId, data);
  return { success: true };
}
