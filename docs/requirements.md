# Sprint 1 | Campus IT ticket requirements

Draft for review. Start with [story 2](backlog.md), then test visibility with story 3.

## Report a broken printer

Maya opens New ticket and enters “Printer in Lab 204 is offline”, “The display says offline even after a restart”, Hardware and Normal. She submits once. The confirmation shows the ticket ID, Open status and Hardware queue. The ticket appears in My tickets after refresh.

| When | Expected result |
|---|---|
| Maya submits valid fields | Create one ticket with Maya as requester. Route to the active category’s team. Leave the agent unassigned. |
| Title or description contains only spaces | Show an error beside the field. Keep the other values. Save nothing. |
| Trimmed title exceeds 120 characters or description exceeds 5,000 | Reject the input in both the form and API. Accept values exactly at the limit. |
| The category becomes inactive while the form is open | Keep the draft and ask Maya to select an active category. Save nothing. |
| Maya double-clicks Submit | Disable repeat submission while saving. Reuse the same request ID for retries and return the original ticket for an identical retry by Maya. |
| Leo searches for the ticket or opens its URL | Return no matching rows or counts, omit it from Excel and return 404 on direct access. |

## Proposed permissions

| Action | Requester | Agent | Admin |
|---|---|---|---|
| Create | For self | No | No |
| Read, search, export | Own tickets | Assigned directly or to a member team | All active tickets |
| Public reply and evidence | Own | In scope | All active tickets |
| Private notes | Never | In scope | All active tickets |
| Assign and resolve | No | Assign within own team, resolve assigned work | All active tickets |
| Close or reopen resolved work | Own | No | All |
| Archive, restore, manage users, view audit history | No | No | Yes |

## Review targets

- **Accessibility** Complete submission and correction using only a keyboard. Move focus to the first invalid field and announce success.
- **Performance** With 1,000 fictional tickets, measure 20 warm list requests for 25 rows locally. Aim for at least 19 under one second. Record machine and timings.
- **Isolation** Repeat the backlog visibility checks for list, details, search, counts, export and files. Zero unauthorized records may appear.
- **Recovery** Simulate losing the response after a successful save. A retry must show the same ID and leave exactly one ticket.

## First design decision

Should students choose priority, or should agents set it during triage? The draft lets students choose Low, Normal or High with Normal preselected. If agents own priority, collect impact from students instead and update story 2, the form and the API together.
