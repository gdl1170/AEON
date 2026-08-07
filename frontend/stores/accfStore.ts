import { create } from "zustand";
import { accfService, type ThinkingEventDTO, type TellingEventDTO, type ThinkingStateDTO, type TellingStateDTO, type ExperimentDTO, type ReflectionDTO, type DiscoveryDTO, type NarrativeDTO, type WorkspaceDTO } from "../services/accfService";

interface ACCFStore {
  thinkingEvents: ThinkingEventDTO[];
  tellingEvents: TellingEventDTO[];
  thinkingState: ThinkingStateDTO | null;
  tellingState: TellingStateDTO | null;
  experiments: ExperimentDTO[];
  reflections: ReflectionDTO[];
  discoveries: DiscoveryDTO[];
  narratives: NarrativeDTO[];
  workspaces: WorkspaceDTO[];
  loading: Record<string, boolean>;

  fetchThinkingLive: (params?: { limit?: number; offset?: number; event_type?: string }) => Promise<void>;
  fetchThinkHistory: (params?: { event_type?: string; min_confidence?: number; priority?: string; limit?: number }) => Promise<void>;
  fetchExperiments: () => Promise<void>;
  fetchReflections: () => Promise<void>;
  fetchWorkspaces: () => Promise<void>;
  fetchTellingFeed: (params?: { limit?: number; offset?: number; event_type?: string }) => Promise<void>;
  fetchDiscoveries: () => Promise<void>;
  fetchEvolution: () => Promise<void>;
  fetchStory: () => Promise<void>;
  refreshAll: () => Promise<void>;
}

export const useACCFStore = create<ACCFStore>((set, get) => ({
  thinkingEvents: [],
  tellingEvents: [],
  thinkingState: null,
  tellingState: null,
  experiments: [],
  reflections: [],
  discoveries: [],
  narratives: [],
  workspaces: [],
  loading: {},

  fetchThinkingLive: async (params?) => {
    set((s) => ({ loading: { ...s.loading, thinkingLive: true } }));
    try {
      const data = await accfService.getThinkingLive(params);
      set({ thinkingEvents: data.events });
    } catch { /* ignore */ } finally {
      set((s) => ({ loading: { ...s.loading, thinkingLive: false } }));
    }
  },

  fetchThinkHistory: async (params?) => {
    set((s) => ({ loading: { ...s.loading, thinkHistory: true } }));
    try {
      const data = await accfService.getThinkingHistory(params);
      set({ thinkingEvents: data.events });
    } catch { /* ignore */ } finally {
      set((s) => ({ loading: { ...s.loading, thinkHistory: false } }));
    }
  },

  fetchExperiments: async () => {
    try {
      const data = await accfService.getExperiments();
      set({ experiments: data.experiments });
    } catch { /* ignore */ }
  },

  fetchReflections: async () => {
    try {
      const data = await accfService.getReflections();
      set({ reflections: data.reflections });
    } catch { /* ignore */ }
  },

  fetchWorkspaces: async () => {
    try {
      const data = await accfService.getWorkspaces();
      set({ workspaces: data.workspaces });
    } catch { /* ignore */ }
  },

  fetchTellingFeed: async (params?) => {
    set((s) => ({ loading: { ...s.loading, tellingFeed: true } }));
    try {
      const data = await accfService.getTellingFeed(params);
      set({ tellingEvents: data.events });
    } catch { /* ignore */ } finally {
      set((s) => ({ loading: { ...s.loading, tellingFeed: false } }));
    }
  },

  fetchDiscoveries: async () => {
    try {
      const data = await accfService.getDiscoveries();
      set({ discoveries: data.discoveries });
    } catch { /* ignore */ }
  },

  fetchEvolution: async () => {
    try {
      const data = await accfService.getEvolution();
      set({ tellingState: data as unknown as TellingStateDTO });
    } catch { /* ignore */ }
  },

  fetchStory: async () => {
    try {
      const data = await accfService.getStory();
      set({ narratives: data.narratives });
    } catch { /* ignore */ }
  },

  refreshAll: async () => {
    const { fetchThinkingLive, fetchExperiments, fetchReflections, fetchWorkspaces, fetchTellingFeed, fetchDiscoveries, fetchEvolution, fetchStory } = get();
    await Promise.allSettled([
      fetchThinkingLive(),
      fetchExperiments(),
      fetchReflections(),
      fetchWorkspaces(),
      fetchTellingFeed(),
      fetchDiscoveries(),
      fetchEvolution(),
      fetchStory(),
    ]);
  },
}));
