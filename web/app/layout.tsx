import type { Metadata } from "next";
import "@progress/kendo-theme-meridian/dist/all.css";
import "./styles.css";

export const metadata: Metadata = {
  title: "My Tickets | HelpDesk Lite",
  description: "View your campus IT support requests.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
