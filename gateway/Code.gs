/**
 * Cổng Google của VNA Agent (0 token). Chạy dưới tài khoản người triển khai.
 * Máy BTV gọi POST JSON {key, action, ...}. Cổng KHÔNG giữ khoá Claude nào.
 * Script Properties cần có: KEY, SHEET_ID, FOLDER_ID, KHO_ID.
 */
const P = PropertiesService.getScriptProperties();
const TABS = {TA: 'Tiếng Anh', TV: 'Tiếng Việt', JA: 'Tiếng Nhật', TW: 'Tiếng Đài', KO: 'Tiếng Hàn', X: 'Dịch chéo Anh - Việt'};
const LOG_TAB = 'Agent - Nhật ký';
const FACT_TAB = 'Agent - Nguồn đã kiểm';
const FACT_HDR = ['Ngày kiểm', 'Đối tượng', 'Thông tin', 'Giá trị đúng', 'Nguồn', 'Ngày nguồn', 'Bài', 'Người chạy'];
const AGENT_HDR = ['Agent', 'Agent ghi chú', 'Token', 'Người chạy'];
const START_STATES = ['Chạy', 'Chạy lại', ''];

function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function doGet() { return out_({ok: true, msg: 'VNA Agent gateway'}); }
function doPost(e) {
  let b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return out_({ok: false, err: 'bad json'}); }
  if (!b || b.key !== P.getProperty('KEY')) return out_({ok: false, err: 'unauthorized'});
  try {
    const fn = {readAll: readAll_, read: read_, claim: claim_, finish: finish_, upload: upload_, kho: kho_, facts: facts_, factsAdd: factsAdd_, imgs: imgs_, imgsAdd: imgsAdd_, cols: cols_, ping: () => ({ok: true})}[b.action];
    if (!fn) return out_({ok: false, err: 'unknown action'});
    return out_(fn(b));
  } catch (err) { return out_({ok: false, err: String(err)}); }
}
/** ID file sheet: ưu tiên Config.gs (chỉ nằm trên Apps Script, không lên GitHub), sau đó Script Property. */
function sheetId_() { return (typeof SHEET_ID_OVERRIDE !== 'undefined' && SHEET_ID_OVERRIDE) || P.getProperty('SHEET_ID'); }
function sh_(tab) { const s = SpreadsheetApp.openById(sheetId_()).getSheetByName(TABS[tab] || tab); if (!s) throw 'no tab ' + tab; return s; }
/** Tìm cột theo tiêu đề dòng 1 (đổi vị trí cột không ảnh hưởng). */
function col_(s, name) {
  const h = s.getRange(1, 1, 1, s.getLastColumn()).getValues()[0].map(x => String(x).trim().toLowerCase());
  let i = h.indexOf(name.toLowerCase()); if (i < 0) i = h.findIndex(x => x.indexOf(name.toLowerCase()) === 0);
  if (i < 0) throw 'chưa có cột ' + name; return i + 1;
}
function agentCol_(s) { return col_(s, 'Agent'); }
function setAgent_(s, row, vals) { // vals: {Agent, 'Agent ghi chú', Token, 'Người chạy'}
  Object.keys(vals).forEach(k => { if (vals[k] !== undefined) s.getRange(row, col_(s, k)).setValue(vals[k]); });
}
function cols_(b) { const s = sh_(b.tab); return {ok: true, agentCol: agentCol_(s), header: s.getRange(1, 1, 1, s.getLastColumn()).getValues()[0]}; }
/** Đọc toàn bộ giá trị hiển thị của 1 tab (máy BTV không cần file public). */
function read_(b) { const s = sh_(b.tab); return {ok: true, values: s.getDataRange().getDisplayValues()}; }
/** Đọc tất cả tab bài trong 1 lần gọi (giảm tải khi nhiều máy BTV cùng chạy). */
function readAll_(b) { const o = {}; (b.tabs || Object.keys(TABS)).forEach(t => { try { o[t] = sh_(t).getDataRange().getDisplayValues(); } catch (e) {} }); return {ok: true, tabs: o}; }
/** Nhận bài: khoá, kiểm tra trạng thái còn đúng, đổi sang Đang chạy. Chống 2 máy chạy cùng 1 bài. */
function claim_(b) {
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const s = sh_(b.tab), c = agentCol_(s), cur = String(s.getRange(b.row, c).getValue()).trim();
    const allow = b.expect || START_STATES;
    if (allow.indexOf(cur) < 0) return {ok: false, err: 'trạng thái hiện tại: ' + cur};
    if (b.check) { // đảm bảo đúng bài (URL/slug ở cột chỉ định)
      const v = String(s.getRange(b.row, b.check.col).getValue()).trim();
      if (v !== String(b.check.val).trim()) return {ok: false, err: 'dòng đã đổi'};
    }
    setAgent_(s, b.row, {'Agent': 'Đang chạy', 'Agent ghi chú': 'Bắt đầu ' + Utilities.formatDate(new Date(), 'Asia/Ho_Chi_Minh', 'dd/MM HH:mm'), 'Token': '', 'Người chạy': b.who || ''});
    SpreadsheetApp.flush();
    return {ok: true};
  } finally { lock.releaseLock(); }
}
/** Ghi kết quả: trạng thái, ghi chú, token, link (vào cột linkCol nếu có) + nhật ký. */
function finish_(b) {
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try {
    const s = sh_(b.tab);
    setAgent_(s, b.row, {'Agent': b.status, 'Agent ghi chú': b.note || '', 'Token': b.token || '', 'Người chạy': b.who || ''});
    if (b.link && (b.linkName || b.linkCol)) s.getRange(b.row, b.linkName ? col_(s, b.linkName) : b.linkCol).setValue(b.link);
    const ss = s.getParent(); let lg = ss.getSheetByName(LOG_TAB);
    if (!lg) { lg = ss.insertSheet(LOG_TAB); lg.appendRow(['Thời điểm', 'Tab', 'Dòng', 'Bài', 'Người chạy', 'Trạng thái', 'Link Docs', 'Token vào', 'Token ra', 'Thời gian (giây)', 'Ghi chú']); lg.setFrozenRows(1); }
    const u = b.usage || {};
    lg.appendRow([new Date(), TABS[b.tab] || b.tab, b.row, b.title || '', b.who || '', b.status, b.link || '', u.in || '', u.out || '', u.sec || '', b.note || '']);
    return {ok: true};
  } finally { lock.releaseLock(); }
}
/** Tải .docx/.html lên thư mục chung và chuyển thành Google Docs (tracked changes → Đề xuất, comment → Bình luận). */
function upload_(b) {
  const blob = Utilities.newBlob(Utilities.base64Decode(b.b64), b.mime, b.title);
  const f = Drive.Files.create({name: b.title, mimeType: 'application/vnd.google-apps.document', parents: [P.getProperty('FOLDER_ID')]}, blob, {supportsAllDrives: true});
  return {ok: true, id: f.id, url: 'https://docs.google.com/document/d/' + f.id + '/edit'};
}
/** Các kho ảnh Agent tra: KHO_ID (Ảnh Du lịch VNA 2025-2026) + mọi dòng ở tab "Checklist Ảnh" có cột B là link folder Drive và cột C = VNA/CTV.
 *  Thêm/bớt kho chỉ cần sửa tab đó (cache 10 phút). */
function khoRoots_() {
  const cache = CacheService.getScriptCache(), hit = cache.get('khoRoots');
  if (hit) return JSON.parse(hit);
  const roots = [{id: P.getProperty('KHO_ID'), name: 'Ảnh Du lịch VNA (2025 - 2026)', vna: true}];
  try {
    sh_('Checklist Ảnh').getDataRange().getDisplayValues().forEach(r => {
      const m = String(r[1] || '').match(/folders\/([\w-]{20,})/), t = String(r[2] || '').trim().toUpperCase();
      if (m && (t == 'VNA' || t == 'CTV') && !roots.some(x => x.id == m[1])) roots.push({id: m[1], name: String(r[0] || t).trim(), vna: t == 'VNA'});
    });
  } catch (e) {}
  roots.forEach(r => { try { r.dname = Drive.Files.get(r.id, {fields: 'name', supportsAllDrives: true}).name; } catch (e) { r.dname = ''; } });   // folder không truy cập được → dname rỗng → bỏ qua
  cache.put('khoRoots', JSON.stringify(roots), 600);
  return roots;
}
/** Kho ảnh VNA: tìm thư mục con theo tên (vd "Hạ Long"), trả về danh sách ảnh + thumbnail base64 (w=300) hoặc 1 ảnh lớn (id + w). */
function kho_(b) {
  const tok = ScriptApp.getOAuthToken();
  if (b.id) {
    const f = Drive.Files.get(b.id, {fields: 'thumbnailLink,name', supportsAllDrives: true});
    const r = UrlFetchApp.fetch(f.thumbnailLink.replace(/=s\d+$/, '=s' + (b.w || 1600)), {headers: {Authorization: 'Bearer ' + tok}, muteHttpExceptions: true});
    return {ok: r.getResponseCode() == 200, name: f.name, b64: Utilities.base64Encode(r.getContent())};
  }
  const q = String(b.q || '').replace(/'/g, "\\'"), roots = khoRoots_(), rid = {}, opt = {supportsAllDrives: true, includeItemsFromAllDrives: true};
  roots.forEach(r => rid[r.id] = r);
  const folders = [], seen = {}, add = (id, name, r) => { if (!seen[id] && folders.length < 6) { seen[id] = 1; folders.push({id: id, name: name, root: r}); } };
  const lq = q.toLowerCase();
  roots.forEach(r => { if (!r.dname) return; try { (Drive.Files.list(Object.assign({q: `'${r.id}' in parents and mimeType='application/vnd.google-apps.folder' and name contains '${q}' and trashed=false`, fields: 'files(id,name)', pageSize: 5}, opt)).files || []).forEach(f => add(f.id, f.name, r)); } catch (e) {} });
  if (folders.length < 3) {   // thư mục cấp 2 (vd "6. Vietnam Destinations / Miền Trung / Đà Nẵng")
    roots.forEach(r => {
      if (!r.dname || folders.length >= 6) return;
      try {
        const subs = (Drive.Files.list(Object.assign({q: `'${r.id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false`, fields: 'files(id)', pageSize: 40}, opt)).files || []).map(f => `'${f.id}' in parents`);
        for (let k = 0; k < subs.length && folders.length < 6; k += 20)
          (Drive.Files.list(Object.assign({q: `(${subs.slice(k, k + 20).join(' or ')}) and mimeType='application/vnd.google-apps.folder' and name contains '${q}' and trashed=false`, fields: 'files(id,name)', pageSize: 5}, opt)).files || []).forEach(f => add(f.id, f.name, r));
      } catch (e) {}
    });
  }
  roots.forEach(r => { if (r.dname && r.dname.toLowerCase().indexOf(lq) >= 0) add(r.id, r.dname, r); });   // folder gốc tên chứa nhiều địa danh (vd "Ảnh Hà Nội, Đà Nẵng…") → xếp sau folder con đúng tên
  const items = [];
  folders.forEach(fd => {
    let fs = []; try { fs = Drive.Files.list(Object.assign({q: `'${fd.id}' in parents and mimeType contains 'image/' and trashed=false`, fields: 'files(id,name,thumbnailLink,imageMediaMetadata(width,height))', pageSize: Math.min(b.n || 15, 30)}, opt)).files || []; } catch (e) {}
    fs.forEach(f => {
      if (!f.thumbnailLink) return;
      const r = UrlFetchApp.fetch(f.thumbnailLink.replace(/=s\d+$/, '=s300'), {headers: {Authorization: 'Bearer ' + tok}, muteHttpExceptions: true});
      if (r.getResponseCode() == 200) items.push({id: f.id, name: f.name, folder: fd.name, kho: fd.root.name, vna: fd.root.vna, w: (f.imageMediaMetadata || {}).width, h: (f.imageMediaMetadata || {}).height, b64: Utilities.base64Encode(r.getContent())});
    });
  });
  return {ok: true, folders: folders.map(f => f.root.name + ' / ' + f.name), items: items};
}
/** Kho thông tin đã kiểm chứng (dùng chung mọi BTV, tránh tìm lại cùng 1 thông tin). */
function factSheet_() {
  const ss = SpreadsheetApp.openById(sheetId_()); let s = ss.getSheetByName(FACT_TAB);
  if (!s) { s = ss.insertSheet(FACT_TAB); s.appendRow(FACT_HDR); s.setFrozenRows(1); }
  return s;
}
function facts_(b) {
  const s = factSheet_(), n = s.getLastRow(); if (n < 2) return {ok: true, rows: []};
  const lim = Date.now() - (b.days || 30) * 864e5, seen = {}, rows = [];
  const v = s.getRange(2, 1, n - 1, FACT_HDR.length).getValues();
  for (let i = v.length - 1; i >= 0; i--) {   // mới nhất trước, mỗi (đối tượng, thông tin) giữ 1 dòng
    const r = v[i], t = r[0] instanceof Date ? r[0].getTime() : 0; if (t < lim) continue;
    const k = String(r[1]).toLowerCase() + '|' + String(r[2]).toLowerCase(); if (seen[k]) continue; seen[k] = 1;
    const d = x => x instanceof Date ? Utilities.formatDate(x, "Asia/Ho_Chi_Minh", "dd/MM/yyyy") : String(x);
    rows.push({dt: String(r[1]), tt: String(r[2]), gt: String(r[3]), nguon: String(r[4]), ngay: d(r[5]) || d(r[0])});
  }
  return {ok: true, rows: rows};
}
function factsAdd_(b) {
  const rows = (b.rows || []).filter(r => r && r.length >= 4).map(r => [new Date()].concat(r.slice(0, 7).map(String)));
  if (!rows.length) return {ok: true, n: 0};
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try { const s = factSheet_(); s.getRange(s.getLastRow() + 1, 1, rows.length, FACT_HDR.length).setValues(rows.map(r => r.concat(Array(FACT_HDR.length - r.length).fill('')).slice(0, FACT_HDR.length))); }
  finally { lock.releaseLock(); }
  return {ok: true, n: rows.length};
}
/** Kho ảnh đã chọn (dùng chung mọi BTV): chủ đề → ảnh + nguồn/giấy phép, để bài sau dùng lại không tốn token. */
const IMG_TAB = 'Agent - Kho ảnh';
const IMG_HDR = ['Ngày chọn', 'Chủ đề', 'Ngôn ngữ', 'Chú thích', 'URL ảnh', 'Trang nguồn', 'Giấy phép', 'Tác giả', 'Mã kho VNA', 'Bài', 'Người chạy'];
function imgSheet_() {
  const ss = SpreadsheetApp.openById(sheetId_()); let s = ss.getSheetByName(IMG_TAB);
  if (!s) { s = ss.insertSheet(IMG_TAB); s.appendRow(IMG_HDR); s.setFrozenRows(1); }
  return s;
}
function imgs_(b) {
  const s = imgSheet_(), n = s.getLastRow(); if (n < 2) return {ok: true, rows: []};
  const v = s.getRange(2, 1, n - 1, IMG_HDR.length).getValues(), lim = Date.now() - (b.days || 365) * 864e5;
  return {ok: true, rows: v.filter(r => r[0] instanceof Date && r[0].getTime() >= lim).map(r => ({
    chu_de: String(r[1]), lang: String(r[2]), caption: String(r[3]), src: String(r[4]), page: String(r[5]), license: String(r[6]), author: String(r[7]), kho_id: String(r[8]), bai: String(r[9])}))};
}
function imgsAdd_(b) {
  const rows = (b.rows || []).filter(r => r && r.length >= 4).map(r => [new Date()].concat(r.slice(0, IMG_HDR.length - 1).map(String)));
  if (!rows.length) return {ok: true, n: 0};
  const lock = LockService.getScriptLock(); lock.waitLock(20000);
  try { const s = imgSheet_(); s.getRange(s.getLastRow() + 1, 1, rows.length, IMG_HDR.length).setValues(rows.map(r => r.concat(Array(IMG_HDR.length).fill('')).slice(0, IMG_HDR.length))); }
  finally { lock.releaseLock(); }
  return {ok: true, n: rows.length};
}
/** Chạy 1 lần trong trình soạn thảo để cấp quyền + kiểm tra cấu hình. */
function setupCheck() {
  ['KEY', 'SHEET_ID', 'FOLDER_ID', 'KHO_ID'].forEach(k => { if (!P.getProperty(k)) throw 'Thiếu Script Property: ' + k; });
  Logger.log(SpreadsheetApp.openById(sheetId_()).getName());
  Logger.log(DriveApp.getFolderById(P.getProperty('FOLDER_ID')).getName());
  Logger.log(DriveApp.getFolderById(P.getProperty('KHO_ID')).getName());
}
