/**
 * TỦ SÁCH TINH HOA - PHẠM HOÀNG
 * Google Apps Script:
 * 1. Quét đệ quy 100% file PDF trong thư mục Google Drive "Sách quý PTBT_THAY TUAN TU TE TU TAM"
 *    xuất ra file books_raw.json chuẩn UTF-8.
 * 2. (Tùy chọn nâng cao) Khi triển khai thành Web App (Deploy -> Web app -> Execute as: Me),
 *    hàm doGet(e) cho phép trình đọc Sách Lật 3D trên index.html tải luồng PDF (Base64 chunked)
 *    từ Google Drive để lật trang 3D PDF.js + StPageFlip trực tiếp mà không lộ hay mở link Drive!
 */

const CONFIG = {
  TARGET_FOLDER_NAME: 'Sách quý PTBT_THAY TUAN TU TE TU TAM',
  TARGET_FOLDER_ID: '1Z7esKlHsyxbWQ_rixgcaeiP2uRp9rG7h',
  OUTPUT_FILENAME: 'books_raw.json',
  RECURSIVE_SCAN: true
};

function exportDriveBooksToJson() {
  const folder = findTargetFolder_();
  if (!folder) {
    throw new Error('Không tìm thấy thư mục Google Drive: "' + CONFIG.TARGET_FOLDER_NAME + '".');
  }

  Logger.log('Đang quét đệ quy 100% thư mục: %s (ID: %s)', folder.getName(), folder.getId());
  const books = [];
  scanFolderForPdfs_(folder, folder.getName(), books);

  books.sort(function(a, b) {
    return a.file_name.localeCompare(b.file_name, 'vi');
  });

  const payload = {
    project_name: 'Tủ Sách Tinh Hoa - Phạm Hoàng',
    source_folder_name: folder.getName(),
    source_folder_id: folder.getId(),
    exported_at: new Date().toISOString(),
    total_books: books.length,
    books: books
  };

  const jsonContent = JSON.stringify(payload, null, 2);
  const utf8Blob = Utilities.newBlob(
    jsonContent,
    'application/json; charset=utf-8',
    CONFIG.OUTPUT_FILENAME
  );

  const savedFile = saveJsonFile_(folder, utf8Blob);

  Logger.log('====================================================');
  Logger.log('XUẤT DỮ LIỆU THÀNH CÔNG 100%!');
  Logger.log('Tổng số sách PDF tìm thấy: %s cuốn', books.length);
  Logger.log('Link tải books_raw.json: https://drive.google.com/uc?export=download&id=%s', savedFile.getId());
  Logger.log('Hãy lưu thành D:\\Projects\\TuSach_TinhHoa\\books_raw.json rồi chạy Chay_Toan_Bo_AI.bat');
  Logger.log('====================================================');
}

/**
 * Web App Endpoint tùy chọn: cung cấp dữ liệu Base64 của file PDF theo drive_file_id
 * cho trình đọc Sách Lật 3D (PDF.js + StPageFlip) trên index.html.
 */
function doGet(e) {
  const fileId = (e && e.parameter && e.parameter.id) ? String(e.parameter.id).trim() : '';
  if (!fileId) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: 'Missing id parameter' }))
      .setMimeType(ContentService.MimeType.JSON);
  }
  try {
    const file = DriveApp.getFileById(fileId);
    const sizeBytes = file.getSize();
    if (sizeBytes > 36 * 1024 * 1024) {
      return ContentService
        .createTextOutput(JSON.stringify({
          ok: false,
          error: 'File PDF (' + Math.round(sizeBytes / (1024 * 1024)) + 'MB) vượt quá giới hạn 36MB của Apps Script.'
        }))
        .setMimeType(ContentService.MimeType.JSON);
    }
    const bytes = file.getBlob().getBytes();
    const base64 = Utilities.base64Encode(bytes);
    return ContentService
      .createTextOutput(JSON.stringify({ ok: true, name: file.getName(), size_bytes: sizeBytes, base64: base64 }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService
      .createTextOutput(JSON.stringify({ ok: false, error: String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}

function findTargetFolder_() {
  if (CONFIG.TARGET_FOLDER_ID && CONFIG.TARGET_FOLDER_ID.trim() !== '') {
    try { return DriveApp.getFolderById(CONFIG.TARGET_FOLDER_ID.trim()); } catch (e) {}
  }
  const folders = DriveApp.getFoldersByName(CONFIG.TARGET_FOLDER_NAME);
  if (folders.hasNext()) return folders.next();
  const escaped = CONFIG.TARGET_FOLDER_NAME.replace(/'/g, "\\'");
  const searchIter = DriveApp.searchFolders("title contains '" + escaped + "' and trashed = false");
  return searchIter.hasNext() ? searchIter.next() : null;
}

function scanFolderForPdfs_(folder, currentPath, results) {
  const files = folder.getFiles();
  while (files.hasNext()) {
    const file = files.next();
    if (file.isTrashed()) continue;
    const name = file.getName();
    const mime = file.getMimeType();
    if (mime !== MimeType.PDF && !/\.pdf$/i.test(name)) continue;

    const fileId = file.getId();
    const sizeBytes = file.getSize();
    const sizeMb = Math.round((sizeBytes / (1024 * 1024)) * 100) / 100;
    const updatedDate = file.getLastUpdated();

    results.push({
      drive_file_id: fileId,
      drive_id: fileId,
      file_name: name,
      size_bytes: sizeBytes,
      file_size_mb: sizeMb,
      modified_date: updatedDate ? updatedDate.toISOString() : new Date().toISOString(),
      drive_preview_url: 'https://drive.google.com/file/d/' + fileId + '/preview',
      folder_path: currentPath
    });
  }

  if (CONFIG.RECURSIVE_SCAN) {
    const subFolders = folder.getFolders();
    while (subFolders.hasNext()) {
      const sub = subFolders.next();
      if (sub.isTrashed()) continue;
      scanFolderForPdfs_(sub, currentPath + '/' + sub.getName(), results);
    }
  }
}

function saveJsonFile_(targetFolder, blob) {
  let destinationFolder = targetFolder;
  try {
    const existing = destinationFolder.getFilesByName(CONFIG.OUTPUT_FILENAME);
    while (existing.hasNext()) existing.next().setTrashed(true);
    return destinationFolder.createFile(blob);
  } catch (err) {
    destinationFolder = DriveApp.getRootFolder();
    const existingRoot = destinationFolder.getFilesByName(CONFIG.OUTPUT_FILENAME);
    while (existingRoot.hasNext()) existingRoot.next().setTrashed(true);
    return destinationFolder.createFile(blob);
  }
}
