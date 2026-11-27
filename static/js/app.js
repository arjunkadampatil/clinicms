(function () {
  "use strict";

  const root = document.documentElement;

  document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const dark = root.classList.toggle("dark");
      try {
        localStorage.setItem("theme", dark ? "dark" : "light");
      } catch (e) {}
      document.dispatchEvent(new CustomEvent("themechange", { detail: { dark } }));
    });
  });

  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  const openBtn = document.querySelector("[data-sidebar-open]");
  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("-translate-x-full", !open);
    backdrop.classList.toggle("hidden", !open);
    if (openBtn) openBtn.setAttribute("aria-expanded", String(open));
    if (open) sidebar.querySelector("a, button")?.focus();
  }
  openBtn?.addEventListener("click", () => setSidebar(true));
  document.querySelector("[data-sidebar-close]")?.addEventListener("click", () => setSidebar(false));
  backdrop?.addEventListener("click", () => setSidebar(false));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setSidebar(false);
  });

  function dismiss(toast) {
    toast.style.transition = "opacity .2s, transform .2s";
    toast.style.opacity = "0";
    toast.style.transform = "translateY(-4px)";
    setTimeout(() => toast.remove(), 200);
  }
  document.querySelectorAll(".toast").forEach((toast, i) => {
    toast.querySelector(".toast-close")?.addEventListener("click", () => dismiss(toast));
    setTimeout(() => dismiss(toast), 5000 + i * 600);
  });

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    });
  });

  document.querySelectorAll("[data-demo-login]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const form = document.getElementById("login-form");
      form.querySelector("[name=username]").value = btn.dataset.username;
      form.querySelector("[name=password]").value = btn.dataset.password;
      form.requestSubmit();
    });
  });

  document.querySelectorAll("form[data-autosubmit] select, form[data-autosubmit] input[type=date]").forEach((el) => {
    el.addEventListener("change", () => el.form.requestSubmit());
  });

  window.ClinicCharts = {
    palette() {
      const dark = root.classList.contains("dark");
      return {
        dark,
        primary: dark ? "#7B83F6" : "#4F46E5",
        accent: dark ? "#06AFCC" : "#0891B2",
        grid: dark ? "rgba(148,163,184,.12)" : "rgba(15,23,42,.06)",
        text: dark ? "#94A3B8" : "#64748B",
        surface: dark ? "#0F172A" : "#FFFFFF",
      };
    },
  };
})();
