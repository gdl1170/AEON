import { api } from "../lib/api";

const BASE = "/api/v1/dcf";

export interface PeerDTO {
  aeon_id: string;
  hostname: string;
  ip_address: string;
  port: number;
  version: string;
  protocol_version?: string;
  capabilities: Record<string, number>;
  cognitive_level: number;
  maturity: number;
  status: string;
  first_seen: number;
  last_seen: number;
  latency: number;
  trust_score: number;
  discovery_method: string;
}

export interface ArtifactDTO {
  artifact_id: string;
  artifact_type: string;
  source_id: string;
  target_id: string;
  domain: string;
  data: Record<string, unknown>;
  confidence: number;
  trust_weight: number;
  version: number;
  created_at: number;
  ttl: number;
  signature: string;
  parent_id: string | null;
  correlation_id: string | null;
  metadata: Record<string, unknown>;
}

export interface TrustDTO {
  aeon_id: string;
  trust: number;
}

export interface DCFStatusDTO {
  aeon_id: string;
  enabled: boolean;
  running: boolean;
  peers: {
    total: number;
    online: number;
    offline: number;
    connections: number;
    max_peers: number;
  };
  trust: {
    avg: number;
    min: number;
    max: number;
    count: number;
  };
  metrics: Record<string, unknown>;
  config: Record<string, unknown>;
  uptime: number;
}

export interface DCFStatsDTO {
  network: Record<string, number>;
  exchange: Record<string, number>;
  sync: Record<string, number>;
  metrics: Record<string, unknown>;
  registry: Record<string, unknown>;
}

export async function getStatus(): Promise<DCFStatusDTO> {
  const res = await api(`${BASE}/status`);
  return res.json();
}

export async function getPeers(status?: string): Promise<{ peers: PeerDTO[] }> {
  const params = status ? `?status=${status}` : "";
  const res = await api(`${BASE}/peers${params}`);
  return res.json();
}

export async function connectPeer(hostname: string, port: number = 9100, aeon_id?: string): Promise<Record<string, unknown>> {
  let url = `${BASE}/connect?hostname=${encodeURIComponent(hostname)}&port=${port}`;
  if (aeon_id) url += `&aeon_id=${encodeURIComponent(aeon_id)}`;
  const res = await api(url, { method: "POST" });
  return res.json();
}

export async function disconnectPeer(aeon_id: string): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/disconnect?aeon_id=${encodeURIComponent(aeon_id)}`, { method: "POST" });
  return res.json();
}

export async function shareArtifact(artifact: Record<string, unknown>, targetPeers?: string[]): Promise<Record<string, unknown>> {
  const body = { artifact, target_peers: targetPeers };
  const res = await api(`${BASE}/share`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return res.json();
}

export async function requestKnowledge(peerId: string, artifactTypes?: string[], domain?: string): Promise<Record<string, unknown>> {
  let url = `${BASE}/request?peer_id=${encodeURIComponent(peerId)}`;
  if (artifactTypes?.length) url += `&artifact_types=${artifactTypes.join(",")}`;
  if (domain) url += `&domain=${encodeURIComponent(domain)}`;
  const res = await api(url, { method: "POST" });
  return res.json();
}

export async function getTrust(): Promise<{ trust: TrustDTO[] }> {
  const res = await api(`${BASE}/trust`);
  return res.json();
}

export async function getArtifacts(status?: string): Promise<{ artifacts: ArtifactDTO[] }> {
  const params = status ? `?status=${status}` : "";
  const res = await api(`${BASE}/artifacts${params}`);
  return res.json();
}

export async function getStatistics(): Promise<DCFStatsDTO> {
  const res = await api(`${BASE}/statistics`);
  return res.json();
}

export async function getHistory(): Promise<{ events: Record<string, unknown>[] }> {
  const res = await api(`${BASE}/history`);
  return res.json();
}

export async function syncPeers(peerIds?: string[]): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/sync`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ peer_ids: peerIds }),
  });
  return res.json();
}

export async function discoverPeer(hostname: string, port: number = 9100): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/discovery?hostname=${encodeURIComponent(hostname)}&port=${port}`, { method: "POST" });
  return res.json();
}

export async function getConfig(): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/config`);
  return res.json();
}

export async function updateConfig(updates: Record<string, unknown>): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(updates),
  });
  return res.json();
}

export async function setProfile(profile: string): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/config/profile?profile=${encodeURIComponent(profile)}`, { method: "POST" });
  return res.json();
}

export async function startEngine(): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/start`, { method: "POST" });
  return res.json();
}

export async function stopEngine(): Promise<Record<string, unknown>> {
  const res = await api(`${BASE}/stop`, { method: "POST" });
  return res.json();
}
