import type { SimilarSearchResponse, Ticket, TicketPriority, TicketStatus } from "./types";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000";

async function parseJsonOrThrow<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") {
        message = body.detail;
      } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        message = body.detail[0].msg;
      }
    } catch {
      // keep fallback status message
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export async function fetchTickets(status?: string, category?: string): Promise<Ticket[]> {
  const params = new URLSearchParams();
  if (status && status !== "all") params.set("status", status);
  if (category && category !== "all") params.set("category", category);
  const qs = params.toString();
  const res = await fetch(`${API_BASE}/tickets${qs ? `?${qs}` : ""}`);
  return parseJsonOrThrow<Ticket[]>(res);
}

export async function createTicket(payload: {
  title: string;
  description: string;
  category: string;
  priority: TicketPriority;
  requester_name: string;
}): Promise<Ticket> {
  const res = await fetch(`${API_BASE}/tickets`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return parseJsonOrThrow<Ticket>(res);
}

export async function updateTicketStatus(
  ticketId: number,
  status: TicketStatus,
  resolution?: string
): Promise<Ticket> {
  const res = await fetch(`${API_BASE}/tickets/${ticketId}/status`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status, resolution: resolution || null }),
  });
  return parseJsonOrThrow<Ticket>(res);
}

export async function addTicketComment(
  ticketId: number,
  author: string,
  body: string
): Promise<void> {
  const res = await fetch(`${API_BASE}/tickets/${ticketId}/comments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ author, body }),
  });
  await parseJsonOrThrow(res);
}

export async function fetchSimilarForTicket(
  ticketId: number,
  topK = 3
): Promise<SimilarSearchResponse> {
  const res = await fetch(`${API_BASE}/tickets/${ticketId}/similar?top_k=${topK}`);
  return parseJsonOrThrow<SimilarSearchResponse>(res);
}

export async function searchSimilarKnowledgeBase(
  query: string,
  ticketId?: number,
  topK = 3
): Promise<SimilarSearchResponse> {
  const res = await fetch(`${API_BASE}/ai/similar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, ticket_id: ticketId ?? null, top_k: topK }),
  });
  return parseJsonOrThrow<SimilarSearchResponse>(res);
}
