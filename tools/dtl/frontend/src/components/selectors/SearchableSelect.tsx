import { ChevronsUpDown } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

interface SearchableSelectProps {
  label: string;
  value: string;
  options: string[];
  placeholder: string;
  disabled?: boolean;
  loading?: boolean;
  emptyMessage?: string;
  loadingMessage?: string;
  onChange: (value: string) => void;
}

export function SearchableSelect({
  label,
  value,
  options,
  placeholder,
  disabled,
  loading,
  emptyMessage,
  loadingMessage,
  onChange,
}: SearchableSelectProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement | null>(null);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter((o) => o.toLowerCase().includes(q));
  }, [options, query]);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
        setQuery("");
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, []);

  return (
    <label className="block vl-label">
      {label}
      <div className="relative mt-1.5" ref={containerRef}>
        <input
          type="text"
          role="combobox"
          aria-expanded={open && !disabled}
          disabled={disabled}
          value={open ? query : value}
          onFocus={() => {
            if (!disabled) {
              setQuery("");
              setOpen(true);
            }
          }}
          onChange={(event) => {
            setQuery(event.target.value);
            if (!open) setOpen(true);
          }}
          placeholder={loading ? (loadingMessage ?? "Loading...") : placeholder}
          className="vl-field w-full px-3 py-2 pr-9 text-xs font-mono disabled:opacity-50"
        />
        <button
          type="button"
          disabled={disabled}
          aria-label={`Toggle ${label}`}
          onClick={() => setOpen((prev) => !prev)}
          className="absolute inset-y-0 right-0 flex items-center px-2 text-[var(--muted)] hover:text-[var(--text)] disabled:opacity-50"
        >
          <ChevronsUpDown className="h-4 w-4" aria-hidden="true" />
        </button>
        {open && !disabled && (
          <ul
            role="listbox"
            className="absolute z-20 mt-1 max-h-56 w-full overflow-auto rounded-md border border-[var(--line-bright)] bg-[var(--panel)] py-1 text-xs font-mono shadow-xl"
          >
            {loading ? (
              <li className="px-3 py-2 text-[var(--muted)]">{loadingMessage ?? "Loading..."}</li>
            ) : filtered.length === 0 ? (
              <li className="px-3 py-2 text-[var(--muted-2)]">{emptyMessage ?? "No options available"}</li>
            ) : (
              filtered.map((item) => (
                <li
                  key={item}
                  role="option"
                  aria-selected={item === value}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    onChange(item);
                    setQuery("");
                    setOpen(false);
                  }}
                  className={`cursor-pointer px-3 py-2 transition-colors ${
                    item === value
                      ? "bg-[var(--cyan-dim)] text-[var(--cyan)] font-semibold"
                      : "text-[var(--text)] hover:bg-white/[0.05]"
                  }`}
                >
                  {item}
                </li>
              ))
            )}
          </ul>
        )}
      </div>
    </label>
  );
}
