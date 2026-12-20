import { APP_NAME, SLOW_NOTICE_DELAY_MS } from "./config.js";
import { pingServerHealth, submitAnalysis } from "./api.js";
import { initTheme } from "./theme.js";
import { createFormController } from "./form.js";
import { createReportView } from "./report.js";

function bootstrap() {
  document.title = APP_NAME;
  const brandEl = document.getElementById("app-brand");
  if (brandEl) brandEl.textContent = APP_NAME;

  initTheme();

  const wakeupEl = document.getElementById("wakeup-notice");
  pingServerHealth(wakeupEl);

  const reportView = createReportView();

  const formController = createFormController({
    async onSubmit(formData) {
      formController.setSubmitting(true);
      formController.clearErrors();
      formController.setSlowNotice(false);

      const slowTimer = window.setTimeout(() => {
        formController.setSlowNotice(true);
      }, SLOW_NOTICE_DELAY_MS);

      try {
        const report = await submitAnalysis(formData);
        reportView.render(report);
      } catch (err) {
        formController.showApiError(err);
      } finally {
        window.clearTimeout(slowTimer);
        formController.setSlowNotice(false);
        formController.setSubmitting(false);
      }
    },
  });

  const printBtn = document.getElementById("print-btn");
  if (printBtn) {
    printBtn.addEventListener("click", () => {
      window.print();
    });
  }

  const resetBtn = document.getElementById("reset-btn");
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      formController.reset();
      reportView.clear();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  }
}

bootstrap();
