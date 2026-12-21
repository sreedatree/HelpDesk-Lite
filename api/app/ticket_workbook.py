from collections.abc import Iterable, Mapping
from datetime import timezone
from io import BytesIO
from typing import Any

from xlsxwriter import Workbook


XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
HEADERS = (
    "Ticket ID", "Title", "Impact", "Status", "Priority", "Team ID",
    "Updated (UTC)", "Due (UTC)", "Overdue",
)


def write_ticket_workbook(rows: Iterable[Mapping[str, Any]]) -> bytes:
    with BytesIO() as output:
        with Workbook(output, {
            "constant_memory": True,
            "strings_to_formulas": False,
            "strings_to_urls": False,
        }) as workbook:
            sheet = workbook.add_worksheet("Tickets")
            heading_format = workbook.add_format({"bold": True, "bg_color": "#DCEFEA"})
            date_format = workbook.add_format({"num_format": "yyyy-mm-dd hh:mm"})
            sheet.freeze_panes(1, 0)
            sheet.set_column(0, 0, 38)
            sheet.set_column(1, 1, 48)
            sheet.set_column(2, 4, 18)
            sheet.set_column(5, 5, 38)
            sheet.set_column(6, 7, 21)
            for column, heading in enumerate(HEADERS):
                sheet.write_string(0, column, heading, heading_format)

            row_number = 0
            for row_number, ticket in enumerate(rows, start=1):
                labels = (
                    str(ticket["id"]),
                    ticket["title"],
                    ticket["impact"].capitalize(),
                    ticket["status"].replace("_", " ").capitalize(),
                    (ticket["priority"] or "awaiting triage").capitalize(),
                    str(ticket["team_id"]),
                )
                for column, label in enumerate(labels):
                    sheet.write_string(row_number, column, label)
                for column, key in ((6, "updated_at"), (7, "due_at")):
                    if ticket[key] is not None:
                        date = ticket[key].astimezone(timezone.utc).replace(tzinfo=None)
                        sheet.write_datetime(row_number, column, date, date_format)
                sheet.write_boolean(row_number, 8, ticket["is_overdue"])

            sheet.autofilter(0, 0, row_number, len(HEADERS) - 1)

        return output.getvalue()
