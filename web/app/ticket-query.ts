import type { statusLabels, priorityLabels } from "./ticket-labels";

export type Status = keyof typeof statusLabels;
export type PriorityFilter = keyof typeof priorityLabels | "awaiting_triage";
export type CountFilter = "total" | Status | "overdue" | PriorityFilter;

export const sortLabels = {
  updated_desc: "Updated: newest first",
  updated_asc: "Updated: oldest first",
  title_asc: "Title: A to Z",
  title_desc: "Title: Z to A",
  priority_desc: "Priority: high to low",
  priority_asc: "Priority: low to high",
  status_asc: "Status: open to closed",
  status_desc: "Status: closed to open",
} as const;
export type TicketSort = keyof typeof sortLabels;
export const defaultSort: TicketSort = "updated_desc";

export type TicketQuery = {
  search: string;
  status: Status | "";
  priority: PriorityFilter | "";
  teamId: string;
  categoryId: string;
  requesterId: string;
  assigneeId: string;
  updatedFrom: string;
  updatedTo: string;
  overdueOnly: boolean;
  sort: TicketSort;
  page: number;
};

function uuid(value: string | null): string {
  return value && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
    ? value.toLowerCase() : "";
}

function calendarDate(value: string | null): string {
  if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value < "0001-01-01") return "";
  const parsed = new Date(value + "T00:00:00Z");
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value ? value : "";
}

export function readTicketQuery(params: URLSearchParams): TicketQuery {
  const rawSearch = (params.get("q") ?? "").replace(/\0/g, "").trim();
  const status = params.get("status");
  const priority = params.get("priority");
  const sort = params.get("sort");
  const assignee = params.get("assignee_id");
  let updatedFrom = calendarDate(params.get("updated_from"));
  let updatedTo = calendarDate(params.get("updated_to"));
  if (updatedTo === "9999-12-31") updatedTo = "";
  if (updatedFrom && updatedTo && updatedFrom > updatedTo) {
    updatedFrom = "";
    updatedTo = "";
  }
  const rawPage = params.get("page") ?? "";
  const page = /^\d+$/.test(rawPage) ? Number(rawPage) : 1;
  return {
    search: Array.from(rawSearch).slice(0, 120).join("").trim(),
    status: status === "open" || status === "in_progress" || status === "closed" ? status : "",
    priority: priority === "low" || priority === "normal" || priority === "high" || priority === "awaiting_triage" ? priority : "",
    teamId: uuid(params.get("team_id")),
    categoryId: uuid(params.get("category_id")),
    requesterId: uuid(params.get("requester_id")),
    assigneeId: assignee === "unassigned" ? assignee : uuid(assignee),
    updatedFrom,
    updatedTo,
    overdueOnly: params.get("overdue_only") === "true",
    sort: sort && Object.hasOwn(sortLabels, sort) ? sort as TicketSort : defaultSort,
    page: Number.isInteger(page) && page >= 1 && page <= 2_147_483_647 ? page : 1,
  };
}

// Overview counts describe the whole queue. Opening one deliberately replaces
// all search/filter inputs and pagination while retaining the chosen sort.
export function operationalCountQuery(filter: CountFilter, sort: TicketSort): TicketQuery {
  const state = readTicketQuery(new URLSearchParams());
  return {
    ...state, sort,
    status: filter === "open" || filter === "in_progress" || filter === "closed" ? filter : "",
    priority: filter === "low" || filter === "normal" || filter === "high" || filter === "awaiting_triage" ? filter : "",
    overdueOnly: filter === "overdue",
  };
}

// Shared grid/export filters. No token or other account credentials can be
// serialized by this function: only explicitly named queue fields are used.
export function ticketFilters(state: TicketQuery): URLSearchParams {
  const query = new URLSearchParams();
  query.set("sort", state.sort);
  if (state.search) query.set("q", state.search);
  if (state.status) query.set("status", state.status);
  if (state.priority) query.set("priority", state.priority);
  if (state.teamId) query.set("team_id", state.teamId);
  if (state.categoryId) query.set("category_id", state.categoryId);
  if (state.requesterId) query.set("requester_id", state.requesterId);
  if (state.assigneeId) query.set("assignee_id", state.assigneeId);
  if (state.updatedFrom) query.set("updated_from", state.updatedFrom);
  if (state.updatedTo) query.set("updated_to", state.updatedTo);
  if (state.overdueOnly) query.set("overdue_only", "true");
  return query;
}

export function ticketQueryString(state: TicketQuery): string {
  const params = ticketFilters(state);
  if (state.sort === defaultSort) params.delete("sort");
  if (state.page > 1) params.set("page", String(state.page));
  return params.toString();
}

export function queuePath(pathname: string, state: TicketQuery): string {
  const query = ticketQueryString(state);
  return pathname + (query ? "?" + query : "");
}

export function lastTicketPage(total: number, pageSize: number): number {
  return Math.max(1, Math.ceil(total / pageSize));
}
