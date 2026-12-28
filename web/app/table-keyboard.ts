import type { KeyboardEvent } from "react";

// Some engines do not scroll overflow containers with arrow keys by default.
// Handle only the container itself; controls inside retain their own keys.
export function scrollTableWithKeyboard(event: KeyboardEvent<HTMLDivElement>) {
  if (event.target !== event.currentTarget || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  if (event.currentTarget.scrollWidth <= event.currentTarget.clientWidth) return;
  event.preventDefault();
  event.currentTarget.scrollBy({ left: event.key === "ArrowRight" ? 40 : -40 });
}
