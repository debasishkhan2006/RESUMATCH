export const APP_NAME = "RESUMATCH";

const isLocal = ["localhost", "127.0.0.1"].includes(window.location.hostname);

export const API_BASE_URL = isLocal
  ? "http://localhost:8000"
  : "https://YOUR-SERVICE.onrender.com"; // Replace after deploying backend on Render

export const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
export const REQUEST_TIMEOUT_MS = 120_000;
export const WAKEUP_NOTICE_DELAY_MS = 3_000;
export const SLOW_NOTICE_DELAY_MS = 6_000;

export const ALLOWED_RESUME_EXTENSIONS = [".pdf", ".docx"];
export const ALLOWED_JD_EXTENSIONS = [".pdf", ".docx", ".txt"];
