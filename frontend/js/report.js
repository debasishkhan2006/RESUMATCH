import { strings } from "./strings.js";

function bandClassForScore(score) {
  if (score >= 80) return "band-strong";
  if (score >= 60) return "band-good";
  if (score >= 40) return "band-partial";
  return "band-not-fit";
}

function clearElement(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

export function createReportView() {
  const section = document.getElementById("report-section");
  const heading = document.getElementById("report-heading");
  const metaEl = document.getElementById("report-meta");
  const ocrNoteEl = document.getElementById("report-ocr-note");

  const scoreValueEl = document.getElementById("score-value");
  const verdictBadgeEl = document.getElementById("verdict-badge");
  const progressbarEl = document.getElementById("score-progressbar");
  const scoreBarFillEl = document.getElementById("score-bar-fill");
  const subscoresListEl = document.getElementById("subscores-list");

  const matchedCountEl = document.getElementById("matched-count");
  const matchedHintEl = document.getElementById("matched-hint");
  const matchedContainer = document.getElementById("matched-skills-container");
  const missingCountEl = document.getElementById("missing-count");
  const missingLegend = document.getElementById("missing-legend");
  const missingContainer = document.getElementById("missing-skills-container");
  const weaknessesCountEl = document.getElementById("weaknesses-count");
  const weaknessesContainer = document.getElementById("weaknesses-container");
  const verdictSummaryEl = document.getElementById("verdict-summary");
  const verdictRecommendationEl = document.getElementById("verdict-recommendation");

  const BAND_CLASSES = ["band-strong", "band-good", "band-partial", "band-not-fit"];

  function renderSubscores(subScores) {
    clearElement(subscoresListEl);
    if (!subScores) return;

    const keys = [
      "skills_match",
      "experience_relevance",
      "education_certifications",
      "projects_achievements",
    ];

    keys.forEach((key) => {
      const value = Math.max(0, Math.min(100, Number(subScores[key]) || 0));
      const row = document.createElement("div");
      row.className = "subscore-row";

      const label = document.createElement("span");
      label.className = "subscore-label";
      label.textContent = strings.subscoreLabels[key] || key;

      const track = document.createElement("div");
      track.className = "subscore-track";

      const fill = document.createElement("div");
      fill.className = "subscore-fill";
      fill.style.width = `${value}%`;
      track.appendChild(fill);

      const num = document.createElement("span");
      num.className = "subscore-num";
      num.textContent = `${value}%`;

      row.appendChild(label);
      row.appendChild(track);
      row.appendChild(num);
      subscoresListEl.appendChild(row);
    });
  }

  function setCount(el, count) {
    if (!el) return;
    el.textContent = String(count);
    el.hidden = count === 0;
  }

  function renderMatchedSkills(skills) {
    clearElement(matchedContainer);
    const list = Array.isArray(skills) ? skills : [];
    setCount(matchedCountEl, list.length);
    if (matchedHintEl) matchedHintEl.hidden = list.length === 0;
    if (list.length === 0) {
      const empty = document.createElement("p");
      empty.className = "empty-line";
      empty.textContent = strings.noMatchedSkills;
      matchedContainer.appendChild(empty);
      return;
    }

    list.forEach((item) => {
      const details = document.createElement("details");
      details.className = "skill-item-details";

      const summary = document.createElement("summary");
      summary.className = "skill-tag skill-tag-matched";
      summary.textContent = item.skill || "";
      if (item.evidence) {
        summary.title = item.evidence;
      }

      details.appendChild(summary);

      if (item.evidence) {
        const evidence = document.createElement("p");
        evidence.className = "skill-evidence";
        evidence.textContent = item.evidence;
        details.appendChild(evidence);
      }

      matchedContainer.appendChild(details);
    });
  }

  function renderMissingSkills(skills) {
    clearElement(missingContainer);
    const list = Array.isArray(skills) ? skills : [];
    setCount(missingCountEl, list.length);
    if (list.length === 0) {
      missingLegend.hidden = true;
      const empty = document.createElement("p");
      empty.className = "empty-line";
      empty.textContent = strings.noMissingSkills;
      missingContainer.appendChild(empty);
      return;
    }

    missingLegend.hidden = false;
    list.forEach((item) => {
      const tag = document.createElement("span");
      const isPreferred = item.importance === "preferred";
      tag.className = isPreferred
        ? "skill-tag skill-tag-preferred"
        : "skill-tag skill-tag-required";
      tag.textContent = item.skill || "";
      tag.title = isPreferred ? "Preferred" : "Required";
      missingContainer.appendChild(tag);
    });
  }

  function renderWeaknesses(weaknesses) {
    clearElement(weaknessesContainer);
    const items = Array.isArray(weaknesses) ? weaknesses : [];
    setCount(weaknessesCountEl, items.length);
    if (items.length === 0) {
      const empty = document.createElement("p");
      empty.className = "empty-line";
      empty.textContent = strings.noWeaknesses;
      weaknessesContainer.appendChild(empty);
      return;
    }

    const list = document.createElement("ul");
    list.className = "weaknesses-list";
    items.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      list.appendChild(li);
    });
    weaknessesContainer.appendChild(list);
  }

  return {
    render(report) {
      // Header line: candidate name · job title (and company if found).
      const roleParts = [];
      if (report.job_title) {
        roleParts.push(report.company ? `${report.job_title} at ${report.company}` : report.job_title);
      } else if (report.company) {
        roleParts.push(report.company);
      }
      const metaParts = [];
      if (report.candidate_name) metaParts.push(report.candidate_name);
      if (roleParts.length > 0) metaParts.push(roleParts.join(" "));

      if (metaParts.length > 0) {
        metaEl.textContent = metaParts.join(" · ");
        metaEl.hidden = false;
      } else {
        metaEl.textContent = "";
        metaEl.hidden = true;
      }

      // OCR notice
      const ocrUsed = report.ocr_used && (report.ocr_used.resume || report.ocr_used.jd);
      if (ocrUsed) {
        ocrNoteEl.textContent = strings.ocrNote;
        ocrNoteEl.hidden = false;
      } else {
        ocrNoteEl.textContent = "";
        ocrNoteEl.hidden = true;
      }

      // Score & band
      const score = Math.max(0, Math.min(100, Number(report.score) || 0));
      const bandClass = bandClassForScore(score);

      scoreValueEl.textContent = `${score}%`;
      verdictBadgeEl.textContent = report.verdict_label || "Not a Fit";
      progressbarEl.setAttribute("aria-valuenow", String(score));

      BAND_CLASSES.forEach((cls) => {
        verdictBadgeEl.classList.remove(cls);
        scoreBarFillEl.classList.remove(cls);
      });
      verdictBadgeEl.classList.add(bandClass);
      scoreBarFillEl.classList.add(bandClass);
      scoreBarFillEl.style.width = `${score}%`;

      // Collapse subscores breakdown by default on each new report.
      const detailsEl = section.querySelector(".subscores-details");
      if (detailsEl) detailsEl.open = false;
      renderSubscores(report.sub_scores);

      // Lists
      renderMatchedSkills(report.matched_skills);
      renderMissingSkills(report.missing_skills);
      renderWeaknesses(report.weaknesses);

      // Final verdict
      const verdict = report.verdict || {};
      verdictSummaryEl.textContent = verdict.summary || "";
      verdictRecommendationEl.textContent = verdict.recommendation || "";
      verdictRecommendationEl.hidden = !verdict.recommendation;

      section.hidden = false;
      section.scrollIntoView({ behavior: "smooth", block: "start" });
      heading.focus({ preventScroll: true });
    },
    clear() {
      section.hidden = true;
      metaEl.textContent = "";
      metaEl.hidden = true;
      ocrNoteEl.textContent = "";
      ocrNoteEl.hidden = true;
      scoreValueEl.textContent = "0%";
      scoreBarFillEl.style.width = "0%";
      setCount(matchedCountEl, 0);
      setCount(missingCountEl, 0);
      setCount(weaknessesCountEl, 0);
      if (matchedHintEl) matchedHintEl.hidden = true;
      clearElement(subscoresListEl);
      clearElement(matchedContainer);
      clearElement(missingContainer);
      clearElement(weaknessesContainer);
      verdictSummaryEl.textContent = "";
      verdictRecommendationEl.textContent = "";
    },
  };
}
