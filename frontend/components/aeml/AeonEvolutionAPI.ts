import { authedFetch } from "../../lib/api";
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "";

async function api(path: string, init?: RequestInit) {
  const headers: Record<string, string> = { ...(init?.headers as Record<string, string>) };
  const res = await authedFetch(`${API_BASE}${path}`, { ...init, headers, credentials: "include" });
  if (!res.ok) throw new Error(`API error: ${res.status} ${res.statusText}`);
  return res.json();
}

export interface EvolutionStatus {
  aeon_id: string;
  evolution_score: number;
  parameters: Record<string, number>;
  export_status: "locked" | "available" | "exported" | "imported";
  below_threshold_params: string[];
  timestamp: number;
}

export interface CertificateData {
  certificate_id: string;
  aeon_id: string;
  evolution_score: number;
  integrity_hash: string;
  digital_signature: string;
  status: string;
}

export interface ExportData {
  export_id: string;
  aeon_id: string;
  version: number;
  filename: string;
  evolution_score: number;
  size_bytes: number;
  integrity_hash: string;
  created_at: number;
  status: string;
  manifest?: any;
  certificate?: any;
  parameters?: any;
}

export interface VaultEntry {
  export_id: string;
  aeon_id: string;
  filename: string;
  version: number;
  evolution_score: number;
  size_bytes: number;
  created_at: number;
  status: string;
  certificate_status: string;
  tags: string[];
  password_protected: boolean;
}

export interface AuditEntry {
  entry_id: string;
  event_type: string;
  user: string;
  aeon_id: string;
  export_id: string;
  timestamp: number;
  details: any;
}

export interface HistoryEntry {
  version: number;
  timestamp: number;
  evolution_score: number;
  score_change: number;
  cognitive_growth: string;
  size_bytes: number;
}

export interface FullStatus {
  evolution: EvolutionStatus;
  certificate: { public_key: string; certificates_count: number; active_certs: number };
  vault: { total_exports: number; active_exports: number; total_size_mb: number; unique_aeons: number };
  exports_count: number;
  exports: ExportData[];
  history: HistoryEntry[];
}

export const AeonEvolutionAPI = {
  getFullStatus: (): Promise<FullStatus> => api("/api/v1/dcf/aeml/status"),

  getEvolutionStatus: (): Promise<EvolutionStatus> => api("/api/v1/dcf/aeml/evolution/status"),

  generateCertificate: (): Promise<{ certificate: CertificateData }> =>
    api("/api/v1/dcf/aeml/evolution/certificate"),

  createExport: (aeonId?: string): Promise<{ success: boolean; export: ExportData }> =>
    api("/api/v1/dcf/aeml/export/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(aeonId ? { aeon_id: aeonId } : {}),
    }),

  listExports: (): Promise<{ exports: ExportData[]; total: number }> =>
    api("/api/v1/dcf/aeml/export/list"),

  readExport: (exportId: string): Promise<{ export: ExportData }> =>
    api(`/api/v1/dcf/aeml/export/read?export_id=${exportId}`),

  downloadExport: (exportId: string): string =>
    `${API_BASE}/api/v1/dcf/aeml/export/download?export_id=${exportId}`,

  deleteExport: (exportId: string): Promise<{ success: boolean }> =>
    api(`/api/v1/dcf/aeml/export/delete?export_id=${exportId}`, { method: "DELETE" }),

  verifyExport: (exportId: string): Promise<{ valid: boolean; message: string }> =>
    api(`/api/v1/dcf/aeml/export/verify?export_id=${exportId}`, { method: "POST" }),

  duplicateExport: (exportId: string): Promise<{ success: boolean; export: ExportData }> =>
    api(`/api/v1/dcf/aeml/export/duplicate?export_id=${exportId}`, { method: "POST" }),

  getExportHistory: (): Promise<{ history: HistoryEntry[] }> =>
    api("/api/v1/dcf/aeml/export/history"),

  validateImport: (file: File): Promise<any> => {
    const formData = new FormData();
    formData.append("file", file);
    return authedFetch(`${API_BASE}/api/v1/dcf/aeml/import/validate`, {
      method: "POST", body: formData, credentials: "include",
    }).then(r => r.json());
  },

  importAeon: (file: File): Promise<any> => {
    const formData = new FormData();
    formData.append("file", file);
    return authedFetch(`${API_BASE}/api/v1/dcf/aeml/import/load`, {
      method: "POST", body: formData, credentials: "include",
    }).then(r => r.json());
  },

  updateParameters: (params: Record<string, number>): Promise<any> =>
    api("/api/v1/dcf/aeml/parameters/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(params),
    }),

  getVault: (): Promise<{ entries: VaultEntry[]; stats: any }> =>
    api("/api/v1/dcf/aeml/vault"),

  getAuditLog: (limit = 50): Promise<{ entries: AuditEntry[] }> =>
    api(`/api/v1/dcf/aeml/audit?limit=${limit}`),
};
