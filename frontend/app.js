const $ = (id) => document.getElementById(id);
let sessionToken = sessionStorage.getItem("wifiShareSession") || "";
let isAdmin = false;
let heartbeatTimer = null;
let heartbeatIntervalMs = 5000;
let defaultChunkSizeBytes = 8 * 1024 * 1024;
let defaultUploadConcurrency = 1;
let selectedFiles = new Set();
let selectedServerFiles = new Set();
let transferInProgress = 0;
const UPLOAD_RETRY_ATTEMPTS = 3;
const UPLOAD_RETRY_BASE_DELAY_MS = 500;

function authHeaders() {
  return { Authorization: `Bearer ${sessionToken}` };
}
function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024, index = 0;
  while (value >= 1024 && index < units.length - 1) { value /= 1024; index++; }
  return `${value.toFixed(1)} ${units[index]}`;
}
function formatRate(bytesPerSecond) {
  if (!Number.isFinite(bytesPerSecond) || bytesPerSecond <= 0) return "0 B/s";
  return `${formatBytes(bytesPerSecond)}/s`;
}
function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "--";
  if (seconds < 60) return `${Math.ceil(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const secs = Math.ceil(seconds % 60);
  return `${mins}m ${secs}s`;
}
function postTransferProgress(payload, admin) {
  fetch(admin ? "/api/admin/transfers/progress" : "/api/transfers/progress", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(admin ? {} : authHeaders()) },
    body: JSON.stringify(payload),
    keepalive: true
  }).catch(() => {});
}
function transferProgressPayload(id, kind, filename, transferred, total, startedAt) {
  const elapsed = Math.max(0.001, (performance.now() - startedAt) / 1000);
  const speed = transferred / elapsed;
  return {
    transfer_id: id,
    kind,
    filename,
    transferred,
    total,
    speed_bps: speed,
    eta_seconds: (total - transferred) / Math.max(speed, 1),
    complete: transferred >= total
  };
}
async function loadStatus() {
  try {
    const response = await fetch("/api/status");
    const status = await response.json();
    heartbeatIntervalMs = status.heartbeat_interval * 1000;
    defaultChunkSizeBytes = status.default_chunk_bytes || defaultChunkSizeBytes;
    defaultUploadConcurrency = status.default_upload_concurrency || defaultUploadConcurrency;
    $("serverState").textContent = status.paired ? "Client connected" : "Server ready";
    // The admin token endpoint deliberately works only from the server computer.
    const admin = await fetch("/api/admin/pairing");
    if (admin.ok) {
      const details = await admin.json();
      isAdmin = true;
      $("adminPanel").classList.remove("hidden");
      $("clientPanel").classList.add("hidden");
      $("serverSessionControls").classList.toggle("hidden", !status.paired);
      $("pairingToken").textContent = details.token || "Already paired";
      $("tokenExpiry").textContent = details.expires_in
        ? `Expires in ${details.expires_in} seconds`
        : "Pairing token unavailable";
      $("qrPanel").classList.toggle("hidden", !details.token);
      if (details.token) {
        $("pairingQr").src = `/api/admin/pairing/qr?v=${Date.now()}`;
        $("clientUrl").href = details.client_url;
      }
      await refreshServerFiles();
    } else {
      isAdmin = false;
      $("adminPanel").classList.add("hidden");
      $("clientPanel").classList.remove("hidden");
      $("serverSessionControls").classList.add("hidden");
    }
  } catch {
    $("serverState").textContent = "Server unavailable";
  }
}
async function pair() {
  const token = $("pairToken").value.trim().toUpperCase();
  $("pairMessage").textContent = "Connecting…";
  $("pairButton").disabled = true;
  try {
    const response = await fetch("/api/pair", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Pairing failed");
    sessionToken = data.session_token;
    sessionStorage.setItem("wifiShareSession", sessionToken);
    $("pairMessage").textContent = "Connected successfully.";
    history.replaceState(null, "", window.location.pathname);
    $("clientPanel").classList.add("hidden");
    $("transferPanel").classList.remove("hidden");
    await refreshFiles();
    startHeartbeat();
  } catch (error) {
    $("pairMessage").textContent = error.message;
  } finally {
    $("pairButton").disabled = false;
  }
}
async function refreshFiles() {
  const response = await fetch("/api/files", { headers: authHeaders() });
  if (!response.ok) {
    $("fileList").textContent = "Unable to load files. Please reconnect.";
    return;
  }
  const data = await response.json();
  renderFileList($("fileList"), data.files, selectedFiles, false);
}
async function refreshServerFiles() {
  const response = await fetch("/api/admin/files");
  if (!response.ok) {
    $("serverFileList").textContent = "Unable to load shared files.";
    return;
  }
  const data = await response.json();
  renderFileList($("serverFileList"), data.files, selectedServerFiles, true);
}
function renderFileList(container, files, selection, admin) {
  container.replaceChildren();
  selection.forEach((id) => {
    if (!files.some((file) => file.id === id)) selection.delete(id);
  });
  if (!files.length) {
    const empty = document.createElement("li");
    empty.textContent = "No files have been shared yet.";
    container.append(empty);
    return;
  }
  for (const file of files) {
    const li = document.createElement("li");
    li.dataset.fileId = file.id;
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = selection.has(file.id);
    checkbox.ariaLabel = `Select ${file.name}`;
    checkbox.onchange = () => {
      if (checkbox.checked) selection.add(file.id);
      else selection.delete(file.id);
      syncSelectionControls(admin);
    };
    const info = document.createElement("span");
    info.textContent = `${file.name} · ${formatBytes(file.size)}`;
    const actions = document.createElement("div");
    actions.className = "file-actions";
    const download = document.createElement("button");
    download.textContent = "Download";
    download.onclick = () => downloadFile(file, admin);
    const remove = document.createElement("button");
    remove.textContent = "Delete";
    remove.className = "secondary";
    remove.onclick = () => deleteFile([file.id], admin);
    actions.append(download, remove);
    li.append(checkbox, info, actions);
    container.append(li);
  }
  syncSelectionControls(admin);
}
function syncSelectionControls(admin) {
  const selection = admin ? selectedServerFiles : selectedFiles;
  const selectAll = $(admin ? "serverSelectAll" : "selectAll");
  const checkboxes = (admin ? $("serverFileList") : $("fileList")).querySelectorAll("input[type=checkbox]");
  selectAll.checked = checkboxes.length > 0 && [...checkboxes].every((item) => item.checked);
  $(admin ? "serverDownloadSelected" : "downloadSelected").disabled = selection.size === 0;
  $(admin ? "serverDeleteSelected" : "deleteSelected").disabled = selection.size === 0;
}
async function downloadFile(file, admin = false) {
  if ("showSaveFilePicker" in window) {
    try {
      const fileHandle = await window.showSaveFilePicker({ suggestedName: file.name });
      await downloadFileWithProgress(file, fileHandle, admin);
      return;
    } catch (error) {
      if (error.name === "AbortError") return;
    }
  }

  const data = await createDownloadTicket([file.id], admin);
  if (data) window.location.assign(data.url);
}
async function createDownloadTicket(fileIds, admin) {
  const response = await fetch(
    admin ? "/api/admin/download-ticket" : "/api/download-ticket",
    {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(admin ? {} : authHeaders()) },
      body: JSON.stringify({ file_ids: fileIds })
    }
  );
  if (!response.ok) {
    alert("Download failed");
    return null;
  }
  return response.json();
}
async function downloadFileWithProgress(file, fileHandle, admin) {
  const writable = await fileHandle.createWritable();
  const transferId = `download-${file.id}-${Date.now()}`;
  const startedAt = performance.now();
  let offset = 0;
  transferInProgress += 1;
  const statsEl = admin ? $("serverUploadStats") : $("uploadStats");
  try {
    const ticket = await createDownloadTicket([file.id], admin);
    if (!ticket) return;
    while (offset < file.size) {
      const end = Math.min(offset + defaultChunkSizeBytes, file.size) - 1;
      const response = await fetch(ticket.url, {
        headers: { Range: `bytes=${offset}-${end}` },
      });
      if (response.status !== 206) {
        await response.body?.cancel();
        throw new Error("The server does not support the required resumable range download");
      }
      await writable.write(await response.arrayBuffer());
      offset = end + 1;
      const progress = transferProgressPayload(
        transferId, "download", file.name, offset, file.size, startedAt
      );
      const percent = (offset / file.size) * 100;
      statsEl.textContent = `${formatBytes(offset)} / ${formatBytes(file.size)} • ${formatRate(progress.speed_bps)} • ETA ${formatDuration(progress.eta_seconds)} • Downloading`;
      postTransferProgress(progress, admin);
      if (!admin) $("progressBar").style.width = `${percent}%`;
      else $("serverProgressBar").style.width = `${percent}%`;
    }
    await writable.close();
    statsEl.textContent = `Download complete: ${file.name}`;
  } catch (error) {
    await writable.abort().catch(() => {});
    throw error;
  } finally {
    transferInProgress = Math.max(0, transferInProgress - 1);
  }
}
async function wait(ms) {
  await new Promise((resolve) => setTimeout(resolve, ms));
}
function uploadCacheKey(file, admin) {
  return `pocketbeam-upload:${admin ? "admin" : "client"}:${file.name}:${file.size}:${file.lastModified}`;
}
async function initializeChunkedUpload(file, admin, uploadId) {
  const response = await fetch(
    admin ? "/api/admin/uploads/init" : "/api/uploads/init",
    {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(admin ? {} : authHeaders()) },
      body: JSON.stringify({
        filename: file.name,
        total_size: file.size,
        chunk_size: defaultChunkSizeBytes,
        file_sha256: null,
        upload_id: uploadId || null
      })
    }
  );
  if (response.status === 409 && uploadId) {
    return null;
  }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || "Unable to initialize chunked upload");
  }
  return response.json();
}
async function putChunkWithRetry(url, body, headers) {
  for (let attempt = 0; attempt < UPLOAD_RETRY_ATTEMPTS; attempt += 1) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 120000);
    try {
      const response = await fetch(url, {
        method: "PUT",
        headers,
        body,
        signal: controller.signal
      });
      clearTimeout(timeout);
      if (response.ok) return;
      const data = await response.json().catch(() => ({}));
      throw new Error(data.detail || `Chunk upload failed (${response.status})`);
    } catch (error) {
      clearTimeout(timeout);
      if (attempt === UPLOAD_RETRY_ATTEMPTS - 1) throw error;
      await wait(UPLOAD_RETRY_BASE_DELAY_MS * (2 ** attempt));
    }
  }
}
function bytesForChunk(index, chunkSize, totalSize) {
  const start = index * chunkSize;
  return Math.min(chunkSize, totalSize - start);
}
async function uploadFileInChunks(file, admin, onProgress) {
  const cacheKey = uploadCacheKey(file, admin);
  let uploadId = localStorage.getItem(cacheKey);
  let init = await initializeChunkedUpload(file, admin, uploadId);
  if (init === null) {
    localStorage.removeItem(cacheKey);
    uploadId = null;
    init = await initializeChunkedUpload(file, admin, null);
  }
  uploadId = init.upload_id;
  localStorage.setItem(cacheKey, uploadId);

  const uploaded = new Set(init.uploaded_chunks);
  let uploadedBytes = [...uploaded].reduce(
    (sum, chunkIndex) => sum + bytesForChunk(chunkIndex, init.chunk_size, init.total_size),
    0
  );
  onProgress(uploadedBytes, uploadId);

  const pending = [...init.missing_chunks];
  const parallelWorkers = Math.min(defaultUploadConcurrency, pending.length || 1);
  const baseUrl = `${admin ? "/api/admin/uploads" : "/api/uploads"}/${encodeURIComponent(uploadId)}/chunks/`;
  const runWorker = async () => {
    while (pending.length) {
      const chunkIndex = pending.shift();
      if (chunkIndex === undefined) return;
      const start = chunkIndex * init.chunk_size;
      const end = Math.min(start + init.chunk_size, init.total_size);
      const chunk = file.slice(start, end);
      await putChunkWithRetry(
        `${baseUrl}${chunkIndex}`,
        chunk,
        admin ? {} : authHeaders()
      );
      uploaded.add(chunkIndex);
      uploadedBytes += chunk.size;
      onProgress(uploadedBytes, uploadId);
    }
  };
  await Promise.all(Array.from({ length: parallelWorkers }, () => runWorker()));

  const completeResponse = await fetch(
    `${admin ? "/api/admin/uploads" : "/api/uploads"}/${encodeURIComponent(uploadId)}/complete`,
    {
      method: "POST",
      headers: admin ? {} : authHeaders()
    }
  );
  if (!completeResponse.ok) {
    const data = await completeResponse.json().catch(() => ({}));
    throw new Error(data.detail || "Unable to complete upload");
  }
  localStorage.removeItem(cacheKey);
  return { ...(await completeResponse.json()), upload_id: uploadId };
}
async function uploadFilesChunked(files, admin, messageEl, progressBarEl, triggerButtonEl) {
  const totalBytes = files.reduce((sum, file) => sum + file.size, 0);
  let completedBytes = 0;
  const startedAt = performance.now();
  transferInProgress += 1;
  triggerButtonEl.disabled = true;
  progressBarEl.style.width = "0";
  const statsEl = admin ? $("serverUploadStats") : $("uploadStats");
  statsEl.textContent = "";
  const report = (overallBytes, activeFileName) => {
    const elapsedSec = Math.max(0.001, (performance.now() - startedAt) / 1000);
    const speed = overallBytes / elapsedSec;
    const remaining = Math.max(0, totalBytes - overallBytes);
    const etaSec = remaining / Math.max(speed, 1);
    statsEl.textContent = `${formatBytes(overallBytes)} / ${formatBytes(totalBytes)} • ${formatRate(speed)} • ETA ${formatDuration(etaSec)} • ${activeFileName}`;
  };
  for (const file of files) {
    messageEl.textContent = `Uploading ${file.name}...`;
    const completed = await uploadFileInChunks(file, admin, (fileUploadedBytes, uploadId) => {
      const overall = completedBytes + fileUploadedBytes;
      progressBarEl.style.width = `${(overall / totalBytes) * 100}%`;
      report(overall, file.name);
      const speed = overall / Math.max(0.001, (performance.now() - startedAt) / 1000);
      postTransferProgress({
        transfer_id: uploadId,
        kind: "upload",
        filename: file.name,
        transferred: overall,
        total: totalBytes,
        speed_bps: speed,
        eta_seconds: (totalBytes - overall) / Math.max(speed, 1),
        complete: false
      }, admin);
    });
    const finalSpeed = totalBytes / Math.max(0.001, (performance.now() - startedAt) / 1000);
    postTransferProgress({
      transfer_id: completed.upload_id,
      kind: "upload",
      filename: file.name,
      transferred: completedBytes + file.size,
      total: totalBytes,
      speed_bps: finalSpeed,
      eta_seconds: 0,
      complete: completedBytes + file.size >= totalBytes
    }, admin);
    completedBytes += file.size;
  }
  progressBarEl.style.width = "100%";
  messageEl.textContent = `${files.length} file${files.length === 1 ? "" : "s"} uploaded.`;
  report(totalBytes, "Completed");
  triggerButtonEl.disabled = false;
  transferInProgress = Math.max(0, transferInProgress - 1);
}
async function deleteFile(ids, admin = false) {
  if (!confirm(ids.length === 1 ? "Delete this shared file?" : `Delete ${ids.length} shared files?`)) return;
  const response = await fetch(admin ? "/api/admin/files" : "/api/files", {
    method: "DELETE",
    headers: { "Content-Type": "application/json", ...(admin ? {} : authHeaders()) },
    body: JSON.stringify({ file_ids: ids })
  });
  if (response.ok) {
    (admin ? selectedServerFiles : selectedFiles).clear();
    if (admin) await refreshServerFiles();
    else await refreshFiles();
  }
  else alert("Delete failed");
}
function selectAllFiles(admin) {
  const selection = admin ? selectedServerFiles : selectedFiles;
  const container = admin ? $("serverFileList") : $("fileList");
  const checked = $(admin ? "serverSelectAll" : "selectAll").checked;
  container.querySelectorAll("input[type=checkbox]").forEach((checkbox, index) => {
    checkbox.checked = checked;
    const knownId = currentFileId(container, index);
    if (checked && knownId) selection.add(knownId);
    else if (knownId) selection.delete(knownId);
  });
  syncSelectionControls(admin);
}
function currentFileId(container, index) {
  return container.querySelectorAll("li")[index]?.dataset.fileId || "";
}
async function downloadSelectedFiles(admin) {
  const selection = admin ? selectedServerFiles : selectedFiles;
  if (!selection.size) return;
  const data = await createDownloadTicket([...selection], admin);
  if (data) window.location.assign(data.url);
}
async function uploadFile() {
  const selectedFiles = [...$("fileInput").files];
  if (!selectedFiles.length) { $("uploadMessage").textContent = "Choose at least one file first."; return; }
  try {
    await uploadFilesChunked(
      selectedFiles,
      false,
      $("uploadMessage"),
      $("progressBar"),
      $("uploadButton")
    );
    $("fileInput").value = "";
    await refreshFiles();
    if (isAdmin) await refreshServerFiles();
  } catch (error) {
    $("uploadMessage").textContent = `Upload failed: ${error.message}`;
    $("uploadStats").textContent = "Upload paused. Retry will resume from saved chunks.";
    $("uploadButton").disabled = false;
    transferInProgress = Math.max(0, transferInProgress - 1);
  }
}
async function serverUploadFile() {
  const selectedFiles = [...$("serverFileInput").files];
  if (!selectedFiles.length) {
    $("serverUploadMessage").textContent = "Choose at least one file first.";
    return;
  }
  try {
    await uploadFilesChunked(
      selectedFiles,
      true,
      $("serverUploadMessage"),
      $("serverProgressBar"),
      $("serverUploadButton")
    );
    $("serverFileInput").value = "";
    await refreshServerFiles();
  } catch (error) {
    $("serverUploadMessage").textContent = `Upload failed: ${error.message}`;
    $("serverUploadStats").textContent = "Upload paused. Retry will resume from saved chunks.";
    $("serverUploadButton").disabled = false;
    transferInProgress = Math.max(0, transferInProgress - 1);
  }
}
function serverUploadDirectory() {
  const selectedFiles = [...$("serverDirectoryInput").files];
  if (!selectedFiles.length) {
    $("serverDirectoryMessage").textContent = "Choose a directory containing files.";
    return;
  }

  const form = new FormData();
  selectedFiles.forEach((file) => {
    form.append("files", file);
    form.append("relative_paths", file.webkitRelativePath || file.name);
  });
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/admin/directory");
  xhr.upload.onprogress = (event) => {
    if (event.lengthComputable) {
      $("serverProgressBar").style.width = `${(event.loaded / event.total) * 100}%`;
    }
  };
  xhr.onload = () => {
    if (xhr.status >= 200 && xhr.status < 300) {
      const result = JSON.parse(xhr.responseText);
      $("serverDirectoryMessage").textContent =
        `${result.name} is ready (${formatBytes(result.size)}).`;
      $("serverDirectoryInput").value = "";
      refreshServerFiles();
    } else {
      $("serverDirectoryMessage").textContent = `Compression failed: ${xhr.responseText}`;
    }
  };
  xhr.onerror = () => $("serverDirectoryMessage").textContent = "Network error during directory upload.";
  $("serverDirectoryMessage").textContent = "Compressing directory…";
  $("serverProgressBar").style.width = "0";
  xhr.send(form);
}
function clearSession(message) {
  stopHeartbeat();
  sessionToken = "";
  sessionStorage.removeItem("wifiShareSession");
  $("transferPanel").classList.add("hidden");
  $("clientPanel").classList.remove("hidden");
  $("pairMessage").textContent = message;
  history.replaceState(null, "", window.location.pathname);
}
async function sendHeartbeat() {
  if (!sessionToken) return;
  try {
    const response = await fetch("/api/heartbeat", {
      method: "POST",
      headers: authHeaders()
    });
    if (!response.ok) {
      clearSession("The session was ended by the server.");
      await loadStatus();
    }
  } catch {
    $("serverState").textContent = "Connection unavailable";
  }
}
function startHeartbeat() {
  stopHeartbeat();
  if (sessionToken) heartbeatTimer = setInterval(sendHeartbeat, heartbeatIntervalMs);
}
function stopHeartbeat() {
  if (heartbeatTimer !== null) {
    clearInterval(heartbeatTimer);
    heartbeatTimer = null;
  }
}
async function disconnect() {
  try {
    await fetch("/api/disconnect", { method: "POST", headers: authHeaders() });
  } finally {
    clearSession("Disconnected.");
  }
  await loadStatus();
}
async function serverDisconnect() {
  $("serverDisconnectButton").disabled = true;
  try {
    const response = await fetch("/api/admin/disconnect", { method: "POST" });
    if (!response.ok) throw new Error("Unable to stop the client session");
    $("serverUploadMessage").textContent = "Client session stopped. A new pairing code and QR are ready.";
    await loadStatus();
  } catch (error) {
    $("serverUploadMessage").textContent = error.message;
  } finally {
    $("serverDisconnectButton").disabled = false;
  }
}
$("pairButton").addEventListener("click", pair);
$("uploadButton").addEventListener("click", uploadFile);
$("serverUploadButton").addEventListener("click", serverUploadFile);
$("serverDirectoryButton").addEventListener("click", serverUploadDirectory);
$("refreshButton").addEventListener("click", refreshFiles);
$("serverRefreshButton").addEventListener("click", refreshServerFiles);
$("selectAll").addEventListener("change", () => selectAllFiles(false));
$("serverSelectAll").addEventListener("change", () => selectAllFiles(true));
$("downloadSelected").addEventListener("click", () => downloadSelectedFiles(false));
$("serverDownloadSelected").addEventListener("click", () => downloadSelectedFiles(true));
$("deleteSelected").addEventListener("click", () => deleteFile([...selectedFiles]));
$("serverDeleteSelected").addEventListener("click", () => deleteFile([...selectedServerFiles], true));
$("disconnectButton").addEventListener("click", disconnect);
$("serverDisconnectButton").addEventListener("click", serverDisconnect);
$("copyToken").addEventListener("click", async () => {
  await navigator.clipboard.writeText($("pairingToken").textContent);
  $("copyToken").textContent = "Copied";
});
async function initialize() {
  await loadStatus();
  if (sessionToken) {
    const response = await fetch("/api/files", { headers: authHeaders() });
    if (response.ok) {
      $("clientPanel").classList.add("hidden");
      $("transferPanel").classList.remove("hidden");
      await refreshFiles();
      startHeartbeat();
    } else {
      sessionToken = "";
      sessionStorage.removeItem("wifiShareSession");
    }
  } else if (!isAdmin) {
    const pairingToken = new URLSearchParams(window.location.search).get("token");
    if (pairingToken) {
      $("pairToken").value = pairingToken.toUpperCase();
      await pair();
    }
  }
}
initialize();

setInterval(loadStatus, 10000);
window.addEventListener("pagehide", () => {
  if (!sessionToken) return;
  fetch("/api/disconnect", {
    method: "POST",
    headers: authHeaders(),
    keepalive: true
  }).catch(() => {});
});
