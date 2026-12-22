import TicketsPage from "./tickets-client";

export default function Page() {
  if (process.env.NODE_ENV !== "development") {
    return (
      <main>
        <h1>HelpDesk Lite</h1>
        <p>Ticket access requires application sign-in.</p>
      </main>
    );
  }

  return <TicketsPage useKendo={process.env.HELPDESK_KENDO === "1"} />;
}
