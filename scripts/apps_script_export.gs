/**
 * TỦ SÁCH TINH HOA - PHẠM HOÀNG
 * Google Apps Script quét đệ quy 100% file PDF trong thư mục Google Drive:
 * "Sách quý PTBT_THAY TUAN TU TE TU TAM" (bao gồm toàn bộ thư mục con, không giới hạn số lượng file)
 * và xuất ra file books_raw.json chuẩn UTF-8.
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
    throw new Error(
      'Không tìm thấy thư mục Google Drive: "' + CONFIG.TARGET_FOLDER_NAME + '".'
    );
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
  Logger.log('Link tải trực tiếp: https://drive.google.com/uc?export=download&id=%s', savedFile.getId());
  Logger.log('Hãy lưu thành D:\\Projects\\TuSach_TinhHoa\\books_raw.json rồi chạy Chay_Toan_Bo_AI.bat');
  Logger.log('====================================================');
}

function findTargetFolder_() {
  if (CONFIG.TARGET_FOLDER_ID && CONFIG.TARGET_FOLDER_ID.trim() !== '') {
    try {
      return DriveApp.getFolderById(CONFIG.TARGET_FOLDER_ID.trim());
    } catch (e) {}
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
    const isPdf = (mime === MimeType.PDF) || /\.pdf$/i.test(name);
    if (!isPdf) continue;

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
      drive_view_url: 'https://drive.google.com/file/d/' + fileId + '/view',
      drive_preview_url: 'https://drive.google.com/file/d/' + fileId + '/preview',
      drive_download_url: 'https://drive.google.com/uc?export=download&id=' + fileId,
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
