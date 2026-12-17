import { apiClient } from "./client";
import type {
  AnalyticsSummary,
  HandoverTicket,
  LeadDetail,
  LeadSummary,
  MeetingRecord,
  RuntimeSettings,
  SalesRep,
} from "../types";

export const api = {
  health: () => apiClient.get<{ status: string; database: string }>("/health").then((r) => r.data),
  runtimeSettings: () => apiClient.get<RuntimeSettings>("/api/v1/settings/runtime").then((r) => r.data),
  analyticsSummary: () => apiClient.get<AnalyticsSummary>("/analytics/summary").then((r) => r.data),

  leads: (params?: Record<string, string | number>) =>
    apiClient.get<LeadSummary[]>("/leads", { params }).then((r) => r.data),
  lead: (id: number) => apiClient.get<LeadDetail>(`/leads/${id}`).then((r) => r.data),
  leadScore: (id: number) => apiClient.get(`/api/v1/leads/${id}/score`).then((r) => r.data),
  leadScoreHistory: (id: number) => apiClient.get(`/api/v1/leads/${id}/score-history`).then((r) => r.data),
  rescoreLead: (id: number) => apiClient.post(`/api/v1/leads/${id}/rescore`).then((r) => r.data),

  submitWebsite: (payload: Record<string, unknown>) =>
    apiClient.post("/webhooks/website", payload).then((r) => r.data),
  submitInstagram: (payload: Record<string, unknown>) =>
    apiClient.post("/webhooks/instagram", payload).then((r) => r.data),
  submitWhatsApp: (payload: Record<string, unknown>) =>
    apiClient.post("/webhooks/whatsapp", payload).then((r) => r.data),
  n8nStatus: () => apiClient.get("/api/v1/integrations/n8n/status").then((r) => r.data),
  n8nExecutions: () => apiClient.get("/api/v1/integrations/n8n/executions").then((r) => r.data),
  n8nSubmit: (source: "website" | "instagram", payload: Record<string, unknown>) =>
    apiClient.post(`/api/v1/integrations/n8n/${source}`, payload, { timeout: 250000 }).then((r) => r.data),

  workflowStatus: (wfId: string) => apiClient.get(`/api/v1/workflows/${wfId}`).then((r) => r.data),
  workflowHistory: (wfId: string) => apiClient.get(`/api/v1/workflows/${wfId}/history`).then((r) => r.data),

  reviews: (params?: Record<string, string>) => apiClient.get("/reviews", { params }).then((r) => r.data),
  errors: (params?: Record<string, string | boolean>) => apiClient.get("/errors", { params }).then((r) => r.data),

  handovers: (params?: Record<string, string | number>) =>
    apiClient.get<HandoverTicket[]>("/api/v1/handovers", { params }).then((r) => r.data),
  claimHandover: (id: number, repId: number, expectedVersion: number) =>
    apiClient.post(`/api/v1/handovers/${id}/claim`, { representative_id: repId, reason: "Claimed from UI", expected_version: expectedVersion }).then((r) => r.data),
  acceptHandover: (id: number, expectedVersion: number) =>
    apiClient.post(`/api/v1/handovers/${id}/accept`, { expected_version: expectedVersion, note: "Accepted" }).then((r) => r.data),
  reviewHandover: (id: number, body: Record<string, unknown>) =>
    apiClient.post(`/api/v1/handovers/${id}/review`, body).then((r) => r.data),
  takeoverHandover: (id: number, expectedVersion: number) =>
    apiClient.post(`/api/v1/handovers/${id}/takeover`, { expected_version: expectedVersion, note: "Manual takeover" }).then((r) => r.data),
  resumeHandover: (id: number, expectedVersion: number) =>
    apiClient.post(`/api/v1/handovers/${id}/resume`, { expected_version: expectedVersion, note: "Resumed from UI" }).then((r) => r.data),
  closeHandover: (id: number, expectedVersion: number) =>
    apiClient.post(`/api/v1/handovers/${id}/close`, { expected_version: expectedVersion, note: "Closed from UI" }).then((r) => r.data),

  representatives: () => apiClient.get<SalesRep[]>("/api/v1/representatives").then((r) => r.data),
  handoverAnalytics: () => apiClient.get("/api/v1/analytics/handovers").then((r) => r.data),
  repAnalytics: () => apiClient.get("/api/v1/analytics/representatives").then((r) => r.data),
  feedbackSummary: () => apiClient.get("/api/v1/feedback/summary").then((r) => r.data),
  scoringStats: () => apiClient.get("/api/v1/scoring/statistics").then((r) => r.data),

  meetings: () => apiClient.get<MeetingRecord[]>("/api/v1/meetings").then((r) => r.data),
  availability: () => apiClient.get("/api/v1/meetings/availability").then((r) => r.data),
  requestMeeting: (body: Record<string, unknown>) => apiClient.post("/api/v1/meetings/request", body).then((r) => r.data),
  confirmMeeting: (id: number) => apiClient.post(`/api/v1/meetings/${id}/confirm`).then((r) => r.data),
  cancelMeeting: (id: number, reason: string) => apiClient.post(`/api/v1/meetings/${id}/cancel`, { reason }).then((r) => r.data),

  leadConversations: (leadId: number) => apiClient.get(`/api/v1/leads/${leadId}/conversations`).then((r) => r.data),
  conversationMessages: (convId: number) => apiClient.get(`/api/v1/conversations/${convId}/messages`).then((r) => r.data),
  replyConversation: (convId: number, text: string, channel = "website") =>
    apiClient.post(`/api/v1/conversations/${convId}/reply`, { text, channel }).then((r) => r.data),

  guardrailEvents: () => apiClient.get("/api/v1/guardrails/events").then((r) => r.data),
  guardrailStats: () => apiClient.get("/api/v1/guardrails/statistics").then((r) => r.data),
  reliabilityStatus: () => apiClient.get("/api/v1/reliability/status").then((r) => r.data),

  evalSummary: () => apiClient.get("/api/v1/evaluation/summary").then((r) => r.data),
  evalRuns: () => apiClient.get("/api/v1/evaluation/runs").then((r) => r.data),
};
