import {
  ALLOWED_JD_EXTENSIONS,
  ALLOWED_RESUME_EXTENSIONS,
  MAX_UPLOAD_BYTES,
} from "./config.js";
import { strings } from "./strings.js";

const AUDIENCE_STORAGE_KEY = "audience";

function getExtension(filename) {
  const idx = filename.lastIndexOf(".");
  if (idx === -1) return "";
  return filename.slice(idx).toLowerCase();
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function createFormController({ onSubmit }) {
  const form = document.getElementById("analysis-form");
  const audienceInputs = Array.from(form.querySelectorAll('input[name="audience"]'));

  const resumeDropzone = document.getElementById("resume-dropzone");
  const resumeInput = document.getElementById("resume-input");
  const resumeChooseBtn = document.getElementById("resume-choose-btn");
  const resumeEmptyState = document.getElementById("resume-empty-state");
  const resumeSelectedState = document.getElementById("resume-selected-state");
  const resumeFileBadge = document.getElementById("resume-file-badge");
  const resumeFileName = document.getElementById("resume-file-name");
  const resumeFileSize = document.getElementById("resume-file-size");
  const resumeRemoveBtn = document.getElementById("resume-remove-btn");
  const resumeErrorEl = document.getElementById("resume-error");

  const pageHeadingEl = document.getElementById("page-heading");
  const audienceHintEl = document.getElementById("audience-hint");

  const jdTextarea = document.getElementById("jd-textarea");
  const jdFileInput = document.getElementById("jd-file-input");
  const jdAttachBtn = document.getElementById("jd-attach-btn");
  const jdWordCountEl = document.getElementById("jd-word-count");
  const jdFileChip = document.getElementById("jd-file-chip");
  const jdFileBadge = document.getElementById("jd-file-badge");
  const jdFileName = document.getElementById("jd-file-name");
  const jdFileSize = document.getElementById("jd-file-size");
  const jdFileRemoveBtn = document.getElementById("jd-file-remove-btn");
  const jdDisabledNote = document.getElementById("jd-disabled-note");
  const jdErrorEl = document.getElementById("jd-error");

  const analyzeBtn = document.getElementById("analyze-btn");
  const slowNoticeEl = document.getElementById("slow-notice");
  const errorBox = document.getElementById("form-error-box");
  const errorMessageEl = document.getElementById("form-error-message");
  const retryBtn = document.getElementById("retry-btn");

  /** @type {File|null} */
  let selectedResume = null;
  /** @type {File|null} */
  let selectedJdFile = null;
  let isSubmitting = false;

  // Restore saved audience toggle.
  try {
    const savedAudience = window.localStorage.getItem(AUDIENCE_STORAGE_KEY);
    if (savedAudience === "candidate" || savedAudience === "recruiter") {
      audienceInputs.forEach((input) => {
        input.checked = input.value === savedAudience;
      });
    }
  } catch {
    // Ignore storage errors.
  }

  function updateAudienceHint() {
    const isRecruiter = getAudience() === "recruiter";
    if (pageHeadingEl) {
      pageHeadingEl.textContent = isRecruiter
        ? strings.headingRecruiter
        : strings.headingCandidate;
    }
    if (audienceHintEl) {
      audienceHintEl.textContent = isRecruiter
        ? strings.audienceHintRecruiter
        : strings.audienceHintCandidate;
    }
  }

  function updateJdWordCount() {
    if (!jdWordCountEl) return;
    if (selectedJdFile) {
      jdWordCountEl.hidden = true;
      return;
    }
    const trimmed = jdTextarea.value.trim();
    const count = trimmed ? trimmed.split(/\s+/).length : 0;
    jdWordCountEl.textContent = count === 1 ? "1 word" : `${count} words`;
    jdWordCountEl.hidden = false;
  }

  function formatExtBadge(filename) {
    const ext = getExtension(filename).replace(".", "").toUpperCase();
    return ext || "FILE";
  }

  audienceInputs.forEach((input) => {
    input.addEventListener("change", () => {
      if (input.checked) {
        updateAudienceHint();
        try {
          window.localStorage.setItem(AUDIENCE_STORAGE_KEY, input.value);
        } catch {
          // Ignore storage errors.
        }
      }
    });
  });

  updateAudienceHint();

  function getAudience() {
    const checked = audienceInputs.find((input) => input.checked);
    return checked ? checked.value : "candidate";
  }

  function showFieldError(el, message) {
    el.textContent = message;
    el.hidden = false;
  }

  function clearFieldError(el) {
    el.textContent = "";
    el.hidden = true;
  }

  function showFormError(message, showRetry = false) {
    errorMessageEl.textContent = message;
    errorBox.hidden = false;
    retryBtn.hidden = !showRetry;
  }

  function clearFormError() {
    errorMessageEl.textContent = "";
    errorBox.hidden = true;
    retryBtn.hidden = true;
  }

  function updateAnalyzeButton() {
    const hasResume = Boolean(selectedResume);
    const hasJd = Boolean(selectedJdFile) || jdTextarea.value.trim().length > 0;
    analyzeBtn.disabled = isSubmitting || !hasResume || !hasJd;
  }

  function applyResumeFile(file) {
    clearFieldError(resumeErrorEl);
    clearFormError();
    if (!file) return;

    const ext = getExtension(file.name);
    if (!ALLOWED_RESUME_EXTENSIONS.includes(ext)) {
      resumeInput.value = "";
      showFieldError(resumeErrorEl, strings.invalidResumeFormat);
      return;
    }

    if (file.size > MAX_UPLOAD_BYTES) {
      resumeInput.value = "";
      showFieldError(resumeErrorEl, strings.fileTooLarge);
      return;
    }

    selectedResume = file;
    if (resumeFileBadge) resumeFileBadge.textContent = formatExtBadge(file.name);
    resumeFileName.textContent = file.name;
    resumeFileSize.textContent = formatBytes(file.size);
    resumeEmptyState.hidden = true;
    resumeSelectedState.hidden = false;
    resumeDropzone.classList.add("has-file");
    updateAnalyzeButton();
  }

  function clearResumeFile() {
    selectedResume = null;
    resumeInput.value = "";
    resumeFileName.textContent = "";
    resumeFileSize.textContent = "";
    resumeEmptyState.hidden = false;
    resumeSelectedState.hidden = true;
    resumeDropzone.classList.remove("has-file");
    clearFieldError(resumeErrorEl);
    updateAnalyzeButton();
  }

  function applyJdFile(file) {
    clearFieldError(jdErrorEl);
    clearFormError();
    if (!file) return;

    const ext = getExtension(file.name);
    if (!ALLOWED_JD_EXTENSIONS.includes(ext)) {
      jdFileInput.value = "";
      showFieldError(jdErrorEl, strings.invalidJdFormat);
      return;
    }

    if (file.size > MAX_UPLOAD_BYTES) {
      jdFileInput.value = "";
      showFieldError(jdErrorEl, strings.fileTooLarge);
      return;
    }

    selectedJdFile = file;
    if (jdFileBadge) jdFileBadge.textContent = formatExtBadge(file.name);
    jdFileName.textContent = file.name;
    jdFileSize.textContent = formatBytes(file.size);
    jdFileChip.hidden = false;
    jdTextarea.disabled = true;
    jdDisabledNote.hidden = false;
    updateJdWordCount();
    updateAnalyzeButton();
  }

  function clearJdFile() {
    selectedJdFile = null;
    jdFileInput.value = "";
    jdFileName.textContent = "";
    jdFileSize.textContent = "";
    jdFileChip.hidden = true;
    jdTextarea.disabled = false;
    jdDisabledNote.hidden = true;
    clearFieldError(jdErrorEl);
    updateJdWordCount();
    updateAnalyzeButton();
  }

  function buildFormData() {
    const fd = new FormData();
    fd.append("audience", getAudience());
    if (selectedResume) {
      fd.append("resume_file", selectedResume);
    }
    if (selectedJdFile) {
      fd.append("jd_file", selectedJdFile);
    } else {
      fd.append("jd_text", jdTextarea.value.trim());
    }
    return fd;
  }

  async function handleSubmit() {
    if (isSubmitting) return;
    clearFieldError(resumeErrorEl);
    clearFieldError(jdErrorEl);
    clearFormError();

    if (!selectedResume) {
      showFieldError(resumeErrorEl, strings.resumeMissing);
      return;
    }
    if (!selectedJdFile && !jdTextarea.value.trim()) {
      showFieldError(jdErrorEl, strings.jdMissing);
      return;
    }

    await onSubmit(buildFormData());
  }

  // Event bindings: Resume
  resumeChooseBtn.addEventListener("click", () => resumeInput.click());
  resumeInput.addEventListener("change", () => {
    const file = resumeInput.files && resumeInput.files[0];
    if (file) applyResumeFile(file);
  });
  resumeRemoveBtn.addEventListener("click", clearResumeFile);

  // Drag and drop on resume zone
  ["dragenter", "dragover"].forEach((evtName) => {
    resumeDropzone.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      resumeDropzone.classList.add("is-dragover");
    });
  });
  ["dragleave", "drop"].forEach((evtName) => {
    resumeDropzone.addEventListener(evtName, (e) => {
      e.preventDefault();
      e.stopPropagation();
      resumeDropzone.classList.remove("is-dragover");
    });
  });
  resumeDropzone.addEventListener("drop", (e) => {
    const files = e.dataTransfer && e.dataTransfer.files;
    if (files && files.length > 0) {
      applyResumeFile(files[0]);
    }
  });

  // Event bindings: Job Description
  jdTextarea.addEventListener("input", () => {
    if (jdTextarea.value.trim().length > 0) {
      clearFieldError(jdErrorEl);
      clearFormError();
    }
    updateJdWordCount();
    updateAnalyzeButton();
  });
  jdAttachBtn.addEventListener("click", () => jdFileInput.click());
  jdFileInput.addEventListener("change", () => {
    const file = jdFileInput.files && jdFileInput.files[0];
    if (file) applyJdFile(file);
  });
  jdFileRemoveBtn.addEventListener("click", clearJdFile);

  // Submit & Retry
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    handleSubmit();
  });
  retryBtn.addEventListener("click", () => {
    handleSubmit();
  });

  updateAnalyzeButton();

  return {
    setSubmitting(active) {
      isSubmitting = active;
      analyzeBtn.textContent = active ? strings.analyzing : strings.analyze;
      analyzeBtn.setAttribute("aria-busy", active ? "true" : "false");
      updateAnalyzeButton();
    },
    setSlowNotice(visible) {
      slowNoticeEl.textContent = visible ? strings.slowNotice : "";
      slowNoticeEl.hidden = !visible;
    },
    showApiError(apiError) {
      const code = apiError && apiError.code;
      const message = (apiError && apiError.message) || strings.genericError;
      if (code === "INVALID_RESUME_FORMAT" || code === "NOT_A_RESUME" || code === "RESUME_MISSING") {
        showFieldError(resumeErrorEl, message);
      } else if (code === "INVALID_JD_FORMAT" || code === "NOT_A_JD" || code === "JD_MISSING" || code === "OFF_TOPIC") {
        showFieldError(jdErrorEl, message);
      } else {
        showFormError(message, Boolean(apiError && apiError.retryable));
      }
    },
    clearErrors() {
      clearFieldError(resumeErrorEl);
      clearFieldError(jdErrorEl);
      clearFormError();
    },
    reset() {
      clearResumeFile();
      clearJdFile();
      jdTextarea.value = "";
      clearFormError();
      this.setSlowNotice(false);
      updateJdWordCount();
      updateAnalyzeButton();
    },
  };
}
