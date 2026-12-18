"""Run scheduled deadline reminders and admin escalations as a separate process."""

from argparse import ArgumentParser
from getpass import getpass
import logging
from os import environ, getenv
from sys import stdin
from time import sleep

from sqlalchemy import text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import OperationalError, ProgrammingError, TimeoutError

from app.database import build_engine


logger = logging.getLogger(__name__)


def run_scheduled_check(engine: Engine) -> tuple[int, int]:
    with engine.begin() as connection:
        counts = connection.execute(text("""
            SELECT public.run_scheduled_deadline_reminders(),
                   public.run_scheduled_deadline_escalations()
        """)).one()
        return counts[0], counts[1]


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Run one scheduled check and exit.")
    parser.add_argument("--interval", type=int, default=60, help="Seconds between checks.")
    parser.add_argument("--prompt-password", action="store_true", help="Read the database password privately.")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval must be at least one second.")

    database_url = getenv("DATABASE_URL")
    if not database_url:
        parser.error("Set DATABASE_URL to the HelpDesk application database URL.")
    if args.prompt_password:
        if not stdin.isatty():
            parser.error("Run --prompt-password in an interactive terminal.")
        if make_url(database_url).password is not None:
            parser.error("Remove the password from DATABASE_URL when using --prompt-password.")
        password = getpass("Password for helpdesk_app: ")
        if not password:
            parser.error("Enter the database password.")
        environ["PGPASSWORD"] = password

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    engine = build_engine(database_url)
    try:
        while True:
            try:
                reminders, escalations = run_scheduled_check(engine)
                logger.info("Deadline check created %d reminder(s) and %d escalation(s).", reminders, escalations)
            except ProgrammingError as error:
                if getattr(error.orig, "sqlstate", None) == "42883":
                    raise SystemExit("A scheduled deadline function is missing. Apply migration 0014.") from None
                raise
            except (OperationalError, TimeoutError) as error:
                if args.once:
                    raise SystemExit("The worker could not connect to PostgreSQL or the check timed out.") from None
                logger.warning("Deadline check failed (%s). Retrying in %d seconds.", type(error).__name__, args.interval)
            if args.once:
                return
            sleep(args.interval)
    except KeyboardInterrupt:
        logger.info("Reminder worker stopped.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
