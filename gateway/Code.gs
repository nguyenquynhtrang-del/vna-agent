/**
 * Cổng Google của VNA Agent (0 token). Chạy dưới tài khoản người triển khai.
 * Máy BTV gọi POST JSON {key, action, ...}. Cổng KHÔNG giữ khoá Claude nào.
 * Script Properties cần có: KEY, SHEET_ID, FOLDER_ID, KHO_ID.
 */
const P = PropertiesService.getScriptProperties();
const TABS = {TA: 'Tiếng Anh', TV: 'Tiếng Việt', JA: 'Tiếng Nhật', TW: 'Tiếng Đài', KO: 'Tiếng Hàn', X: 'Dịch chéo Anh - Việt'};
const LOG_TAB = 'Agent - Nhật ký';
const AGENT_HDR = ['Agent', 'Agent ghi chú', 'Token', 'Người chạy'];
const START_STATES = ['Chạy', 'Chạy lại', ''];

function out_(o) { return ContentService.createTextOutput(JSON.stringify(o)).setMimeType(ContentService.MimeType.JSON); }
function doGet() { return out_({ok: true, msg: 'VNA Agent gateway'}); }
function doPost(e) {
  let b;
  try { b = JSON.parse(e.postData.contents); } catch (err) { return out_({ok: false, err: 'bad json'}); }
  if (!b || b.key !== P.getProperty('KEY')) return out_({ok: false, err: 'unauthorized'});
  try {
    const fn = {readAll: readAll_, read: read_, claim: claim_, finish: finish_, upload: upload_, kho: kho_, cols: cols_, ping: () => ({ok: true})}[b.action];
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
/** Kho ảnh VNA: tìm thư mục con theo tên (vd "Hạ Long"), trả về danh sách ảnh + thumbnail base64 (w=300) hoặc 1 ảnh lớn (id + w). */
function kho_(b) {
  const tok = ScriptApp.getOAuthToken();
  if (b.id) {
    const f = Drive.Files.get(b.id, {fields: 'thumbnailLink,name', supportsAllDrives: true});
    const r = UrlFetchApp.fetch(f.thumbnailLink.replace(/=s\d+$/, '=s' + (b.w || 1600)), {headers: {Authorization: 'Bearer ' + tok}, muteHttpExceptions: true});
    return {ok: r.getResponseCode() == 200, name: f.name, b64: Utilities.base64Encode(r.getContent())};
  }
  const root = P.getProperty('KHO_ID'), q = String(b.q || '').replace(/'/g, "\\'");
  const folders = Drive.Files.list({q: `'${root}' in parents and mimeType='application/vnd.google-apps.folder' and name contains '${q}' and trashed=false`, fields: 'files(id,name)', pageSize: 5, supportsAllDrives: true, includeItemsFromAllDrives: true}).files || [];
  const items = [];
  folders.forEach(fd => {
    const fs = Drive.Files.list({q: `'${fd.id}' in parents and mimeType contains 'image/' and trashed=false`, fields: 'files(id,name,thumbnailLink,imageMediaMetadata(width,height))', pageSize: Math.min(b.n || 15, 30), supportsAllDrives: true, includeItemsFromAllDrives: true}).files || [];
    fs.forEach(f => {
      if (!f.thumbnailLink) return;
      const r = UrlFetchApp.fetch(f.thumbnailLink.replace(/=s\d+$/, '=s300'), {headers: {Authorization: 'Bearer ' + tok}, muteHttpExceptions: true});
      if (r.getResponseCode() == 200) items.push({id: f.id, name: f.name, folder: fd.name, w: (f.imageMediaMetadata || {}).width, h: (f.imageMediaMetadata || {}).height, b64: Utilities.base64Encode(r.getContent())});
    });
  });
  return {ok: true, folders: folders.map(f => f.name), items: items};
}
/** Chạy 1 lần trong trình soạn thảo để cấp quyền + kiểm tra cấu hình. */
function setupCheck() {
  ['KEY', 'SHEET_ID', 'FOLDER_ID', 'KHO_ID'].forEach(k => { if (!P.getProperty(k)) throw 'Thiếu Script Property: ' + k; });
  Logger.log(SpreadsheetApp.openById(sheetId_()).getName());
  Logger.log(DriveApp.getFolderById(P.getProperty('FOLDER_ID')).getName());
  Logger.log(DriveApp.getFolderById(P.getProperty('KHO_ID')).getName());
}
