/**
 * TỦ SÁCH TINH HOA - PHẠM HOÀNG
 * Google Apps Script xuất danh sách sách PDF từ thư mục Google Drive:
 * "Sách quý PTBT_THAY TUAN TU TE TU TAM" ra file books_raw.json chuẩn UTF-8.
 *
 * HƯỚNG DẪN SỬ DỤNG:
 * 1. Truy cập https://script.google.com/ -> Tạo Dự án mới (New Project).
 * 2. Dán toàn bộ nội dung file này vào Code.gs và bấm Lưu (Ctrl + S).
 * 3. Chọn hàm exportDriveBooksToJson trên thanh công cụ và bấm Chạy (Run).
 * 4. Cấp quyền đọc Google Drive lần đầu tiên khi được hỏi.
 * 5. Mở Nhật ký thực thi (Execution Log) để lấy link tải file books_raw.json
 *    và đặt file vào D:\Projects\TuSach_TinhHoa\books_raw.json (hoặc thư mục Downloads).
 */

const CONFIG = {
  TARGET_FOLDER_NAME: 'Sách quý PTBT_THAY TUAN TU TE TU TAM',
  TARGET_FOLDER_ID: '', // Tùy chọn: điền Folder ID nếu muốn chỉ định trực tiếp
  OUTPUT_FILENAME: 'books_raw.json',
  RECURSIVE_SCAN: true
};

function exportDriveBooksToJson() {
  const folder = findTargetFolder_();
  if (!folder) {
    throw new Error(
      'Không tìm thấy thư mục Google Drive: "' + CONFIG.TARGET_FOLDER_NAME + '". ' +
      'Hãy kiểm tra lại tên thư mục hoặc điền TARGET_FOLDER_ID trong CONFIG.'
    );
  }

  Logger.log('Đang quét thư mục: %s (ID: %s)', folder.getName(), folder.getId());
  const books = [];
  scanFolderForPdfs_(folder, folder.getName(), books);

  // Sắp xếp theo tên file bảng chữ cái tiếng Việt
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
  Logger.log('XUẤT DỮ LIỆU THÀNH CÔNG!');
  Logger.log('Tổng số sách PDF tìm thấy: %s cuốn', books.length);
  Logger.log('Tên file xuất: %s', savedFile.getName());
  Logger.log('Link mở file trên Drive: %s', savedFile.getUrl());
  Logger.log('Link tải trực tiếp: https://drive.google.com/uc?export=download&id=%s', savedFile.getId());
  Logger.log('Hãy tải file books_raw.json về D:\\Projects\\TuSach_TinhHoa\\ rồi chạy Cap_Nhat_Va_Xuat_Ban.bat');
  Logger.log('====================================================');
}

/**
 * Tìm thư mục mục tiêu theo ID hoặc theo Tên (bao gồm cả thư mục được chia sẻ "Shared with me").
 */
function findTargetFolder_() {
  if (CONFIG.TARGET_FOLDER_ID && CONFIG.TARGET_FOLDER_ID.trim() !== '') {
    return DriveApp.getFolderById(CONFIG.TARGET_FOLDER_ID.trim());
  }

  const folders = DriveApp.getFoldersByName(CONFIG.TARGET_FOLDER_NAME);
  if (folders.hasNext()) {
    return folders.next();
  }

  // Tìm mở rộng trường hợp tên thư mục chứa khoảng trắng dư
  const escaped = CONFIG.TARGET_FOLDER_NAME.replace(/'/g, "\\'");
  const searchIter = DriveApp.searchFolders("title contains '" + escaped + "' and trashed = false");
  if (searchIter.hasNext()) {
    return searchIter.next();
  }

  return null;
}

/**
 * Quét đệ quy toàn bộ file PDF trong thư mục và các thư mục con.
 */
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
      drive_id: fileId,
      file_name: name,
      size_bytes: sizeBytes,
      size_mb: sizeMb,
      size_display: sizeMb >= 1 ? (sizeMb.toFixed(2) + ' MB') : (Math.max(1, Math.round(sizeBytes / 1024)) + ' KB'),
      updated_at: updatedDate ? updatedDate.toISOString() : new Date().toISOString(),
      drive_url: 'https://drive.google.com/file/d/' + fileId + '/view',
      preview_url: 'https://drive.google.com/file/d/' + fileId + '/preview',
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

/**
 * Lưu hoặc cập nhật file books_raw.json.
 * Nếu thư mục nguồn là thư mục chia sẻ chỉ có quyền Xem (View-only), tự động lưu vào My Drive gốc.
 */
function saveJsonFile_(targetFolder, blob) {
  let destinationFolder = targetFolder;
  try {
    const existing = destinationFolder.getFilesByName(CONFIG.OUTPUT_FILENAME);
    while (existing.hasNext()) {
      existing.next().setTrashed(true);
    }
    return destinationFolder.createFile(blob);
  } catch (err) {
    Logger.log('Thư mục nguồn chỉ có quyền đọc, chuyển sang lưu tại My Drive gốc...');
    destinationFolder = DriveApp.getRootFolder();
    const existingRoot = destinationFolder.getFilesByName(CONFIG.OUTPUT_FILENAME);
    while (existingRoot.hasNext()) {
      existingRoot.next().setTrashed(true);
    }
    return destinationFolder.createFile(blob);
  }
}
