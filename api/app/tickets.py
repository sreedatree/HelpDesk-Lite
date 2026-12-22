from datetime import date, datetime, time, timedelta, timezone
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.identity import Account, require_account
from app.ticket_workbook import XLSX_MEDIA_TYPE, write_ticket_workbook

TicketStatus = Literal["open", "in_progress", "closed"]
PriorityFilter = Literal["low", "normal", "high", "awaiting_triage"]
AssigneeFilter = UUID | Literal["unassigned"]
router = APIRouter(prefix="/api/v1/tickets", tags=["Tickets"])
TicketSearch = Annotated[str | None, Query(
    max_length=120,
    pattern=r"^[^\x00]*$",
    description="Case-insensitive text in the title or description, or an exact ticket UUID",
)]
def parse_calendar_date(value: object) -> date:
    # Pydantic's default date parser also accepts numeric Unix timestamps.
    # The filter contract accepts only ISO calendar dates.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Use a calendar date in YYYY-MM-DD format.")
    return date.fromisoformat(value)


CalendarDate = Annotated[date, BeforeValidator(parse_calendar_date)]
UpdatedFrom = Annotated[CalendarDate | None, Query(description="First updated date (YYYY-MM-DD, UTC, inclusive)")]
UpdatedTo = Annotated[CalendarDate | None, Query(description="Last updated date (YYYY-MM-DD, UTC, inclusive)")]
TicketSort = Literal[
    "updated_desc", "updated_asc", "title_asc", "title_desc",
    "priority_desc", "priority_asc", "status_asc", "status_desc",
]
DEFAULT_TICKET_SORT: TicketSort = "updated_desc"
# SQL fragments are entirely server-owned. Never interpolate a user-supplied
# column name or direction. Null priority (awaiting triage) always sorts last.
PRIORITY_RANK = "CASE priority WHEN 'low' THEN 1 WHEN 'normal' THEN 2 WHEN 'high' THEN 3 END"
STATUS_RANK = "CASE status WHEN 'open' THEN 1 WHEN 'in_progress' THEN 2 WHEN 'closed' THEN 3 END"
TICKET_LIST_ORDERS: dict[TicketSort, str] = {
    "updated_desc": "updated_at DESC, id DESC",
    "updated_asc": "updated_at ASC, id DESC",
    "title_asc": "lower(title) ASC, id DESC",
    "title_desc": "lower(title) DESC, id DESC",
    "priority_desc": f"{PRIORITY_RANK} DESC NULLS LAST, id DESC",
    "priority_asc": f"{PRIORITY_RANK} ASC NULLS LAST, id DESC",
    "status_asc": f"{STATUS_RANK} ASC, id DESC",
    "status_desc": f"{STATUS_RANK} DESC, id DESC",
}
MAX_EXPORT_ROWS = 50_000


class TicketSummary(BaseModel):
    id: UUID
    title: str
    impact: Literal["minor", "workaround", "blocked"]
    status: TicketStatus
    priority: Literal["low", "normal", "high"] | None
    category_id: UUID
    team_id: UUID
    requester_id: UUID
    assignee_id: UUID | None
    created_at: datetime
    updated_at: datetime
    version: int
    due_at: datetime | None = None
    is_overdue: bool = False


class FilterOption(BaseModel):
    id: UUID
    name: str


class TicketFilterOptions(BaseModel):
    teams: list[FilterOption]
    categories: list[FilterOption]
    requesters: list[FilterOption]
    assignees: list[FilterOption]


class TicketPage(BaseModel):
    items: list[TicketSummary]
    total: int
    page: int
    page_size: int


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
    category_id: UUID
    impact: Literal["minor", "workaround", "blocked"]


class ResolutionHistoryEntry(BaseModel):
    cycle_no: int
    closed_at: datetime
    public_summary: str


class PublicHistoryEntry(BaseModel):
    id: UUID
    kind: Literal["resolved", "reopened"]
    actor_name: str
    occurred_at: datetime
    public_summary: str | None


class TicketDetail(TicketSummary):
    description: str
    resolution: str | None = None
    resolution_history: list[ResolutionHistoryEntry] = Field(default_factory=list)
    public_history: list[PublicHistoryEntry] = Field(default_factory=list)
    reopen_deadline: datetime | None = None
    follow_up_of_id: UUID | None = None


OVERDUE_CONDITION = """
    (tickets.status IN ('open', 'in_progress') AND tickets.deleted_at IS NULL
     AND tickets.due_at IS NOT NULL AND tickets.due_at <= transaction_timestamp())
"""
TICKET_SUMMARY_COLUMNS = f"""
    id, title, impact, status, priority, category_id, team_id,
    requester_id, assignee_id, created_at, updated_at, version, due_at,
    {OVERDUE_CONDITION} AS is_overdue
"""
TICKET_COLUMNS = f"{TICKET_SUMMARY_COLUMNS}, description"


def read_ticket_detail(connection: Connection, ticket_id: UUID) -> TicketDetail:
    row = connection.execute(
        text(f"""
            SELECT {TICKET_COLUMNS},
                closed_at + interval '168 hours' AS reopen_deadline,
                (SELECT original.id FROM public.tickets AS original
                 WHERE original.id = tickets.follow_up_of_id) AS follow_up_of_id,
                (
                    SELECT public_summary FROM public.resolutions
                    WHERE ticket_id = tickets.id AND cycle_no = tickets.cycle_no
                ) AS resolution,
                COALESCE((
                    SELECT jsonb_agg(
                        jsonb_build_object('cycle_no', cycle_no, 'closed_at', closed_at,
                                           'public_summary', public_summary)
                        ORDER BY cycle_no DESC
                    )
                    FROM public.resolutions WHERE ticket_id = tickets.id
                ), '[]'::jsonb) AS resolution_history,
                COALESCE((
                    SELECT jsonb_agg(
                        jsonb_build_object('id', event.id, 'kind', event.kind, 'actor_name', event.actor_name,
                                           'occurred_at', event.occurred_at, 'public_summary', note.public_summary)
                        ORDER BY event.occurred_at DESC, event.id
                    )
                    FROM public.ticket_history_events AS event
                    LEFT JOIN public.resolutions AS note ON note.id = event.resolution_id
                    WHERE event.ticket_id = tickets.id
                ), '[]'::jsonb) AS public_history
            FROM public.tickets WHERE id = :ticket_id
        """),
        {"ticket_id": ticket_id},
    ).mappings().one_or_none()
    if row is None:
        raise HTTPException(404, "Ticket unavailable.")
    return TicketDetail.model_validate(row)


def set_ticket_identity(connection: Connection, account: Account) -> None:
    connection.execute(
        text("""
            SELECT set_config('app.user_id', :user_id, true),
                   set_config('app.role', :role, true)
        """),
        {"user_id": str(account.id), "role": account.role},
    )


def ticket_list_filters(
    status: TicketStatus | None, overdue_only: bool, q: str | None, priority: PriorityFilter | None = None,
    team_id: UUID | None = None,
    category_id: UUID | None = None,
    requester_id: UUID | None = None,
    assignee_id: AssigneeFilter | None = None,
    updated_from: date | None = None,
    updated_to: date | None = None,
):
    conditions = []
    filters = {}
    if status is not None:
        conditions.append("status = :status")
        filters["status"] = status
    if overdue_only:
        conditions.append(OVERDUE_CONDITION)
    if priority == "awaiting_triage":
        conditions.append("priority IS NULL")
    elif priority is not None:
        conditions.append("priority = :priority")
        filters["priority"] = priority
    if team_id is not None:
        conditions.append("team_id = :team_id")
        filters["team_id"] = team_id
    if category_id is not None:
        conditions.append("category_id = :category_id")
        filters["category_id"] = category_id
    if requester_id is not None:
        conditions.append("requester_id = :requester_id")
        filters["requester_id"] = requester_id
    if assignee_id == "unassigned":
        conditions.append("assignee_id IS NULL")
    elif assignee_id is not None:
        conditions.append("assignee_id = :assignee_id")
        filters["assignee_id"] = assignee_id
    if updated_from is not None and updated_to is not None and updated_from > updated_to:
        raise HTTPException(422, "Start date must be on or before the end date.")
    if updated_to == date.max:
        raise HTTPException(422, "End date must be before 9999-12-31.")
    if updated_from is not None:
        conditions.append("updated_at >= :updated_from")
        filters["updated_from"] = datetime.combine(updated_from, time.min, tzinfo=timezone.utc)
    if updated_to is not None:
        # Next midnight is exclusive: include every instant on the selected end date.
        conditions.append("updated_at < :updated_until")
        filters["updated_until"] = datetime.combine(updated_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
    search = q.strip() if q else ""
    if search:
        # A complete ticket ID uses the primary key. Other input is
        # literal text, including characters like % and _.
        try:
            ticket_id = UUID(search)
        except ValueError:
            ticket_id = None
        if ticket_id is not None and str(ticket_id) == search.lower():
            conditions.append("id = :search_id")
            filters["search_id"] = ticket_id
        else:
            conditions.append("""
                (strpos(lower(title), lower(:search_text)) > 0
                 OR strpos(lower(description), lower(:search_text)) > 0)
            """)
            filters["search_text"] = search
    predicate = "WHERE " + " AND ".join(conditions) if conditions else ""
    return predicate, filters


def read_ticket_page(
    engine: Engine,
    account: Account,
    status: TicketStatus | None,
    page: int,
    page_size: int,
    overdue_only: bool = False,
    q: str | None = None,
    priority: PriorityFilter | None = None,
    team_id: UUID | None = None,
    category_id: UUID | None = None,
    requester_id: UUID | None = None,
    assignee_id: AssigneeFilter | None = None,
    updated_from: date | None = None,
    updated_to: date | None = None,
    sort: TicketSort = DEFAULT_TICKET_SORT,
) -> TicketPage:
    predicate, filters = ticket_list_filters(status, overdue_only, q, priority, team_id, category_id, requester_id, assignee_id, updated_from, updated_to)
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            # Both queries run as the application role under the same RLS
            # policies and transaction snapshot.
            total = connection.execute(
                text(f"SELECT count(*) FROM public.tickets {predicate}"),
                filters,
            ).scalar_one()
            rows = connection.execute(
                text(f"""
                    SELECT {TICKET_SUMMARY_COLUMNS}
                    FROM public.tickets {predicate}
                    ORDER BY {TICKET_LIST_ORDERS[sort]}
                    LIMIT :page_size OFFSET :offset
                """),
                {**filters, "page_size": page_size, "offset": (page - 1) * page_size},
            ).mappings()
            items = [TicketSummary.model_validate(row) for row in rows]

    return TicketPage(items=items, total=total, page=page, page_size=page_size)


@router.get("", response_model=TicketPage)
def list_tickets(
    request: Request,
    account: Annotated[Account, Depends(require_account)],
    page: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    status: TicketStatus | None = None,
    overdue_only: Annotated[bool, Query(description="Only working tickets at or past their resolution target")] = False,
    q: TicketSearch = None,
    priority: PriorityFilter | None = None,
    team_id: UUID | None = None,
    category_id: UUID | None = None,
    requester_id: UUID | None = None,
    assignee_id: AssigneeFilter | None = None,
    updated_from: UpdatedFrom = None,
    updated_to: UpdatedTo = None,
    sort: TicketSort = DEFAULT_TICKET_SORT,
) -> TicketPage:
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return read_ticket_page(engine, account, status, page, page_size, overdue_only=overdue_only, q=q, priority=priority, team_id=team_id, category_id=category_id, requester_id=requester_id, assignee_id=assignee_id, updated_from=updated_from, updated_to=updated_to, sort=sort)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error

@router.get("/filter-options", response_model=TicketFilterOptions)
def list_ticket_filter_options(
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketFilterOptions:
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket filter options are unavailable.")
    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            # Start with visible tickets, not the team directory or current page.
            # RLS limits options even for directly assigned cross-team work.
            rows = connection.execute(text("""
                SELECT DISTINCT team.id, team.name, 'team' AS kind
                FROM public.tickets AS ticket
                JOIN public.teams AS team ON team.id = ticket.team_id
                WHERE ticket.deleted_at IS NULL
                UNION ALL
                SELECT DISTINCT category.id, category.name, 'category' AS kind
                FROM public.tickets AS ticket
                JOIN public.categories AS category ON category.id = ticket.category_id
                WHERE ticket.deleted_at IS NULL
                UNION ALL
                SELECT id, name, kind FROM public.list_ticket_people_options()
                ORDER BY kind, name, id
            """)).mappings()
            options = TicketFilterOptions(teams=[], categories=[], requesters=[], assignees=[])
            targets = {
                "team": options.teams, "category": options.categories,
                "requester": options.requesters, "assignee": options.assignees,
            }
            for row in rows:
                target = targets[row["kind"]]
                target.append(FilterOption.model_validate(row))
            return options
    except ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) in ("42501", "42883"):
            raise HTTPException(503, "Filter labels are unavailable. Check migrations 0005, 0017 and 0018.") from error
        raise
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket filter options are unavailable.") from error


@router.get(
    "/export.xlsx",
    response_class=Response,
    responses={200: {"content": {XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}}},
)
def export_tickets(
    request: Request,
    account: Annotated[Account, Depends(require_account)],
    status: TicketStatus | None = None,
    overdue_only: bool = False,
    q: TicketSearch = None,
    priority: PriorityFilter | None = None,
    team_id: UUID | None = None,
    category_id: UUID | None = None,
    requester_id: UUID | None = None,
    assignee_id: AssigneeFilter | None = None,
    updated_from: UpdatedFrom = None,
    updated_to: UpdatedTo = None,
    sort: TicketSort = DEFAULT_TICKET_SORT,
) -> Response:
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    predicate, filters = ticket_list_filters(status, overdue_only, q, priority, team_id, category_id, requester_id, assignee_id, updated_from, updated_to)
    try:
        with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
            with connection.begin():
                connection.execute(text("SET TRANSACTION READ ONLY"))
                set_ticket_identity(connection, account)
                total = connection.execute(
                    text(f"SELECT count(*) FROM public.tickets {predicate}"), filters,
                ).scalar_one()
                if total > MAX_EXPORT_ROWS:
                    raise HTTPException(422, "Narrow your search or filters to export 50,000 tickets or fewer.")

                with connection.execution_options(yield_per=1_000).execute(
                    text(f"""
                        SELECT id, title, impact, status, priority, team_id, updated_at, due_at,
                               {OVERDUE_CONDITION} AS is_overdue
                        FROM public.tickets {predicate}
                        ORDER BY {TICKET_LIST_ORDERS[sort]}
                    """),
                    filters,
                ) as rows:
                    workbook = write_ticket_workbook(rows.mappings())
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error

    return Response(
        workbook,
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": 'attachment; filename="helpdesk-tickets.xlsx"',
            "Cache-Control": "no-store",
        },
    )


def find_submission(connection: Connection, account: Account, submission: TicketCreate):
    return connection.execute(
        text(f"""
            SELECT {TICKET_COLUMNS}, original_submission, follow_up_of_id
            FROM public.tickets
            WHERE requester_id = :requester_id AND request_id = :request_id
        """),
        {"requester_id": account.id, "request_id": submission.request_id},
    ).mappings().one_or_none()


def require_followup_original(connection: Connection, account: Account, original_id: UUID) -> None:
    params = {"original_id": original_id, "requester": account.id}
    locked = connection.execute(
        text("""
            SELECT id FROM public.tickets
            WHERE id = :original_id AND requester_id = :requester AND status = 'closed'
            FOR UPDATE
        """),
        params,
    ).scalar_one_or_none()
    eligible = connection.execute(
        text("""
            SELECT status = 'closed' AND closed_at + interval '168 hours' <= statement_timestamp()
            FROM public.tickets WHERE id = :original_id AND requester_id = :requester
        """),
        params,
    ).one_or_none()
    if eligible is None:
        raise HTTPException(404, "Ticket unavailable.")
    if locked is None or not eligible[0]:
        raise HTTPException(409, "A linked follow-up is available once the closed ticket’s reopening window ends.")


def create_ticket(
    engine: Engine, account: Account, submission: TicketCreate, *, original_id: UUID | None = None,
) -> tuple[TicketDetail, bool]:
    with engine.connect().execution_options(isolation_level="READ COMMITTED") as connection:
        with connection.begin():
            set_ticket_identity(connection, account)
            if original_id is not None:
                require_followup_original(connection, account, original_id)
            existing = find_submission(connection, account, submission)
            if existing is None:
                link_column = ", follow_up_of_id" if original_id is not None else ""
                link_value = ", :original_id" if original_id is not None else ""
                result = connection.execute(
                    text(f"""
                        WITH routing AS (
                            SELECT category.team_id FROM public.categories AS category
                            JOIN public.teams AS team ON team.id = category.team_id
                            WHERE category.id = :category_id AND category.is_active AND team.is_active
                        ), inserted AS (
                            INSERT INTO public.tickets
                                (requester_id, category_id, team_id, request_id, title, description, impact{link_column})
                            SELECT :requester_id, :category_id, team_id, :request_id, :title, :description, :impact{link_value}
                            FROM routing
                            ON CONFLICT (requester_id, request_id) DO NOTHING
                            RETURNING {TICKET_COLUMNS}
                        )
                        SELECT inserted.*, EXISTS (SELECT 1 FROM routing) AS has_route
                        FROM (SELECT 1) AS probe LEFT JOIN inserted ON true
                    """),
                    {**submission.model_dump(), "requester_id": account.id, "original_id": original_id},
                ).mappings().one()
                if result["id"] is not None:
                    return TicketDetail.model_validate({**result, "follow_up_of_id": original_id}), True
                existing = find_submission(connection, account, submission)
                if existing is None:
                    if not result["has_route"]:
                        raise HTTPException(422, "Select an active category with an active routing team.")
                    raise HTTPException(404, "Ticket unavailable.")

            original = submission.model_dump(mode="json", exclude={"request_id"})
            if existing["original_submission"] != original or existing.get("follow_up_of_id") != original_id:
                raise HTTPException(409, "This request ID was already used for a different submission.")
            return TicketDetail.model_validate(existing), False


@router.post(
    "",
    status_code=201,
    response_model=TicketDetail,
    responses={200: {"model": TicketDetail, "description": "Existing ticket from a retried submission"}},
)
def submit_ticket(
    submission: TicketCreate,
    request: Request,
    response: Response,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role != "requester":
        raise HTTPException(403, "Only requesters can submit tickets.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        ticket, created = create_ticket(engine, account, submission)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error

    response.status_code = 201 if created else 200
    response.headers["Location"] = f"/api/v1/tickets/{ticket.id}"
    return ticket


@router.post(
    "/{ticket_id}/follow-ups",
    status_code=201,
    response_model=TicketDetail,
    responses={200: {"model": TicketDetail, "description": "Existing ticket from a retried submission"}},
)
def submit_followup(
    ticket_id: UUID,
    submission: TicketCreate,
    request: Request,
    response: Response,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role != "requester":
        raise HTTPException(403, "Only the original requester can submit a linked follow-up.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        ticket, created = create_ticket(engine, account, submission, original_id=ticket_id)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error

    response.status_code = 201 if created else 200
    response.headers["Location"] = f"/api/v1/tickets/{ticket.id}"
    return ticket


@router.get("/{ticket_id}", response_model=TicketDetail)
def get_ticket(
    ticket_id: UUID,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        with engine.begin() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            set_ticket_identity(connection, account)
            return read_ticket_detail(connection, ticket_id)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error


class TicketVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]


def claim_open_ticket(engine: Engine, account: Account, ticket_id: UUID, version: int) -> TicketDetail:
    with engine.begin() as connection:
        set_ticket_identity(connection, account)
        row = connection.execute(
            text(f"""
                UPDATE public.tickets
                SET assignee_id = :agent, version = version + 1, updated_at = now()
                WHERE id = :ticket_id AND version = :version
                  AND status = 'open' AND assignee_id IS NULL AND deleted_at IS NULL
                RETURNING {TICKET_COLUMNS}
            """),
            {"agent": account.id, "ticket_id": ticket_id, "version": version},
        ).mappings().one_or_none()
        if row is None:
            visible = connection.execute(
                text("SELECT 1 FROM public.tickets WHERE id = :ticket_id"),
                {"ticket_id": ticket_id},
            ).scalar_one_or_none()
            if visible is None:
                raise HTTPException(404, "Ticket unavailable.")
            raise HTTPException(409, "This ticket can no longer be claimed as shown. Refresh its details.")

        connection.execute(
            text("""
                INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (
                    :agent, :ticket_id, 'ticket_claimed',
                    jsonb_build_object('assignee_id', jsonb_build_object('from', NULL, 'to', CAST(:agent AS uuid)))
                )
            """),
            {"agent": account.id, "ticket_id": ticket_id},
        )
        return TicketDetail.model_validate(row)


@router.post("/{ticket_id}/claim", response_model=TicketDetail)
def claim_ticket(
    ticket_id: UUID,
    claim: TicketVersion,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role != "agent":
        raise HTTPException(403, "Only support agents can claim tickets.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return claim_open_ticket(engine, account, ticket_id, claim.version)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error


def start_assigned_ticket(engine: Engine, account: Account, ticket_id: UUID, version: int) -> TicketDetail:
    with engine.begin() as connection:
        set_ticket_identity(connection, account)
        row = connection.execute(
            text(f"""
                UPDATE public.tickets
                SET status = 'in_progress', version = version + 1, updated_at = now()
                WHERE id = :ticket_id AND version = :version
                  AND status = 'open' AND assignee_id = :agent AND deleted_at IS NULL
                RETURNING {TICKET_COLUMNS}
            """),
            {"agent": account.id, "ticket_id": ticket_id, "version": version},
        ).mappings().one_or_none()
        if row is None:
            visible = connection.execute(
                text("SELECT assignee_id FROM public.tickets WHERE id = :ticket_id"),
                {"ticket_id": ticket_id},
            ).mappings().one_or_none()
            if visible is None:
                raise HTTPException(404, "Ticket unavailable.")
            if visible["assignee_id"] != account.id:
                raise HTTPException(403, "Only the assigned agent can start work.")
            raise HTTPException(409, "This ticket changed. Refresh its details before proceeding.")

        connection.execute(
            text("""
                INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (
                    :agent, :ticket_id, 'ticket_started',
                    '{"status":{"from":"open","to":"in_progress"}}'::jsonb
                )
            """),
            {"agent": account.id, "ticket_id": ticket_id},
        )
        return TicketDetail.model_validate(row)


@router.post("/{ticket_id}/start", response_model=TicketDetail)
def start_ticket(
    ticket_id: UUID,
    change: TicketVersion,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role != "agent":
        raise HTTPException(403, "Only support agents can start work.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return start_assigned_ticket(engine, account, ticket_id, change.version)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error


class ResolveRequest(TicketVersion):
    resolution: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


def close_assigned_ticket(
    engine: Engine, account: Account, ticket_id: UUID, change: ResolveRequest,
) -> TicketDetail:
    with engine.begin() as connection:
        set_ticket_identity(connection, account)
        row = connection.execute(
            text(f"""
                UPDATE public.tickets
                SET status = 'closed', closed_at = now(), updated_at = now(), version = version + 1
                WHERE id = :ticket_id AND version = :version
                  AND status = 'in_progress' AND assignee_id = :agent AND deleted_at IS NULL
                RETURNING {TICKET_COLUMNS}
            """),
            {"agent": account.id, "ticket_id": ticket_id, "version": change.version},
        ).mappings().one_or_none()
        if row is None:
            visible = connection.execute(
                text("SELECT assignee_id FROM public.tickets WHERE id = :ticket_id"),
                {"ticket_id": ticket_id},
            ).mappings().one_or_none()
            if visible is None:
                raise HTTPException(404, "Ticket unavailable.")
            if visible["assignee_id"] != account.id:
                raise HTTPException(403, "Only the assigned agent can resolve this ticket.")
            raise HTTPException(409, "This ticket changed. Refresh its details before resolving it.")

        connection.execute(
            text("""
                INSERT INTO public.resolutions
                    (ticket_id, cycle_no, closed_by, assignee_id, team_id, category_id,
                     cycle_started_at, due_at, closed_at, public_summary)
                SELECT id, cycle_no, :agent, assignee_id, team_id, category_id,
                       cycle_started_at, due_at, closed_at, :summary
                FROM public.tickets WHERE id = :ticket_id
            """),
            {"agent": account.id, "ticket_id": ticket_id, "summary": change.resolution},
        )
        connection.execute(
            text("""
                INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (
                    :agent, :ticket_id, 'ticket_closed',
                    '{"status":{"from":"in_progress","to":"closed"}}'::jsonb
                )
            """),
            {"agent": account.id, "ticket_id": ticket_id},
        )
        return read_ticket_detail(connection, ticket_id)


@router.post("/{ticket_id}/resolve", response_model=TicketDetail)
def resolve_ticket(
    ticket_id: UUID,
    change: ResolveRequest,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role != "agent":
        raise HTTPException(403, "Only support agents can resolve tickets.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return close_assigned_ticket(engine, account, ticket_id, change)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error


def reopen_closed_ticket(engine: Engine, account: Account, ticket_id: UUID, version: int) -> TicketDetail:
    with engine.begin() as connection:
        set_ticket_identity(connection, account)
        params = {"ticket_id": ticket_id, "requester": account.id, "version": version}
        locked = connection.execute(
            text("""
                SELECT version FROM public.tickets
                WHERE id = :ticket_id AND requester_id = :requester AND status = 'closed'
                FOR UPDATE
            """),
            {key: params[key] for key in ("ticket_id", "requester")},
        ).scalar_one_or_none()
        if locked is None:
            visible = connection.execute(
                text("SELECT 1 FROM public.tickets WHERE id = :ticket_id"),
                {"ticket_id": ticket_id},
            ).scalar_one_or_none()
            if visible is None:
                raise HTTPException(404, "Ticket unavailable.")
            raise HTTPException(409, "Only closed tickets can be reopened.")
        if locked != version:
            raise HTTPException(409, "This ticket changed. Refresh its details first.")

        # This statement starts after the row lock has been acquired, so waiting
        # for another transaction cannot extend the time allowed to reopen.
        reopened = connection.execute(
            text("""
                UPDATE public.tickets
                SET status = 'open', closed_at = NULL, version = version + 1,
                    cycle_no = cycle_no + 1, cycle_started_at = statement_timestamp(),
                    updated_at = statement_timestamp(),
                    sla_started_at = CASE WHEN priority IS NOT NULL THEN statement_timestamp() END,
                    due_at = statement_timestamp() + CASE priority
                        WHEN 'high' THEN interval '4 hours'
                        WHEN 'normal' THEN interval '24 hours'
                        WHEN 'low' THEN interval '72 hours'
                    END
                WHERE id = :ticket_id AND requester_id = :requester AND version = :version
                  AND status = 'closed' AND closed_at + interval '168 hours' > statement_timestamp()
                RETURNING id
            """),
            params,
        ).scalar_one_or_none()
        if reopened is None:
            raise HTTPException(409, "The seven-day reopening window has ended.")

        connection.execute(
            text("""
                INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (
                    :requester, :ticket_id, 'ticket_reopened',
                    '{"status":{"from":"closed","to":"open"}}'::jsonb
                )
            """),
            {"requester": account.id, "ticket_id": ticket_id},
        )
        return read_ticket_detail(connection, ticket_id)


@router.post("/{ticket_id}/reopen", response_model=TicketDetail)
def reopen_ticket(
    ticket_id: UUID,
    change: TicketVersion,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role != "requester":
        raise HTTPException(403, "Only the original requester can reopen a ticket.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return reopen_closed_ticket(engine, account, ticket_id, change.version)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error


class PriorityChange(TicketVersion):
    priority: Literal["low", "normal", "high"]


def change_ticket_priority(
    engine: Engine, account: Account, ticket_id: UUID, change: PriorityChange,
) -> TicketDetail:
    with engine.begin() as connection:
        set_ticket_identity(connection, account)
        current = connection.execute(
            text("""
                SELECT status, version, priority FROM public.tickets
                WHERE id = :ticket_id FOR UPDATE
            """),
            {"ticket_id": ticket_id},
        ).mappings().one_or_none()
        if current is None:
            visible = read_ticket_detail(connection, ticket_id)
            if visible.status == "closed":
                raise HTTPException(409, "Closed tickets cannot be reprioritized.")
            raise HTTPException(403, "You cannot change this ticket’s priority.")
        if current["status"] == "closed":
            raise HTTPException(409, "Closed tickets cannot be reprioritized.")
        if current["version"] != change.version:
            raise HTTPException(409, "This ticket changed. Refresh its details first.")
        if current["priority"] == change.priority:
            return read_ticket_detail(connection, ticket_id)

        updated = connection.execute(
            text("""
                UPDATE public.tickets
                SET priority = :priority, version = version + 1, updated_at = statement_timestamp()
                WHERE id = :ticket_id AND version = :version AND status IN ('open', 'in_progress')
                RETURNING id
            """),
            {"ticket_id": ticket_id, "version": change.version, "priority": change.priority},
        ).scalar_one_or_none()
        if updated is None:
            raise HTTPException(403, "You cannot change this ticket’s priority.")

        connection.execute(
            text("""
                INSERT INTO public.audit_log (actor_id, ticket_id, action, changed_fields)
                VALUES (
                    :actor, :ticket_id, 'ticket_priority_changed',
                    jsonb_build_object('priority', jsonb_build_object(
                        'from', CAST(:old AS text), 'to', CAST(:new AS text)))
                )
            """),
            {"actor": account.id, "ticket_id": ticket_id, "old": current["priority"], "new": change.priority},
        )
        return read_ticket_detail(connection, ticket_id)


@router.patch("/{ticket_id}", response_model=TicketDetail)
def update_ticket_priority(
    ticket_id: UUID,
    change: PriorityChange,
    request: Request,
    account: Annotated[Account, Depends(require_account)],
) -> TicketDetail:
    if account.role not in ("agent", "admin"):
        raise HTTPException(403, "Only support staff can set ticket priority.")
    engine = request.app.state.database
    if engine is None:
        raise HTTPException(503, "Ticket storage is unavailable.")

    try:
        return change_ticket_priority(engine, account, ticket_id, change)
    except (OperationalError, TimeoutError) as error:
        raise HTTPException(503, "Ticket storage is unavailable.") from error
