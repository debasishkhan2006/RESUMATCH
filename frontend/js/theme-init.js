(function () {
  var theme = "light";
  try {
    var saved = window.localStorage.getItem("theme");
    if (saved === "light" || saved === "dark") {
      theme = saved;
    } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      theme = "dark";
    }
  } catch (e) {
    // Ignore storage access errors.
  }
  document.documentElement.setAttribute("data-theme", theme);
})();
