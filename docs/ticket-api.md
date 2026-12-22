# Ticket API contract

All paths begin with /api/v1. Requests use JSON and an authenticated account. Examples use UUIDs, as specified in the [database design](database.md). The [permission matrix](permissions.md) defines access for each action and ticket state.

## Create a ticket

`POST /tickets` accepts exactly these fields.

```json
{
  "request_id": "c5a36bfe-468f-4933-98f4-95bdaa3502ff",
  "title": "Wi-Fi not working",
  "description": "I cannot connect to the university Wi-Fi.",
  "category_id": "d216d463-ffff-486f-ae39-9fd066021803",
  "impact": "blocked"
}
```

- The form generates one request_id per submission and reuses it when retrying the same payload. The API trims title and description, then enforces lengths of 1–120 and 1–5000. Valid impact values are minor, workaround and blocked.
- Only a Requester can create a ticket. The API derives requester_id from the authenticated account and team_id from the active category. Reject extra fields, including id, requester_id and priority, with 422.
- Return 201 Created with Location pointing to /api/v1/tickets/{id} and the saved ticket. The ticket has a generated ID, Open status, null priority, null assignee_id and version 1.
- Return the original ticket ID with 200 on an identical retry, provided it is still visible. Return 409 if the same requester reuses the key with different input. Compare with the original normalized submission, even if the ticket has since changed. Return 404 if the matched ticket is archived. Use the unique requester and request ID constraint to prevent duplicate inserts under concurrency.

## Read tickets and update priority

| Request | Result |
|---|---|
| GET /tickets?page=1&page_size=25&status=open | Return 200 with items, total, page and page_size. Apply visibility to both rows and total. Pages start at 1. Maximum page size is 100. |
| GET /tickets/{id} | Return 200 with the visible ticket or 404 if it is absent or hidden. |
| PATCH /tickets/{id} with priority and version | An in-scope agent or admin can change priority on a working ticket. Return 200 with the updated ticket and incremented version. |

Return ticket IDs, title, impact, status, priority, category ID, team ID, requester ID, nullable assignee ID, timestamps and version. Include description on creation, updates and details. Use ISO 8601 UTC timestamps.

For example, Jo sends this body to set a ticket to High.

```json
{
  "priority": "high",
  "version": 1
}
```

If another edit already moved the version to 2, return 409. The UI can reload the record and show the new version before Jo tries again. Apply the existing SLA rules when setting priority. Claim, assignment, reopening and linked follow-ups follow their routes in the [web design](design.md).

## Error response

```json
{
  "code": "validation_error",
  "message": "Check the submitted fields.",
  "field_errors": {"requester_id": "This field is set by the server."},
  "request_id": "73a90e14-69dc-4720-bd99-eb7ddc784743"
}
```

The error request_id is a server correlation ID for this HTTP attempt. The creation request_id identifies the submission across retries.

| Status | When to use it |
|---|---|
| 401 | Authentication is missing or invalid |
| 403 | An authenticated actor lacks permission for the action |
| 404 | The ticket is missing or outside the actor's visible scope |
| 409 | A version is stale or a submission key was reused with different input |
| 422 | Fields are invalid, forbidden by the request schema or reference an inactive category |

## First implementation checks

1. Maya sends a valid request. Confirm the saved requester and team come from the account and category.
2. Add Leo's requester_id to Maya's request. Expect 422 and zero new rows.
3. Submit the same payload and key twice as Maya. Expect 201 then 200 with the same ID and one ticket.
4. Leo requests Maya's ticket ID. Expect 404 and confirm it is absent from his list and count.
5. Jo updates an eligible ticket with its current version. Retry with the old version and expect 409 with no second change.
