import { api } from "../lib/api";

const BASE = "/api/v1/accf";

export interface ThinkingEventDTO {
  id: string;
  type: string;
  title: string;
  description: string;
  confidence: number;
  priority: string;
  status: string;
  timestamp: number;
  source?: string;
  workspace_id?: string;
  metadata?: Record<string, unknown>;
}

export interface TellingEventDTO {
  id: string;
  type: string;
  title: string;
  description: string;
  narrative_text: string;
  confidence: number;
  priority: string;
  status: string;
  timestamp: number;
  source?: string;
  metrics?: Record<string, unknown>;
}

export interface ThinkingStateDTO {
  active_processes: number;
  total_reflections: number;
  total_hypotheses: number;
  total_experiments: number;
  active_curiosities: number;
  avg_confidence: number;
  cognitive_load: number;
  memory_usage: number;
  reasoning_active: number;
}

export interface TellingStateDTO {
  total_learnings: number;
  total_discoveries: number;
  knowledge_base_size: number;
  relations_count: number;
  evolution_score: number;
  last_narrative: string;
}

export interface ExperimentDTO {
  id: string;
  name: string;
  description: string;
  status: string;
  progress: number;
  hypothesis: string;
  datasets_analyzed: number;
  timestamp: number;
}

export interface ReflectionDTO {
  id: string;
  content: string;
  confidence: number;
  impact: number;
  priority: string;
  timestamp: number;
  resolved: boolean;
}

export interface DiscoveryDTO {
  id: string;
  content: string;
  event_type: string;
  confidence: number;
  source_module: string;
  timestamp: number;
}

export interface WorkspaceDTO {
  id: string;
  name: string;
  description: string;
  active: boolean;
  created_at: number;
}

export interface NarrativeDTO {
  id: string;
  narrative_text: string;
  period_start: number;
  period_end: number;
  events_summarized: number;
  metrics: Record<string, unknown>;
  timestamp: number;
}

const json = (r: Response) => r.json();

export const accfService = {
  getThinkingLive(params?: {
    limit?: number; offset?: number; event_type?: string;
  }): Promise<{ events: ThinkingEventDTO[]; total: number }> {
    const q = new URLSearchParams();
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.offset) q.set("offset", String(params.offset));
    if (params?.event_type) q.set("event_type", params.event_type);
    return api(`${BASE}/thinking/live?${q}`).then(json);
  },

  getThinkingHistory(params?: {
    event_type?: string; min_confidence?: number; priority?: string; status?: string; limit?: number;
  }): Promise<{ events: ThinkingEventDTO[]; total: number }> {
    const q = new URLSearchParams();
    if (params?.event_type) q.set("event_type", params.event_type);
    if (params?.min_confidence) q.set("min_confidence", String(params.min_confidence));
    if (params?.priority) q.set("priority", params.priority);
    if (params?.status) q.set("status", params.status);
    if (params?.limit) q.set("limit", String(params.limit));
    return api(`${BASE}/thinking/history?${q}`).then(json);
  },

  getWorkspaces(): Promise<{ workspaces: WorkspaceDTO[] }> {
    return api(`${BASE}/thinking/workspaces`).then(json);
  },

  getExperiments(): Promise<{ experiments: ExperimentDTO[] }> {
    return api(`${BASE}/thinking/experiments`).then(json);
  },

  getReflections(): Promise<{ reflections: ReflectionDTO[] }> {
    return api(`${BASE}/thinking/reflections`).then(json);
  },

  createThinkingNote(data: {
    event_type: string; title?: string; description?: string;
    confidence?: number; priority?: string; source?: string; workspace_id?: string;
  }): Promise<{ id: string; type: string; title: string; timestamp: number }> {
    return api(`${BASE}/thinking/create-note`, { method: "POST", body: JSON.stringify(data) }).then(json);
  },

  getTellingFeed(params?: {
    limit?: number; offset?: number; event_type?: string;
  }): Promise<{ events: TellingEventDTO[]; total: number }> {
    const q = new URLSearchParams();
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.offset) q.set("offset", String(params.offset));
    if (params?.event_type) q.set("event_type", params.event_type);
    return api(`${BASE}/telling/feed?${q}`).then(json);
  },

  getDiscoveries(): Promise<{ discoveries: DiscoveryDTO[] }> {
    return api(`${BASE}/telling/discoveries`).then(json);
  },

  getEvolution(): Promise<TellingStateDTO> {
    return api(`${BASE}/telling/evolution`).then(json);
  },

  getSecurity(): Promise<{ events: TellingEventDTO[] }> {
    return api(`${BASE}/telling/security`).then(json);
  },

  getStory(): Promise<{ narratives: NarrativeDTO[] }> {
    return api(`${BASE}/telling/story`).then(json);
  },

  searchTelling(query: string, limit?: number): Promise<{ results: unknown[] }> {
    const q = new URLSearchParams({ query });
    if (limit) q.set("limit", String(limit));
    return api(`${BASE}/telling/search?${q}`).then(json);
  },

  publishTelling(data: {
    event_type: string; title?: string; description?: string;
    narrative_text?: string; confidence?: number; priority?: string;
    source?: string; metrics?: Record<string, unknown>;
  }): Promise<{ id: string; type: string; title: string; narrative_text: string; timestamp: number }> {
    return api(`${BASE}/telling/publish`, { method: "POST", body: JSON.stringify(data) }).then(json);
  },

  getAllEvents(params?: {
    domain?: string; limit?: number; offset?: number;
  }): Promise<{ events: (ThinkingEventDTO | TellingEventDTO)[]; total: number }> {
    const q = new URLSearchParams();
    if (params?.domain) q.set("domain", params.domain);
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.offset) q.set("offset", String(params.offset));
    return api(`${BASE}/events?${q}`).then(json);
  },

  getStatistics(): Promise<Record<string, unknown>> {
    return api(`${BASE}/statistics`).then(json);
  },
};
