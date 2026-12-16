# Web wireframes

Screen layouts for the first web release. Match actions to the [permission matrix](permissions.md) and ticket data to the [API contract](ticket-api.md). Proposed page URLs are shown below.

## 1. Sign in · /sign-in

Center a panel with the product name, **Continue with Microsoft** and a short note about school accounts. Place a labeled test account picker below it in local simulation.

- During sign-in, disable the button and show progress.
- If access is denied, offer an account switch and explain how to contact campus IT.
- After successful sign-in, return to the requested page if permitted. Otherwise open Tickets.

## 2. Tickets · /tickets

| Area | Desktop | Phone |
|---|---|---|
| Header | Sidebar toggle, global search, notifications, account menu | Menu button, search button, notifications, account menu |
| Page heading | Tickets and New ticket for requesters | Tickets and New ticket |
| Summary | Open, In progress and Closed cards | Three compact count buttons |
| Filters | Status, priority, team and date range, with Clear filters | Filters opens a drawer. Active filters remain visible. |
| Results | Sortable grid with ID, title, status, impact, priority, team and updated date | Stacked cards with title, status, priority and update time |
| Footer | Result count, pagination and Excel export | Result count, Previous, Next and Excel export |

Keep filters in the URL. When search or filters change, return to page one. If the list is empty, show **Clear filters** when filters are active. For a requester with zero tickets and no filters, offer **New ticket**. A failed load shows **Retry** without clearing the filters.

## 3. New ticket · /tickets/new

Place a single form below the page heading. Order the fields as Title, Category, Impact and Description. Put Submit and Cancel below. The impact question has three labeled choices with none selected by default.

On submit, disable the button while the API responds. Show field errors in place and preserve the draft. After success, open the ticket and announce its ID, Open status and routing team. If the connection drops, keep the draft and reuse its submission ID on retry.

## 4. Ticket details · /tickets/{id}

| Area | Contents |
|---|---|
| Header | Back to results, ticket ID, title and status |
| Summary | Reported impact, priority or Awaiting triage, team and assignee |
| Actions | Permission-dependent Claim, Assign, Start work, Change priority, Resolve and close, Reopen or Create linked follow-up |
| Conversation | Description, evidence, public replies and resolution history. Staff see clearly labeled internal notes and a separate note composer. |

On desktop, put actions beside the summary. On phones, stack actions below it. If Jo gets a version conflict, preserve her draft and offer **Reload ticket**. After reload, show the current status and owner for review. A hidden or missing ticket uses the same unavailable screen.

## 5. Admin · /admin

Start with overdue, status and resolution summary cards above the charts. Put date, team and category filters above the analytics. Offer **Customize widgets** and **Download report** beside the dashboard heading. Give charts table equivalents. Use navigation tabs for Users, Teams, Categories and Audit. On phones, stack charts and keep reporting controls near the filters.

## Walkthrough before implementation

1. Sign in as Maya, filter tickets, report the Wi-Fi issue and confirm the route and status.
2. Sign in as Jo, find an eligible ticket, claim it and try a priority change after another agent updates it.
3. Sign in as Leo and open Maya’s ticket link. Confirm the unavailable screen shows no ticket details.
4. Repeat the requester workflow at 375 px and using only a keyboard. Check focus return after closing the drawer and confirm status changes are announced.
