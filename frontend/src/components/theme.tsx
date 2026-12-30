"use client";
import { Moon, Sun } from "lucide-react";
import { useSyncExternalStore } from "react";

type Theme = "dark" | "light";
const listeners = new Set<() => void>();
const read = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");
const subscribe = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };

export const useTheme = () => useSyncExternalStore<Theme>(subscribe, read, () => "dark");

export function ThemeButton() {
  const theme = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button className="btn btn-small" aria-label={`Use ${next} theme`} title={`Use ${next} theme`} onClick={() => {
      document.documentElement.dataset.theme = next;
      document.cookie = `theme=${next}; path=/; max-age=31536000; samesite=lax`;
      listeners.forEach((f) => f());
    }}>{theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}</button>
  );
}
