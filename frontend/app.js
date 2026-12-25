const $ = (id) => document.getElementById(id);
let sessionToken = sessionStorage.getItem("wifiShareSession") || "";
let isAdmin = false;
let heartbeatTimer = null;
let heartbeatIntervalMs = 5000;
let selectedFiles = new Set();
let selectedServerFiles = new Set();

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
async function loadStatus() {
  try {
    const response = await fetch("/api/status");
    const status = await response.json();
    heartbeatIntervalMs = status.heartbeat_interval * 1000;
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
  const path = admin ? "/api/admin/download" : "/api/download";
  const response = await fetch(`${path}/${encodeURIComponent(file.id)}`, {
    headers: admin ? {} : authHeaders()
  });
  if (!response.ok) { alert("Download failed"); return; }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url; a.download = file.name; a.click();
  URL.revokeObjectURL(url);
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
  const response = await fetch(admin ? "/api/admin/download" : "/api/download", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...(admin ? {} : authHeaders()) },
    body: JSON.stringify({ file_ids: [...selection] })
  });
  if (!response.ok) { alert("Download failed"); return; }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `wifi-share-${selection.size}-files.zip`;
  a.click();
  URL.revokeObjectURL(url);
}
function uploadFile() {
  const selectedFiles = [...$("fileInput").files];
  if (!selectedFiles.length) { $("uploadMessage").textContent = "Choose at least one file first."; return; }
  const form = new FormData();
  selectedFiles.forEach((file) => form.append("files", file));
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/upload");
  xhr.setRequestHeader("Authorization", `Bearer ${sessionToken}`);
  xhr.upload.onprogress = (event) => {
    if (event.lengthComputable) $("progressBar").style.width = `${(event.loaded / event.total) * 100}%`;
  };
  xhr.onload = async () => {
    if (xhr.status >= 200 && xhr.status < 300) {
      const count = JSON.parse(xhr.responseText).files.length;
      $("uploadMessage").textContent = `${count} file${count === 1 ? "" : "s"} uploaded.`;
      $("fileInput").value = "";
      await refreshFiles();
      if (isAdmin) await refreshServerFiles();
    } else {
      $("uploadMessage").textContent = `Upload failed: ${xhr.responseText}`;
    }
  };
  xhr.onerror = () => $("uploadMessage").textContent = "Network error during upload.";
  $("uploadMessage").textContent = "Uploading…";
  xhr.send(form);
}
function serverUploadFile() {
  const selectedFiles = [...$("serverFileInput").files];
  if (!selectedFiles.length) {
    $("serverUploadMessage").textContent = "Choose at least one file first.";
    return;
  }

  const form = new FormData();
  selectedFiles.forEach((file) => form.append("files", file));
  const xhr = new XMLHttpRequest();
  xhr.open("POST", "/api/admin/upload");
  xhr.upload.onprogress = (event) => {
    if (event.lengthComputable) {
      $("serverProgressBar").style.width = `${(event.loaded / event.total) * 100}%`;
    }
  };
  xhr.onload = () => {
    if (xhr.status >= 200 && xhr.status < 300) {
      $("serverUploadMessage").textContent = "File added. The connected client can now download it.";
      $("serverFileInput").value = "";
      refreshServerFiles();
    } else {
      $("serverUploadMessage").textContent = `Upload failed: ${xhr.responseText}`;
    }
  };
  xhr.onerror = () => $("serverUploadMessage").textContent = "Network error during upload.";
  $("serverUploadMessage").textContent = "Adding file…";
  $("serverProgressBar").style.width = "0";
  xhr.send(form);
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
