import { strings } from "./strings.js";

const STORAGE_KEY = "theme";

function getCurrentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

function updateToggleButton(btn, theme) {
  const label = theme === "dark" ? strings.switchToLight : strings.switchToDark;
  btn.setAttribute("aria-label", label);
  btn.setAttribute("title", label);
}

export function initTheme() {
  const toggleBtn = document.getElementById("theme-toggle");
  if (!toggleBtn) return;

  updateToggleButton(toggleBtn, getCurrentTheme());

  toggleBtn.addEventListener("click", () => {
    const next = getCurrentTheme() === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    updateToggleButton(toggleBtn, next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage errors (private browsing, etc.).
    }
  });
}
