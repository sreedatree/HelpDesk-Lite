import assert from "node:assert/strict";
import test from "node:test";
import { readTicketQuery, ticketFilters, ticketQueryString, queuePath, lastTicketPage, operationalCountQuery } from "../app/ticket-query.ts";

const parse = (query = "") => readTicketQuery(new URLSearchParams(query));
const team = "00000000-0000-4000-8000-000000000001";
const category = "00000000-0000-4000-8000-000000000002";
const requester = "00000000-0000-4000-8000-000000000003";
const assignee = "00000000-0000-4000-8000-000000000004";

test("all applied search settings and page survive the URL round trip", () => {
  const params = new URLSearchParams({
    q: "Printer & Wi-Fi + 50%_done", status: "open", priority: "awaiting_triage",
    team_id: team, category_id: category, requester_id: requester, assignee_id: assignee,
    updated_from: "2026-12-21", updated_to: "2026-12-22", overdue_only: "true",
    sort: "priority_desc", page: "3",
  });
  const state = readTicketQuery(params);
  assert.deepEqual(state, {
    search: "Printer & Wi-Fi + 50%_done", status: "open", priority: "awaiting_triage",
    teamId: team, categoryId: category, requesterId: requester, assigneeId: assignee,
    updatedFrom: "2026-12-21", updatedTo: "2026-12-22", overdueOnly: true,
    sort: "priority_desc", page: 3,
  });
  assert.deepEqual(parse(ticketQueryString(state)), state);
  const api = ticketFilters(state);
  assert.equal(api.get("q"), state.search);
  assert.equal(api.get("sort"), state.sort);
  assert.equal(api.get("page"), null);
});

test("default/reset queue produces a clean URL, preserving no account credentials", () => {
  const state = parse("token=secret&access_token=secret&authorization=secret&utm_source=chatgpt.com");
  assert.equal(ticketQueryString(state), "");
  assert.equal(queuePath("/", state), "/");
  assert.deepEqual(state, parse());
  assert.equal(ticketFilters(state).get("sort"), "updated_desc");
  assert.equal(ticketFilters({...state, token: "secret"}).has("token"), false);
});

test("invalid settings fall back without generating API validation errors", () => {
  const state = parse("status=bogus&priority=urgent&sort=constructor&team_id=no&category_id=no&requester_id=no&assignee_id=no&overdue_only=maybe&updated_from=2026-02-30&updated_to=9999-12-31&page=2147483648");
  assert.deepEqual(state, parse());
  assert.equal(ticketQueryString(state), "");
});

test("ISO calendar bounds, open-ended dates, and unassigned filter round-trip", () => {
  assert.equal(parse("updated_from=2028-02-29").updatedFrom, "2028-02-29");
  assert.equal(parse("updated_from=2026-02-29").updatedFrom, "");
  assert.equal(parse("updated_from=0000-01-01").updatedFrom, "");
  assert.equal(parse("updated_to=2026-12-22").updatedTo, "2026-12-22");
  assert.deepEqual(parse("updated_from=2026-12-22&updated_to=2026-12-21"), parse());
  const unassigned = parse("assignee_id=unassigned");
  assert.equal(unassigned.assigneeId, "unassigned");
  assert.equal(ticketQueryString(unassigned), "assignee_id=unassigned");
});

test("malformed pagination resets; stale pages can be clamped to the last available page", () => {
  for (const invalid of ["0", "-1", "2.5", "1e3", "Infinity", "2147483648"]) {
    assert.equal(parse("page=" + invalid).page, 1);
  }
  assert.equal(parse("page=2").page, 2);
  assert.equal(lastTicketPage(0, 25), 1);
  assert.equal(lastTicketPage(25, 25), 1);
  assert.equal(lastTicketPage(26, 25), 2);
});

test("long queries are capped and NUL is removed", () => {
  assert.equal(parse("q=" + "a".repeat(121)).search.length, 120);
  assert.equal(parse("q=ab%00cd").search, "abcd");
  assert.equal(parse("q=%20printer%20").search, "printer");
});

test("operational count cards replace filters with exactly the corresponding queue query", () => {
  const cases = {
    total: "", open: "status=open", in_progress: "status=in_progress", closed: "status=closed",
    overdue: "overdue_only=true", low: "priority=low", normal: "priority=normal",
    high: "priority=high", awaiting_triage: "priority=awaiting_triage",
  };
  for (const [filter, expected] of Object.entries(cases)) {
    const result = operationalCountQuery(filter, "title_asc");
    assert.deepEqual(result, { ...parse(expected), sort: "title_asc" });
    assert.equal(result.page, 1);
    assert.deepEqual(parse(ticketQueryString(result)), result);
  }
});
