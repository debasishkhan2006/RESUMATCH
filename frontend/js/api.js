import { API_BASE_URL, REQUEST_TIMEOUT_MS, WAKEUP_NOTICE_DELAY_MS } from "./config.js";
import { strings } from "./strings.js";

export class ApiError extends Error {
  /**
   * @param {string} code
   * @param {string} message
   * @param {number} status
   * @param {boolean} retryable
   */
  constructor(code, message, status = 0, retryable = false) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.retryable = retryable;
  }
}

/**
 * Ping /api/health on page load so sleeping free-tier servers start waking early.
 * Shows the wakeupNotice element if the ping takes longer than WAKEUP_NOTICE_DELAY_MS.
 */
export function pingServerHealth(wakeupEl) {
  let completed = false;
  const timerId = window.setTimeout(() => {
    if (!completed && wakeupEl) {
      wakeupEl.textContent = strings.wakeupNotice;
      wakeupEl.hidden = false;
    }
  }, WAKEUP_NOTICE_DELAY_MS);

  const controller = new AbortController();
  const abortTimer = window.setTimeout(() => controller.abort(), 90_000);

  fetch(`${API_BASE_URL}/api/health`, {
    method: "GET",
    signal: controller.signal,
  })
    .then(() => {
      // Server responded.
    })
    .catch(() => {
      // Silent fire-and-forget: analysis request will handle connection issues visibly.
    })
    .finally(() => {
      completed = true;
      window.clearTimeout(timerId);
      window.clearTimeout(abortTimer);
      if (wakeupEl) {
        wakeupEl.hidden = true;
        wakeupEl.textContent = "";
      }
    });
}

/**
 * Submit resume and job description to POST /api/analysis with a 120 s timeout.
 */
export async function submitAnalysis(formData) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/analysis`, {
      method: "POST",
      body: formData,
      signal: controller.signal,
    });
  } catch {
    window.clearTimeout(timeoutId);
    throw new ApiError("SERVER_STARTING", strings.serverStartingUp, 0, true);
  }

  window.clearTimeout(timeoutId);

  let payload = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
  }

  if (!response.ok) {
    // Prefer the backend's structured JSON error message when present.
    if (payload && payload.error && typeof payload.error.message === "string") {
      const code = payload.error.code || "SERVER_ERROR";
      const retryable = code === "LLM_FAILED" || response.status >= 500 || response.status === 429;
      throw new ApiError(code, payload.error.message, response.status, retryable);
    }

    // Non-JSON gateway errors (e.g., Render proxy 502/503/504 during cold start).
    if ([502, 503, 504].includes(response.status)) {
      throw new ApiError("SERVER_STARTING", strings.serverStartingUp, response.status, true);
    }

    throw new ApiError("SERVER_ERROR", strings.genericError, response.status, true);
  }

  if (!payload || !payload.report) {
    throw new ApiError("LLM_FAILED", strings.serverBusy, response.status, true);
  }

  return payload.report;
}
