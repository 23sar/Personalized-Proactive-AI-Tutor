import { useEffect } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { ColorSchemePref, useAppStore } from "../store/useAppStore";

export function ThemeToggle() {
  const { colorScheme, setColorScheme } = useAppStore();

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key !== "color-scheme") return;
      const next: ColorSchemePref =
        e.newValue === "light" || e.newValue === "dark" ? e.newValue : "system";
      setColorScheme(next);
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [setColorScheme]);

  const cycleScheme = () => {
    const sysDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const currentlyDark =
      colorScheme === "dark" || (colorScheme === "system" && sysDark);
    const target: "light" | "dark" = currentlyDark ? "light" : "dark";
    const matchesSystem = (target === "dark") === sysDark;
    setColorScheme(matchesSystem ? "system" : target);
  };

  return (
    <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
      <button type="button" className="btn" onClick={cycleScheme} title="Toggle Normal / Dark mode">
        {colorScheme === "dark" ? (
          <Moon size={15} />
        ) : colorScheme === "light" ? (
          <Sun size={15} />
        ) : (
          <Monitor size={15} />
        )}
        <span>
          {colorScheme === "system"
            ? "Theme: Auto"
            : colorScheme === "dark"
              ? "Dark Mode"
              : "Normal Mode"}
        </span>
      </button>
    </div>
  );
}
