import { useState, useEffect, useCallback, useRef } from "react";
import { createPortal } from "react-dom";
import { api } from "../lib/api";
import FilePipelineAnimation3D from "./FilePipelineAnimation3D";
import { visibleInterval } from "../lib/polling";
import { TemporarySessionNotice } from "./PersistenceBadge";
import { useLanguage, fmt } from "../contexts/LanguageContext";
import {
  addFileResponse,
  applyRegistryDelta,
  emptyTotals,
  relationsLearned,
  uploadOutcome,
  type UploadPhase,
  type UploadTotals,
} from "../lib/uploadStages";

declare global {
  interface Window {
    showDirectoryPicker?: () => Promise<FileSystemDirectoryHandle>;
  }
}

interface PipelineInfo {
  success?: boolean;
  new_concepts?: number;
  new_relations?: number;
  total_events?: number;
  coherence?: number;
  contradictions?: number;
  deductions?: number;
  concepts_onto_added?: number;
  kg_nodes?: number;
  kg_edges?: number;
  concepts_formed?: number;
}

interface UploadedFile {
  id: string;
  name: string;
  ext: string;
  size: number;
  size_formatted: string;
  chunks: number;
  char_count: number;
  timestamp: number;
  pipeline?: PipelineInfo;
}

const DB_NAME = "aeon-file-uploader";
const STORE_NAME = "handles";
  const LS_KEY = "aeon-selected-dir";
  const LS_PATH_KEY = "aeon-selected-path";
const UPLOAD_STATE_KEY = "aeon-upload-state";

interface PipelineRun {
  totals: UploadTotals;
  phase: UploadPhase;
}

interface SavedUploadState {
  uploading: boolean;
  run: PipelineRun | null;
  uploadProgress: string;
  message: { type: "ok" | "error" | "warn"; text: string } | null;
}

// An upload survives a tab switch (the component unmounts, the request goes on)
// but not a page reload. This module variable tells the two apart.
let uploadInFlight = false;

let registryReads = 0;

async function readRegistry(): Promise<Record<string, unknown> | null> {
  try {
    // The query string defeats the client's short GET cache: both readings must be fresh,
    // also when they fall in the same millisecond.
    registryReads += 1;
    const res = await api(`/api/v1/knowledge/what-i-learned?at=${Date.now()}-${registryReads}`);
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

function saveUploadState(state: SavedUploadState) {
  try {
    sessionStorage.setItem(UPLOAD_STATE_KEY, JSON.stringify(state));
  } catch { /* quota exceeded */ }
}

function loadUploadState(): SavedUploadState | null {
  try {
    const raw = sessionStorage.getItem(UPLOAD_STATE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch { return null; }
}

function clearUploadState() {
  try {
    sessionStorage.removeItem(UPLOAD_STATE_KEY);
  } catch { /* ignore */ }
}

function openDB(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      req.result.createObjectStore(STORE_NAME);
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function saveHandle(handle: FileSystemDirectoryHandle): Promise<void> {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).put(handle, "dirHandle");
    tx.oncomplete = () => { db.close(); resolve(); };
    tx.onerror = () => { db.close(); reject(tx.error); };
  });
}

async function loadHandle(): Promise<FileSystemDirectoryHandle | null> {
  try {
    const db = await openDB();
    return new Promise((resolve) => {
      const tx = db.transaction(STORE_NAME, "readonly");
      const req = tx.objectStore(STORE_NAME).get("dirHandle");
      req.onsuccess = () => { db.close(); resolve(req.result || null); };
      req.onerror = () => { db.close(); resolve(null); };
    });
  } catch {
    return null;
  }
}

async function removeHandle(): Promise<void> {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE_NAME, "readwrite");
    tx.objectStore(STORE_NAME).delete("dirHandle");
    tx.oncomplete = () => { db.close(); resolve(); };
    tx.onerror = () => { db.close(); reject(tx.error); };
  });
}

export default function FileUploader() {
  const { t } = useLanguage();
  const fl = t.files;
  const initialUploadState = useRef(loadUploadState());
  const interruptedByReload = !!initialUploadState.current?.uploading && !uploadInFlight;
  const [files, setFiles] = useState<UploadedFile[]>([]);
  const [uploading, setUploading] = useState(!interruptedByReload && (initialUploadState.current?.uploading ?? false));
  const [dragOver, setDragOver] = useState(false);
  const [message, setMessage] = useState<{ type: "ok" | "error" | "warn"; text: string } | null>(
    interruptedByReload
      ? { type: "warn", text: t.uploadPipeline.interrupted }
      : initialUploadState.current?.message ?? null
  );
  const [uploadProgress, setUploadProgress] = useState(interruptedByReload ? "" : initialUploadState.current?.uploadProgress ?? "");
  const [run, setRun] = useState<PipelineRun | null>(
    interruptedByReload ? null : initialUploadState.current?.run ?? null
  );
  const [selectedDirName, setSelectedDirName] = useState("");
  const [selectedDirPath, setSelectedDirPath] = useState("");
  const [browsingDir, setBrowsingDir] = useState(false);
  const [editingPath, setEditingPath] = useState(false);
  const [pathInput, setPathInput] = useState("");
  const [popupPos, setPopupPos] = useState({ x: 0, y: 0 });
  const [popupFile, setPopupFile] = useState<UploadedFile | null>(null);
  const [pinnedFile, setPinnedFile] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);
  const pathInputRef = useRef<HTMLInputElement>(null);
  const showTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const hideTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const dirHandleRef = useRef<FileSystemDirectoryHandle | null>(null);
  const ownsUploadRef = useRef(false);

  const fetchFiles = useCallback(async () => {
    try {
      const res = await api("/api/v1/files");
      if (res.ok) {
        const data = await res.json();
        setFiles(data.files || []);
      }
    } catch {
      console.error("Failed to fetch files");
    }
  }, []);

  const fetchWorkDir = useCallback(async () => {
    if (dirHandleRef.current) return;
    const savedPath = localStorage.getItem(LS_PATH_KEY);
    if (savedPath) {
      setSelectedDirPath(savedPath);
      const name = savedPath.split('/').pop() || savedPath.split('\\').pop() || savedPath;
      setSelectedDirName(name);
      return;
    }
    try {
      const res = await api("/api/v1/files/work-dir");
      if (res.ok) {
        const data = await res.json();
        if (data.path) {
          setSelectedDirPath(data.path);
          const name = data.path.split('/').pop() || data.path.split('\\').pop() || data.path;
          setSelectedDirName(name);
          localStorage.setItem(LS_KEY, name);
          localStorage.setItem(LS_PATH_KEY, data.path);
        }
      }
    } catch {}
  }, []);

  useEffect(() => {
    const savedName = localStorage.getItem(LS_KEY);
    const savedPath = localStorage.getItem(LS_PATH_KEY);
    loadHandle().then((handle) => {
      if (handle) {
        dirHandleRef.current = handle;
        if (savedName) setSelectedDirName(savedName);
        if (savedPath) setSelectedDirPath(savedPath);
      }
      fetchWorkDir().then(() => {
        if (!handle) {
          const currentName = localStorage.getItem(LS_KEY);
          if (currentName) {
            setSelectedDirName(currentName);
          }
        }
      });
    });
    fetchFiles();
    const id = visibleInterval(fetchFiles, 5000);
    return () => window.clearInterval(id);
  }, [fetchFiles, fetchWorkDir]);

  // Returning to this tab during an upload: the request belongs to the previous
  // mount, which keeps saving its progress; follow it from there.
  useEffect(() => {
    if (!uploading || ownsUploadRef.current) return;
    const id = window.setInterval(() => {
      const saved = loadUploadState();
      if (!saved) return;
      setRun(saved.run);
      setUploadProgress(saved.uploadProgress);
      if (!saved.uploading) {
        setUploading(false);
        setMessage(saved.message);
        fetchFiles();
      }
    }, 1000);
    return () => window.clearInterval(id);
  }, [uploading, fetchFiles]);

  const writeFileToDir = async (file: File, dirHandle: FileSystemDirectoryHandle) => {
    const fileHandle = await dirHandle.getFileHandle(file.name, { create: true });
    const writable = await fileHandle.createWritable();
    await writable.write(file);
    await writable.close();
  };

  const uploadFiles = async (fileList: FileList | File[]) => {
    const arr = Array.from(fileList).filter((f) => f.name);
    if (arr.length === 0) return;

    const u = t.uploadPipeline;
    let totals = emptyTotals();
    let progress = "";
    const errors: string[] = [];

    const publish = (phase: UploadPhase, uploadingNow: boolean, msg: SavedUploadState["message"]) => {
      const nextRun = { totals, phase };
      setRun(nextRun);
      setUploadProgress(progress);
      saveUploadState({ uploading: uploadingNow, run: nextRun, uploadProgress: progress, message: msg });
    };

    clearUploadState();
    uploadInFlight = true;
    ownsUploadRef.current = true;
    setUploading(true);
    setMessage(null);
    publish("uploading", true, null);

    let finalMessage: SavedUploadState["message"] = null;
    try {
      if (dirHandleRef.current) {
        progress = fmt(fl.writing, { dir: selectedDirName });
        publish("uploading", true, null);
        for (const f of arr) {
          try {
            await writeFileToDir(f, dirHandleRef.current);
          } catch (err) {
            const msg = err instanceof Error ? err.message : String(err);
            errors.push(fmt(fl.writeFailed, { name: f.name, msg }));
          }
        }
        if (errors.length > 0) {
          totals = { ...totals, failed: arr.length };
          return;
        }
      }

      const before = await readRegistry();
      const saveParam = dirHandleRef.current ? "?save_to_disk=false" : "";
      // One request per file: only this route reports the semantic channel, and
      // each answer resolves the stages for real.
      for (let index = 0; index < arr.length; index++) {
        const file = arr[index];
        progress = `${index + 1}/${arr.length} · ${file.name}`;
        publish("uploading", true, null);
        const form = new FormData();
        form.append("file", file);
        try {
          const res = await api("/api/v1/files/upload" + saveParam, { method: "POST", body: form });
          if (res.ok) {
            totals = addFileResponse(totals, await res.json());
          } else {
            const err = await res.json().catch(() => ({}));
            totals = { ...totals, failed: totals.failed + 1 };
            errors.push(`${file.name}: ${err.detail || `HTTP ${res.status}`}`);
          }
        } catch {
          totals = { ...totals, failed: totals.failed + 1 };
          errors.push(`${file.name}: ${u.failed}`);
        }
        publish("uploading", true, null);
      }
      totals = applyRegistryDelta(totals, before, await readRegistry());
    } finally {
      const outcome = uploadOutcome(totals);
      const summary =
        outcome === "learned" ? u.learned.replace("{n}", String(relationsLearned(totals)))
        : outcome === "no_relations" ? u.noRelations
        : outcome === "duplicates_only" ? u.duplicatesOnly
        : u.failed;
      const text = errors.length > 0 ? `${summary} ${errors.join(" · ")}` : summary;
      finalMessage = {
        type: outcome === "failed" ? "error" : outcome === "learned" && errors.length === 0 ? "ok" : "warn",
        text,
      };
      progress = "";
      uploadInFlight = false;
      ownsUploadRef.current = false;
      setUploading(false);
      setMessage(finalMessage);
      publish("finished", false, finalMessage);
      fetchFiles();
      if (inputRef.current) inputRef.current.value = "";
      if (folderInputRef.current) folderInputRef.current.value = "";
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer.files.length > 0) {
      uploadFiles(e.dataTransfer.files);
    }
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      uploadFiles(e.target.files);
    }
  };

  const deleteFile = async (id: string) => {
    try {
      await api(`/api/v1/files/${id}`, { method: "DELETE" });
      fetchFiles();
    } catch {
      console.error("Delete failed");
    }
  };

  const handleSelectWorkDir = async () => {
    if (!window.showDirectoryPicker) {
      setEditingPath(true);
      return;
    }
    try {
      setBrowsingDir(true);
      const handle = await window.showDirectoryPicker();
      const perm = await (handle as any).requestPermission({ mode: "readwrite" });
      if (perm !== "granted") {
        setMessage({ type: "error", text: fl.writeDenied });
        setBrowsingDir(false);
        return;
      }
      await saveHandle(handle);
      localStorage.setItem(LS_KEY, handle.name);
      localStorage.setItem(LS_PATH_KEY, handle.name);
      dirHandleRef.current = handle;
      setSelectedDirName(handle.name);
      setSelectedDirPath(handle.name);
      setMessage({ type: "ok", text: fmt(fl.workdirSetHandle, { name: handle.name }) });
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'name' in err && (err as DOMException).name === 'AbortError') {
        return;
      }
      setMessage({ type: "error", text: fl.pickFailed });
    } finally {
      setBrowsingDir(false);
    }
  };

  const handleSetPath = async () => {
    if (!pathInput.trim()) return;
    try {
      const res = await api("/api/v1/files/work-dir", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: pathInput.trim() }),
      });
      if (res.ok) {
        const data = await res.json();
        setSelectedDirPath(data.path);
        const name = data.path.split('/').pop() || data.path.split('\\').pop() || data.path;
        setSelectedDirName(name);
        localStorage.setItem(LS_KEY, name);
        localStorage.setItem(LS_PATH_KEY, data.path);
        setEditingPath(false);
        setPathInput("");
        setMessage({ type: "ok", text: fmt(fl.workdirSet, { path: data.path }) });
      } else {
        const err = await res.json();
        setMessage({ type: "error", text: err.detail || fl.setFailed });
      }
    } catch {
      setMessage({ type: "error", text: fl.setFailed });
    }
  };

  const handleUnlinkDir = async () => {
    dirHandleRef.current = null;
    setSelectedDirName("");
    setSelectedDirPath("");
    localStorage.removeItem(LS_KEY);
    localStorage.removeItem(LS_PATH_KEY);
    await removeHandle();
    try {
      const res = await api("/api/v1/files/work-dir", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: "" }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setMessage({ type: "error", text: err.detail || fl.unlinkFailed });
        return;
      }
    } catch {
      setMessage({ type: "error", text: fl.unlinkFailed });
      return;
    }
    setMessage({ type: "ok", text: fl.unlinked });
  };

  const showPopupAt = (e: React.MouseEvent, f: UploadedFile, immediate: boolean) => {
    if (showTimerRef.current) clearTimeout(showTimerRef.current);
    if (hideTimerRef.current) clearTimeout(hideTimerRef.current);
    const target = (e.currentTarget as HTMLElement);
    const rect = target.getBoundingClientRect();
    let x = rect.left;
    let y = rect.bottom + 4;
    if (y + 300 > window.innerHeight) {
      y = rect.top - 300 - 4;
    }
    if (x + 320 > window.innerWidth) {
      x = Math.max(4, window.innerWidth - 324);
    }
    if (x < 4) x = 4;
    if (immediate) {
      setPopupPos({ x, y });
      setPopupFile(f);
    } else {
      showTimerRef.current = setTimeout(() => {
        setPopupPos({ x, y });
        setPopupFile(f);
      }, 120);
    }
  };

  const handleMouseEnter = (e: React.MouseEvent, f: UploadedFile) => {
    if (pinnedFile === f.id) return;
    showPopupAt(e, f, false);
  };

  const handleMouseLeave = () => {
    if (pinnedFile === popupFile?.id) return;
    if (showTimerRef.current) clearTimeout(showTimerRef.current);
    if (hideTimerRef.current) clearTimeout(hideTimerRef.current);
    hideTimerRef.current = setTimeout(() => {
      if (pinnedFile !== popupFile?.id) {
        setPopupFile(null);
      }
    }, 80);
  };

  const handleRowClick = (e: React.MouseEvent, f: UploadedFile) => {
    if (pinnedFile === f.id) {
      setPinnedFile(null);
      setPopupFile(null);
    } else {
      setPinnedFile(f.id);
      showPopupAt(e, f, true);
    }
  };

  const handlePopupMouseEnter = () => {
    if (hideTimerRef.current) clearTimeout(hideTimerRef.current);
  };

  const handlePopupMouseLeave = () => {
    if (pinnedFile === popupFile?.id) return;
    hideTimerRef.current = setTimeout(() => {
      setPopupFile(null);
    }, 80);
  };

  const getFileIcon = (ext: string) => {
    return ext === ".pdf" ? "📄" : ext === ".md" ? "📝" : ext === ".py" || ext === ".js" || ext === ".ts" ? "💻" : ext === ".json" ? "📋" : ext === ".csv" ? "📊" : "📎";
  };

  return (
    <div className="p-4 sm:p-6 space-y-6 h-full overflow-y-auto scrollbar-thin">
      <TemporarySessionNotice />
      {/* Sticky workdir header bar */}
      <div className="sticky top-0 z-10 glass rounded-xl px-4 py-3 border border-white/5 flex items-center gap-3">
        <div className="flex items-center gap-2 shrink-0">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="text-primary shrink-0">
            <path d="M3 7v10a2 2 0 002 2h14a2 2 0 002-2V9a2 2 0 00-2-2h-6l-2-2H5a2 2 0 00-2 2z" />
          </svg>
          <span className="text-xs font-semibold text-gray-300 uppercase tracking-wider">{fl.workdir}</span>
        </div>

        <div className="flex-1 min-w-0">
          {editingPath ? (
            <div className="flex items-center gap-2">
              <input ref={pathInputRef} type="text" value={pathInput}
                onChange={e => setPathInput(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') handleSetPath(); if (e.key === 'Escape') { setEditingPath(false); setPathInput(''); } }}
                placeholder={fl.pathPlaceholder}
                className="flex-1 bg-white/10 border border-white/20 rounded px-2 py-1 text-xs font-mono text-white placeholder-gray-500 focus:outline-none focus:border-primary/50" autoFocus />
              <button onClick={handleSetPath}
                className="px-2 py-1 rounded text-2xs bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 transition-colors">{fl.set}</button>
              <button onClick={() => { setEditingPath(false); setPathInput(''); }}
                className="px-2 py-1 rounded text-2xs text-gray-500 hover:text-white transition-colors">{fl.cancel}</button>
            </div>
          ) : selectedDirName || selectedDirPath ? (
            <div className="flex items-center gap-2 min-w-0">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#22c55e" strokeWidth="3" className="shrink-0">
                <path d="M20 6L9 17l-5-5" />
              </svg>
              <span className="text-xs font-mono text-green-400 truncate" title={selectedDirPath || selectedDirName}>
                {selectedDirPath || selectedDirName}
              </span>
            </div>
          ) : (
            <span className="text-xs text-gray-500 italic">{fl.workdirNotSet}</span>
          )}
        </div>

        <div className="flex items-center gap-1 shrink-0">
          {!editingPath && (
            <>
              <button onClick={handleSelectWorkDir} disabled={browsingDir}
                className="px-3 py-1.5 rounded-lg text-2xs font-medium bg-primary/20 text-primary border border-primary/30 hover:bg-primary/30 disabled:opacity-50 transition-colors">
                {browsingDir ? fl.opening : selectedDirName ? fl.change : fl.browse}
              </button>
              <button onClick={() => { setEditingPath(true); setPathInput(selectedDirPath || selectedDirName || ''); setTimeout(() => pathInputRef.current?.focus(), 50); }}
                className="px-3 py-1.5 rounded-lg text-2xs font-medium bg-white/10 text-gray-300 border border-white/10 hover:bg-white/15 transition-colors"
                title={fl.setPathTitle}>
                {fl.path}
              </button>
              {(selectedDirName || selectedDirPath) && (
                <button onClick={handleUnlinkDir}
                  className="px-2 py-1.5 rounded-lg text-2xs text-gray-500 hover:text-red-400 border border-transparent hover:border-red-400/30 transition-colors"
                  title={fl.unlinkTitle} aria-label={fl.unlinkTitle}>
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M18 6L6 18M6 6l12 12" />
                  </svg>
                </button>
              )}
            </>
          )}
        </div>
      </div>

      <h2 className="text-lg font-semibold tracking-tight text-white">{fl.title}</h2>
      <p className="text-xs text-gray-500">
        {fl.desc}
      </p>

      {message && (
        <div className={`rounded-xl p-3 text-xs ${
          message.type === "ok" ? "bg-green-400/10 border border-green-400/20 text-green-400" :
          message.type === "warn" ? "bg-yellow-400/10 border border-yellow-400/20 text-yellow-400" :
          "bg-red-400/10 border border-red-400/20 text-red-400"
        }`}>
          {message.text}
        </div>
      )}

      <div
        onDrop={handleDrop}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        className={`border-2 border-dashed rounded-xl p-12 text-center transition-colors ${
          dragOver
            ? "border-primary bg-primary/5"
            : "border-white/10 hover:border-primary/30 hover:bg-white/[0.02]"
        }`}
      >
        <div className="text-3xl mb-2 opacity-40">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="mx-auto text-primary">
            <path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4M17 8l-5-5-5 5M12 3v12" />
          </svg>
        </div>
        <p className="text-sm text-gray-400">
          {dragOver ? fl.dropHere : fl.dropDefault}
        </p>

        <div className="flex items-center justify-center gap-3 mt-3">
          <button
            onClick={() => inputRef.current?.click()}
            className="px-4 py-2 bg-primary/20 border border-primary/30 rounded-lg text-primary text-sm font-medium hover:bg-primary/30 transition-colors"
          >
            {fl.selectFiles}
          </button>
          <input
            ref={inputRef}
            type="file"
            multiple
            onChange={handleFileSelect}
            className="hidden"
          />
          <button
            onClick={() => folderInputRef.current?.click()}
            className="px-4 py-2 bg-white/5 border border-white/10 rounded-lg text-gray-300 text-sm font-medium hover:bg-white/10 transition-colors"
          >
            {fl.selectFolder}
          </button>
          <input
            ref={folderInputRef}
            type="file"
            {...{webkitdirectory: ""} as any}
            onChange={handleFileSelect}
            className="hidden"
          />
        </div>

        <p className="text-2xs text-gray-600 mt-2">
          {fl.footnote}
        </p>
      </div>

      {run && (
        <FilePipelineAnimation3D
          totals={run.totals}
          phase={run.phase}
          onClose={() => {
            setRun(null);
            clearUploadState();
          }}
        />
      )}

      {uploadProgress && (
        <div className="text-xs text-gray-400 text-center">{uploadProgress}</div>
      )}

      <div className="glass rounded-xl overflow-hidden">
        <div className="px-4 py-3 border-b border-white/5 flex items-center justify-between">
          <h3 className="text-sm font-semibold">{fmt(fl.uploadedFiles, { count: files.length })}</h3>
          {files.length > 0 && (
            <span className="text-2xs text-gray-600">{fl.hoverHint}</span>
          )}
        </div>
        {files.length > 0 ? (
          <div className="divide-y divide-white/5 max-h-64 overflow-y-auto scrollbar-thin">
            {files.map((f) => {
              const p = f.pipeline;
              const hasPipeline = p && Object.keys(p).length > 0;
              const isPinned = pinnedFile === f.id;
              return (
              <div
                key={f.id}
                className={`flex items-center justify-between px-4 py-3 group relative cursor-pointer transition-colors ${
                  isPinned ? "bg-primary/5" : "hover:bg-white/[0.02]"
                }`}
                onMouseEnter={(e) => handleMouseEnter(e, f)}
                onMouseLeave={handleMouseLeave}
                onClick={(e) => handleRowClick(e, f)}
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span className="text-lg shrink-0 relative">
                    {hasPipeline && p?.success === false && (
                      <span className="absolute -top-1 -right-1 w-2 h-2 bg-red-500 rounded-full" />
                    )}
                    {getFileIcon(f.ext)}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm text-gray-200 truncate flex items-center gap-1.5">
                      {f.name}
                      {isPinned && (
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor" stroke="none" className="shrink-0 text-primary">
                          <path d="M16 12H8m0 0l4-4m-4 4l4 4" />
                        </svg>
                      )}
                    </p>
                    <p className="text-2xs text-gray-500">
                      {f.size_formatted} · {f.chunks} {f.chunks !== 1 ? fl.chunks : fl.chunk} · {f.char_count.toLocaleString()} {fl.chars}
                    </p>
                  </div>
                </div>
                <button
                  onClick={(e) => { e.stopPropagation(); deleteFile(f.id); }}
                  className="text-red-400 opacity-0 group-hover:opacity-100 transition-opacity text-xs shrink-0 ml-2"
                >
                  {fl.delete}
                </button>
              </div>
              );
            })}
          </div>
        ) : (
          <div className="p-8 text-center text-gray-500 text-sm">{fl.empty}</div>
        )}
      </div>
      {popupFile && createPortal(
        <div
          className="fixed z-[9999] w-[320px] rounded-xl border border-primary/30 bg-gray-900 shadow-2xl shadow-black/60 overflow-hidden"
          style={{ left: popupPos.x, top: popupPos.y }}
          onMouseEnter={handlePopupMouseEnter}
          onMouseLeave={handlePopupMouseLeave}
        >
          <div className="px-4 py-3 border-b border-white/10 bg-primary/5 flex items-center justify-between">
            <div className="flex items-center gap-2 min-w-0">
              <span className="text-xl shrink-0">{getFileIcon(popupFile.ext)}</span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold text-gray-100 truncate">{popupFile.name}</p>
                <p className="text-2xs text-gray-400">{popupFile.ext.toUpperCase()} · {popupFile.size_formatted}</p>
              </div>
              {popupFile.pipeline && Object.keys(popupFile.pipeline).length > 0 && (
                <span className={`text-2xs font-semibold px-2 py-0.5 rounded-full shrink-0 ${
                  popupFile.pipeline.success ? "bg-green-500/20 text-green-400 border border-green-500/30" : "bg-red-500/20 text-red-400 border border-red-500/30"
                }`}>
                  {popupFile.pipeline.success ? fl.completed : fl.failedBadge}
                </span>
              )}
            </div>
            {pinnedFile === popupFile.id && (
              <button
                onClick={() => { setPinnedFile(null); setPopupFile(null); }}
                className="text-gray-400 hover:text-white ml-2 shrink-0"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M18 6L6 18M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>
          <div className="px-4 py-3 space-y-3 text-xs bg-gray-900">
            <div className="grid grid-cols-2 gap-x-4 gap-y-1.5">
              <div className="text-gray-500">{fl.chunksLabel}</div>
              <div className="text-gray-100 text-right font-mono">{popupFile.chunks}</div>
              <div className="text-gray-500">{fl.characters}</div>
              <div className="text-gray-100 text-right font-mono">{popupFile.char_count.toLocaleString()}</div>
              <div className="text-gray-500">{fl.created}</div>
              <div className="text-gray-100 text-right font-mono">{new Date(popupFile.timestamp * 1000).toLocaleString()}</div>
            </div>

            {popupFile.pipeline && Object.keys(popupFile.pipeline).length > 0 && (
              <>
                <div className="border-t border-white/10 pt-3">
                  <p className="text-2xs font-semibold uppercase tracking-wider text-gray-400 mb-2.5">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="inline mr-1 -mt-0.5">
                      <path d="M12 2L2 7l10 5 10-5-10-5z" />
                      <path d="M2 17l10 5 10-5" />
                      <path d="M2 12l10 5 10-5" />
                    </svg>
                    {fl.pipeline}
                  </p>

                  <div className="grid grid-cols-4 gap-1.5 mb-2.5">
                    <div className="bg-indigo-500/10 rounded-lg p-2 text-center border border-indigo-500/20">
                      <p className="text-xs font-bold text-indigo-300">{popupFile.pipeline.new_concepts ?? 0}</p>
                      <p className="text-2xs text-gray-500 mt-0.5">{fl.concepts}</p>
                    </div>
                    <div className="bg-cyan-500/10 rounded-lg p-2 text-center border border-cyan-500/20">
                      <p className="text-xs font-bold text-cyan-300">{popupFile.pipeline.new_relations ?? 0}</p>
                      <p className="text-2xs text-gray-500 mt-0.5">{fl.relations}</p>
                    </div>
                    <div className="bg-amber-500/10 rounded-lg p-2 text-center border border-amber-500/20">
                      <p className="text-xs font-bold text-amber-300">{popupFile.pipeline.total_events ?? 0}</p>
                      <p className="text-2xs text-gray-500 mt-0.5">{fl.events}</p>
                    </div>
                    <div className="bg-violet-500/10 rounded-lg p-2 text-center border border-violet-500/20">
                      <p className="text-xs font-bold text-violet-300">{popupFile.pipeline.deductions ?? 0}</p>
                      <p className="text-2xs text-gray-500 mt-0.5">{fl.deductions}</p>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <div>
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-2xs text-gray-500">{fl.coherence}</span>
                        <span className="text-2xs font-mono text-gray-300">
                          {popupFile.pipeline.coherence != null ? (popupFile.pipeline.coherence * 100).toFixed(0) + "%" : "—"}
                        </span>
                      </div>
                      <div className="w-full h-1.5 bg-white/5 rounded-full overflow-hidden">
                        <div
                          className="h-full rounded-full transition-all"
                          style={{
                            width: (popupFile.pipeline.coherence != null ? popupFile.pipeline.coherence * 100 : 0) + "%",
                            background: popupFile.pipeline.coherence != null
                              ? popupFile.pipeline.coherence > 0.7
                                ? "linear-gradient(90deg, #22c55e, #16a34a)"
                                : popupFile.pipeline.coherence > 0.4
                                  ? "linear-gradient(90deg, #eab308, #ca8a04)"
                                  : "linear-gradient(90deg, #ef4444, #dc2626)"
                              : "transparent"
                          }}
                        />
                      </div>
                    </div>

                    {popupFile.pipeline.contradictions != null && popupFile.pipeline.contradictions > 0 && (
                      <div className="flex items-center gap-1.5 bg-red-500/10 border border-red-500/20 rounded-lg px-2 py-1.5">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="#ef4444" strokeWidth="2">
                          <circle cx="12" cy="12" r="10" />
                          <path d="M12 8v4M12 16h.01" />
                        </svg>
                        <span className="text-2xs text-red-400">{fmt(popupFile.pipeline.contradictions !== 1 ? fl.contradictionMany : fl.contradictionOne, { n: popupFile.pipeline.contradictions })}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="border-t border-white/10 pt-3">
                  <p className="text-2xs font-semibold uppercase tracking-wider text-gray-400 mb-2.5">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="inline mr-1 -mt-0.5">
                      <circle cx="12" cy="12" r="3" />
                      <path d="M12 2v4M12 18v4M2 12h4M18 12h4" />
                    </svg>
                    {fl.knowledgeGraph}
                  </p>

                  <div className="flex items-center gap-3 mb-2.5">
                    <div className="flex-1 bg-emerald-500/10 rounded-lg p-2 border border-emerald-500/20 text-center">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#34d399" strokeWidth="2" className="mx-auto mb-0.5">
                        <circle cx="12" cy="12" r="10" />
                        <path d="M12 8v8M8 12h8" />
                      </svg>
                      <p className="text-xs font-bold text-emerald-300">{popupFile.pipeline.kg_nodes ?? 0}</p>
                      <p className="text-2xs text-gray-500">{fl.nodes}</p>
                    </div>
                    <div className="flex-1 bg-sky-500/10 rounded-lg p-2 border border-sky-500/20 text-center">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#38bdf8" strokeWidth="2" className="mx-auto mb-0.5">
                        <path d="M5 12h14" />
                        <path d="M12 5l7 7-7 7" />
                      </svg>
                      <p className="text-xs font-bold text-sky-300">{popupFile.pipeline.kg_edges ?? 0}</p>
                      <p className="text-2xs text-gray-500">{fl.edges}</p>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div className="flex items-center gap-1.5 bg-white/[0.03] rounded px-2 py-1">
                      <svg width="10" height="10" viewBox="0 0 24 24" fill="#a78bfa" stroke="none">
                        <circle cx="12" cy="12" r="6" />
                      </svg>
                      <span className="text-2xs text-gray-400">{fl.formed}</span>
                      <span className="text-2xs font-mono text-gray-200">{popupFile.pipeline.concepts_formed ?? 0}</span>
                    </div>
                    <div className="flex items-center gap-1.5 bg-white/[0.03] rounded px-2 py-1">
                      <svg width="10" height="10" viewBox="0 0 24 24" fill="#f472b6" stroke="none">
                        <rect x="6" y="6" width="12" height="12" rx="2" />
                      </svg>
                      <span className="text-2xs text-gray-400">{fl.ontology}</span>
                      <span className="text-2xs font-mono text-gray-200">{popupFile.pipeline.concepts_onto_added ?? 0}</span>
                    </div>
                  </div>
                </div>
              </>
            )}

            {(!popupFile.pipeline || Object.keys(popupFile.pipeline).length === 0) && (
              <div className="text-gray-500 italic text-2xs">{fl.noPipeline}</div>
            )}
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
