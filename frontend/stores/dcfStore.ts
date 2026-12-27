import { create } from "zustand";
import * as dcfService from "../services/dcfService";
import { visibleInterval } from "../lib/polling";

interface DCFStore {
  status: dcfService.DCFStatusDTO | null;
  peers: dcfService.PeerDTO[];
  onlinePeers: dcfService.PeerDTO[];
  trust: dcfService.TrustDTO[];
  artifacts: dcfService.ArtifactDTO[];
  history: Record<string, unknown>[];
  statistics: dcfService.DCFStatsDTO | null;
  config: Record<string, unknown> | null;
  loading: Record<string, boolean>;
  refreshInterval: ReturnType<typeof setInterval> | null;

  fetchStatus: () => Promise<void>;
  fetchPeers: () => Promise<void>;
  fetchOnlinePeers: () => Promise<void>;
  fetchTrust: () => Promise<void>;
  fetchArtifacts: (status?: string) => Promise<void>;
  fetchHistory: () => Promise<void>;
  fetchStatistics: () => Promise<void>;
  fetchConfig: () => Promise<void>;

  connectPeer: (hostname: string, port?: number) => Promise<Record<string, unknown>>;
  disconnectPeer: (aeonId: string) => Promise<Record<string, unknown>>;
  syncPeers: (peerIds?: string[]) => Promise<Record<string, unknown>>;
  updateConfig: (updates: Record<string, unknown>) => Promise<Record<string, unknown>>;
  setProfile: (profile: string) => Promise<Record<string, unknown>>;

  startPolling: (intervalMs?: number) => void;
  stopPolling: () => void;
  refreshAll: () => Promise<void>;
}

export const useDCFStore = create<DCFStore>((set, get) => ({
  status: null,
  peers: [],
  onlinePeers: [],
  trust: [],
  artifacts: [],
  history: [],
  statistics: null,
  config: null,
  loading: {},
  refreshInterval: null,

  fetchStatus: async () => {
    try {
      const status = await dcfService.getStatus();
      set({ status });
    } catch { /* ignore */ }
  },

  fetchPeers: async () => {
    try {
      const res = await dcfService.getPeers();
      set({ peers: res?.peers ?? [] });
    } catch { /* ignore */ }
  },

  fetchOnlinePeers: async () => {
    try {
      const res = await dcfService.getPeers("online");
      set({ onlinePeers: res?.peers ?? [] });
    } catch { /* ignore */ }
  },

  fetchTrust: async () => {
    try {
      const res = await dcfService.getTrust();
      set({ trust: res?.trust ?? [] });
    } catch { /* ignore */ }
  },

  fetchArtifacts: async (status?: string) => {
    try {
      const res = await dcfService.getArtifacts(status);
      set({ artifacts: res?.artifacts ?? [] });
    } catch { /* ignore */ }
  },

  fetchHistory: async () => {
    try {
      const res = await dcfService.getHistory();
      set({ history: res?.events ?? [] });
    } catch { /* ignore */ }
  },

  fetchStatistics: async () => {
    try {
      const statistics = await dcfService.getStatistics();
      set({ statistics });
    } catch { /* ignore */ }
  },

  fetchConfig: async () => {
    try {
      const config = await dcfService.getConfig();
      set({ config });
    } catch { /* ignore */ }
  },

  connectPeer: async (hostname, port) => {
    set(s => ({ loading: { ...s.loading, connect: true } }));
    try {
      const result = await dcfService.connectPeer(hostname, port);
      await get().fetchPeers();
      return result;
    } catch (e) {
      return { success: false, error: String(e) };
    } finally {
      set(s => ({ loading: { ...s.loading, connect: false } }));
    }
  },

  disconnectPeer: async (aeonId) => {
    try {
      const result = await dcfService.disconnectPeer(aeonId);
      await get().fetchPeers();
      return result;
    } catch (e) {
      return { success: false, error: String(e) };
    }
  },

  syncPeers: async (peerIds) => {
    set(s => ({ loading: { ...s.loading, sync: true } }));
    try {
      const result = await dcfService.syncPeers(peerIds);
      await get().fetchArtifacts();
      return result;
    } finally {
      set(s => ({ loading: { ...s.loading, sync: false } }));
    }
  },

  updateConfig: async (updates) => {
    const result = await dcfService.updateConfig(updates);
    await get().fetchConfig();
    return result;
  },

  setProfile: async (profile) => {
    const result = await dcfService.setProfile(profile);
    await get().fetchConfig();
    return result;
  },

  startPolling: (intervalMs = 5000) => {
    get().stopPolling();
    const refreshAll = get().refreshAll;
    refreshAll();
    const id = visibleInterval(refreshAll, intervalMs);
    set({ refreshInterval: id });
  },

  stopPolling: () => {
    const { refreshInterval } = get();
    if (refreshInterval) {
      clearInterval(refreshInterval);
      set({ refreshInterval: null });
    }
  },

  refreshAll: async () => {
    await Promise.all([
      get().fetchStatus(),
      get().fetchPeers(),
      get().fetchOnlinePeers(),
      get().fetchTrust(),
      get().fetchStatistics(),
    ]);
  },
}));
