import type { KeyboardEvent } from "react";

export function blockInteractions(
  id: string,
  select: (id: string) => void,
  open: (id: string) => void,
) {
  return {
    tabIndex: 0,
    onClick: () => select(id),
    onDoubleClick: () => open(id),
    onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      select(id);
      if (event.key === "Enter") open(id);
    },
  };
}
