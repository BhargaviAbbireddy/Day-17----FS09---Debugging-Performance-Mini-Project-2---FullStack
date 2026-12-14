import { useEffect, useMemo, useState } from "react";
import {
  addTicketComment,
  createTicket,
  fetchSimilarForTicket,
  fetchTickets,
  searchSimilarKnowledgeBase,
  updateTicketStatus,
} from "./api";
import type { SimilarSearchResponse, Ticket, TicketPriority, TicketStatus } from "./types";

const CATEGORIES = [
  "all",
  "VPN & Network",
  "Auth & SSO",
  "Laptop & Hardware",
  "Database & API",
  "Email & Collaboration",
  "Billing & Licensing",
  "CI/CD & Docker",
];

function formatPercent(score: number): string {
  return `${(score * 100).toFixed(1)}%`;
}

export function App() {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Create Ticket Form State
  const [showNewForm, setShowNewForm] = useState<boolean>(false);
  const [newTitle, setNewTitle] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [newCategory, setNewCategory] = useState("VPN & Network");
  const [newPriority, setNewPriority] = useState<TicketPriority>("high");

  // Comment & Resolution Form State
  const [commentText, setCommentText] = useState("");
  const [resolutionText, setResolutionText] = useState("");

  // Mini-Project 2: AI Knowledge-Base Search State
  const [kbQuery, setKbQuery] = useState("");
  const [kbResult, setKbResult] = useState<SimilarSearchResponse | null>(null);
  const [kbLoading, setKbLoading] = useState<boolean>(false);
  const [kbError, setKbError] = useState<string | null>(null);

  async function loadTickets(keepSelected = true) {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchTickets(statusFilter, categoryFilter);
      setTickets(data);
      if (data.length > 0) {
        if (!keepSelected || !data.some((t) => t.id === selectedId)) {
          const openFirst = data.find((t) => t.status === "open" || t.status === "in_progress");
          setSelectedId((openFirst ?? data[0]).id);
        }
      } else {
        setSelectedId(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tickets");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadTickets(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter, categoryFilter]);

  const selectedTicket = useMemo(
    () => tickets.find((t) => t.id === selectedId) ?? null,
    [tickets, selectedId]
  );

  async function handleCreateTicket(e: React.FormEvent) {
    e.preventDefault();
    if (newTitle.trim().length < 3 || newDescription.trim().length < 5) {
      setError("Please enter a valid title and description.");
      return;
    }
    try {
      const created = await createTicket({
        title: newTitle.trim(),
        description: newDescription.trim(),
        category: newCategory,
        priority: newPriority,
        requester_name: "kiran.reddy",
      });
      setNewTitle("");
      setNewDescription("");
      setShowNewForm(false);
      await loadTickets(false);
      setSelectedId(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create ticket");
    }
  }

  async function handleStatusChange(nextStatus: TicketStatus) {
    if (!selectedTicket) return;
    try {
      const updated = await updateTicketStatus(
        selectedTicket.id,
        nextStatus,
        nextStatus === "resolved" ? resolutionText : undefined
      );
      setTickets((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
      if (nextStatus === "resolved") setResolutionText("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update status");
    }
  }

  async function handleAddComment(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedTicket || !commentText.trim()) return;
    try {
      await addTicketComment(selectedTicket.id, "support.agent", commentText.trim());
      setCommentText("");
      await loadTickets(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add comment");
    }
  }

  async function handleSuggestForSelected() {
    if (!selectedTicket) return;
    setKbLoading(true);
    setKbError(null);
    try {
      const res = await fetchSimilarForTicket(selectedTicket.id, 3);
      setKbResult(res);
      setKbQuery(`${selectedTicket.title}`);
    } catch (err) {
      setKbError(err instanceof Error ? err.message : "Similarity lookup failed");
    } finally {
      setKbLoading(false);
    }
  }

  async function handleKnowledgeBaseSearch(e: React.FormEvent) {
    e.preventDefault();
    const cleaned = kbQuery.trim();
    if (cleaned.length < 2) {
      setKbError("Enter at least 2 characters to search resolved tickets.");
      return;
    }
    setKbLoading(true);
    setKbError(null);
    try {
      const res = await searchSimilarKnowledgeBase(cleaned, selectedTicket?.id, 3);
      setKbResult(res);
    } catch (err) {
      setKbError(err instanceof Error ? err.message : "Knowledge-base search failed");
    } finally {
      setKbLoading(false);
    }
  }

  const openCount = tickets.filter((t) => t.status === "open" || t.status === "in_progress").length;
  const resolvedCount = tickets.filter((t) => t.status === "resolved" || t.status === "closed").length;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div>
          <span className="eyebrow">FS09 • Day 17 Mini-Project 2</span>
          <h1>SupportDesk AI — Knowledge-Base &amp; Ticket Triage</h1>
        </div>
        <div className="topbar-stats">
          <div className="stat-pill">
            <span className="stat-label">Active Queue</span>
            <strong>{openCount}</strong>
          </div>
          <div className="stat-pill">
            <span className="stat-label">Resolved KB</span>
            <strong>{resolvedCount}</strong>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowNewForm((v) => !v)}
          >
            {showNewForm ? "Close Form" : "+ New Ticket"}
          </button>
        </div>
      </header>

      {error && (
        <div role="alert" className="banner banner-error">
          <span>{error}</span>
          <button type="button" className="btn-link" onClick={() => setError(null)}>
            Dismiss
          </button>
        </div>
      )}

      {showNewForm && (
        <form className="card create-form" onSubmit={handleCreateTicket}>
          <h2>Submit Support Ticket</h2>
          <div className="form-grid">
            <label>
              Title
              <input
                type="text"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="e.g., Corporate VPN handshake fails after cert update"
                required
              />
            </label>
            <label>
              Category
              <select value={newCategory} onChange={(e) => setNewCategory(e.target.value)}>
                {CATEGORIES.filter((c) => c !== "all").map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Priority
              <select
                value={newPriority}
                onChange={(e) => setNewPriority(e.target.value as TicketPriority)}
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </label>
          </div>
          <label>
            Description
            <textarea
              rows={3}
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              placeholder="Describe symptoms, error codes, and impact..."
              required
            />
          </label>
          <div className="form-actions">
            <button type="submit" className="btn btn-primary">
              Create Ticket
            </button>
          </div>
        </form>
      )}

      <main className="workspace-grid">
        <section className="card queue-panel" aria-label="Ticket Queue">
          <div className="panel-header">
            <h2>Ticket Queue ({tickets.length})</h2>
            <div className="filters">
              <select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="all">All statuses</option>
                <option value="open">Open</option>
                <option value="in_progress">In Progress</option>
                <option value="resolved">Resolved</option>
                <option value="closed">Closed</option>
              </select>
              <select
                aria-label="Filter by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c === "all" ? "All categories" : c}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {loading ? (
            <p className="muted">Loading tickets...</p>
          ) : (
            <ul className="ticket-list">
              {tickets.map((ticket) => (
                <li key={ticket.id}>
                  <button
                    type="button"
                    className={`ticket-row ${ticket.id === selectedId ? "active" : ""}`}
                    onClick={() => {
                      setSelectedId(ticket.id);
                      setKbResult(null);
                      setKbError(null);
                    }}
                  >
                    <div className="ticket-row-top">
                      <span className="ticket-id">#{ticket.id}</span>
                      <span className={`badge status-${ticket.status}`}>
                        {ticket.status.replace("_", " ")}
                      </span>
                      <span className={`badge prio-${ticket.priority}`}>{ticket.priority}</span>
                    </div>
                    <div className="ticket-row-title">{ticket.title}</div>
                    <div className="ticket-row-meta">
                      <span>{ticket.category}</span>
                      <span>{ticket.comment_count} comments</span>
                    </div>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="detail-column">
          {selectedTicket ? (
            <div className="card detail-panel">
              <div className="detail-header">
                <div>
                  <span className="ticket-id">Ticket #{selectedTicket.id}</span>
                  <h2>{selectedTicket.title}</h2>
                  <p className="muted">
                    Category: <strong>{selectedTicket.category}</strong> • Requester:{" "}
                    <strong>{selectedTicket.requester_name}</strong>
                  </p>
                </div>
                <span className={`badge status-${selectedTicket.status}`}>
                  {selectedTicket.status.replace("_", " ")}
                </span>
              </div>

              <p className="description-box">{selectedTicket.description}</p>

              {selectedTicket.resolution && (
                <div className="resolution-box">
                  <strong>Verified Resolution</strong>
                  <p>{selectedTicket.resolution}</p>
                </div>
              )}

              <div className="status-actions">
                {selectedTicket.status === "open" && (
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => void handleStatusChange("in_progress")}
                  >
                    Move to In Progress
                  </button>
                )}
                {(selectedTicket.status === "open" || selectedTicket.status === "in_progress") && (
                  <div className="resolve-bar">
                    <input
                      type="text"
                      value={resolutionText}
                      onChange={(e) => setResolutionText(e.target.value)}
                      placeholder="Enter resolution notes to mark resolved..."
                    />
                    <button
                      type="button"
                      className="btn btn-success"
                      onClick={() => void handleStatusChange("resolved")}
                    >
                      Mark Resolved
                    </button>
                  </div>
                )}
              </div>

              <div className="comments-section">
                <h3>Comments ({selectedTicket.comments.length})</h3>
                <ul className="comments-list">
                  {selectedTicket.comments.map((c) => (
                    <li key={c.id} className="comment-item">
                      <strong>{c.author}</strong>
                      <p>{c.body}</p>
                    </li>
                  ))}
                </ul>
                <form className="inline-form" onSubmit={handleAddComment}>
                  <input
                    type="text"
                    value={commentText}
                    onChange={(e) => setCommentText(e.target.value)}
                    placeholder="Add agent triage note..."
                  />
                  <button type="submit" className="btn btn-secondary">
                    Post Note
                  </button>
                </form>
              </div>
            </div>
          ) : (
            <div className="card">
              <p className="muted">Select a ticket to inspect details and AI KB matches.</p>
            </div>
          )}

          <section className="card ai-panel" aria-label="AI Knowledge-Base Search">
            <div className="ai-header">
              <div>
                <span className="eyebrow">AI Knowledge-Base Search (Embeddings)</span>
                <h2>Suggest Similar Resolved Tickets</h2>
              </div>
              {selectedTicket && (
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => void handleSuggestForSelected()}
                  disabled={kbLoading}
                >
                  {kbLoading ? "Searching..." : "Suggest Similar for Selected Ticket"}
                </button>
              )}
            </div>

            <form className="inline-form kb-search-form" onSubmit={handleKnowledgeBaseSearch}>
              <input
                type="text"
                aria-label="Knowledge base search query"
                value={kbQuery}
                onChange={(e) => setKbQuery(e.target.value)}
                placeholder="Describe an issue (e.g., VPN handshake cert expired or slow N+1 endpoint)..."
              />
              <button type="submit" className="btn btn-secondary" disabled={kbLoading}>
                Search KB
              </button>
            </form>

            {kbError && (
              <div role="alert" className="banner banner-error">
                <span>{kbError}</span>
              </div>
            )}

            {kbResult && (
              <div className="kb-results">
                <div className="kb-meta">
                  <span>
                    Indexed KB Tickets: <strong>{kbResult.indexed_count}</strong>
                  </span>
                  <span>
                    Provider: <code>{kbResult.embedding_provider}</code>
                  </span>
                  <span className="latency-chip">
                    Query Latency: <strong>{kbResult.latency_ms} ms</strong>
                  </span>
                </div>

                <div className="suggestion-grid">
                  {kbResult.suggestions.map((item, idx) => (
                    <article key={item.ticket_id} className="suggestion-card">
                      <div className="suggestion-top">
                        <span className="rank-badge">Top #{idx + 1}</span>
                        <span className="category-chip">{item.category}</span>
                        <span className="score-badge">
                          {formatPercent(item.similarity_score)} match
                        </span>
                      </div>
                      <h3>
                        #{item.ticket_id} — {item.title}
                      </h3>
                      <div className="score-bar-track" aria-hidden="true">
                        <div
                          className="score-bar-fill"
                          style={{ width: `${Math.round(item.similarity_score * 100)}%` }}
                        />
                      </div>
                      <p className="suggestion-resolution">
                        <strong>Resolution:</strong> {item.resolution}
                      </p>
                    </article>
                  ))}
                </div>
              </div>
            )}
          </section>
        </section>
      </main>
    </div>
  );
}
export default App;
