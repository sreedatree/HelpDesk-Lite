# Draft stories and acceptance checks
Use fictional accounts only. Maya and Leo are requesters. Jo belongs to Hardware, Kim to Network. Ari is admin. T1 belongs to Maya and Hardware, T2 to Leo and Network. Both contain “printer”. T3 belongs to Leo and Network but is assigned directly to Jo.

| # | As a user I want to… | Observable acceptance check |
|---|---|---|
| 1 | Sign in with my school account | Eligible first sign-in creates one Requester. Returning users retain their role. Unapproved identities get no account. Expired or wrong-audience token gives 401. Inactive user gets 403. Local-only test accounts exercise the same permissions and RLS. Deployed builds reject simulation. |
| 2 | Report an issue | Valid title, description, impact and active category create one Open ticket awaiting triage. Blank title gives inline feedback. Server derives requester and team. |
| 3 | See my queue | Maya sees T1, Leo T2 and T3, Jo T1 and T3, Kim T2 and T3, Ari all three. Maya opening T2 gets 404. |
| 4 | Claim and resolve work as an agent | Jo reviews impact, sets priority, claims T1, starts it and selects Resolve and close with a public explanation. T1 immediately shows Closed for both Jo and Maya. Kim cannot claim T1. |
| 5 | Narrow a long list | Combine status, priority (including Awaiting triage), team and date range. Sort, page and refresh without losing filters. Clear resets page one. |
| 6 | Search from every screen | “printer” finds T1 for Maya and T2 for Leo. Exact ticket ID works. A term unique to a private note yields no hits. |
| 7 | Export my results | Download includes every filtered page in order. Hidden records and internal notes are absent. Formula-like titles open as text. |
| 8 | Discuss a ticket | Maya reads Jo’s public reply. Jo’s internal note is absent from Maya’s API response and notifications. Maya cannot submit internal notes. |
| 9 | Attach evidence | A small valid PNG succeeds. Oversized or disguised files fail. Leo cannot download Maya’s file. |
| 10 | Avoid overwriting another edit | A stale update gets 409. Preserve the draft and offer reload before retry. |
| 11 | Manage access and routing as admin | Ari promotes a Requester, deactivates the account and verifies that signing in again cannot reactivate it. Ari changes team membership and deactivates a category. Next request reflects the change. Historical labels remain readable. |
| 12 | Review operations as admin | Counts reconcile to active tickets. Archive removes T1 from normal results. Restore returns it. Both actions show actor and time in read-only history. |
| 13 | Choose how I receive ticket updates | Save in-app and email choices per event. Each enabled channel delivers independently. Disabled channels stay silent. Opening a ticket rechecks access. |
| 14 | Report a recurring issue | Before seven days, Maya reopens T1 with its history intact. From the deadline onward she creates T4 linked to T1, which stays closed. Leo cannot do either for T1. |
| 15 | Route and assign tickets | Hardware tickets start in the Hardware queue. An agent can claim an unassigned ticket there or Ari can assign it. Concurrent claims produce one owner and one conflict. |
| 16 | Prevent missed resolution deadlines | Staff see due times and receive a reminder at 75% of the target. Overdue tickets appear in the admin queue and trigger one escalation per cycle. Personal delivery settings apply. |
| 17 | Analyze support performance | Ari filters trends and agent metrics, saves a personal widget layout and downloads matching Excel summaries. Non-admins cannot access the report. |
| 18 | Personalize my workspace | Maya saves theme, table spacing and sidebar preferences. Leo keeps his own settings. Mobile navigation and ticket actions work with a keyboard. |

## Database test lab
Run the visibility matrix in story 3 directly against PostgreSQL as the restricted runtime role and again through HTTP. Test missing identity, denied inserts with forged owner, unauthorized updates, archived rows, private comments and attachment metadata. Reuse one pooled connection for Maya, Leo and an anonymous request after both commit and rollback. Expected anonymous result is zero protected rows. A passing UI demo alone cannot establish isolation.

Review [Sprint 1 requirements and permissions](requirements.md) alongside stories 2 and 3.
