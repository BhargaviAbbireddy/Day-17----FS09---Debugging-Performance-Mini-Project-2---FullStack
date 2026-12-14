export type TicketPriority = "low" | "medium" | "high" | "critical";
export type TicketStatus = "open" | "in_progress" | "resolved" | "closed";

export interface CommentItem {
  id: number;
  ticket_id: number;
  author: string;
  body: string;
  created_at: string;
}

export interface Ticket {
  id: number;
  title: string;
  description: string;
  category: string;
  priority: TicketPriority;
  status: TicketStatus;
  requester_name: string;
  resolution: string | null;
  created_at: string;
  updated_at: string;
  comment_count: number;
  comments: CommentItem[];
}

export interface SimilarTicketSuggestion {
  ticket_id: number;
  title: string;
  category: string;
  status: string;
  resolution: string;
  similarity_score: number;
}

export interface SimilarSearchResponse {
  query: string;
  embedding_provider: string;
  indexed_count: number;
  latency_ms: number;
  suggestions: SimilarTicketSuggestion[];
}
