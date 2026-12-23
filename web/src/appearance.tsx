import { useState } from "react";
import { Moon, Sun } from "lucide-react";

type Theme = "dark" | "light";
const preference = "company_agent_theme_v1";

function initialTheme(): Theme {
  try {
    const saved = document.cookie.split("; ").find((item) => item.startsWith(preference + "="));
    if (saved) return saved === preference + "=light" ? "light" : "dark";
  } catch {
    /* The browser may block preferences. */
  }
  try {
    if (localStorage.getItem(preference) === "light") return "light";
  } catch {
    /* Keep the default. */
  }
  return "dark";
}

function applyTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
  document
    .querySelector('meta[name="theme-color"]')
    ?.setAttribute("content", theme === "light" ? "#fcfcfc" : "#121212");
}
applyTheme(initialTheme());

export function ThemeButton() {
  const [light, setLight] = useState(document.documentElement.dataset.theme === "light");
  const label = light ? "Switch to dark mode" : "Switch to light mode";
  function change() {
    const next = light ? "dark" : "light";
    setLight(!light);
    applyTheme(next);
    // The local launcher may use a new port next time.
    try {
      document.cookie =
        preference +
        "=" +
        next +
        "; Path=/; Max-Age=31536000; SameSite=Strict" +
        (location.protocol === "https:" ? "; Secure" : "");
    } catch {
      /* Try the local preference below. */
    }
    try {
      localStorage.setItem(preference, next);
    } catch {
      /* The current view still changes. */
    }
  }
  return (
    <button type="button" className="icon theme-button" aria-label={label} title={label} onClick={change}>
      {light ? <Moon size={18} /> : <Sun size={18} />}
    </button>
  );
}
