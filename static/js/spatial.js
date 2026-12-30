(function () {
  var root = document.documentElement;
  var toggleBtn = document.getElementById("themeToggle");
  var themeIcon = document.getElementById("themeIcon");

  function syncIcon() {
    if (!themeIcon) return;
    var isDark = root.getAttribute("data-theme") === "dark";
    themeIcon.className = isDark ? "bi bi-sun-fill" : "bi bi-moon-fill";
  }

  syncIcon();

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("bh_theme", next); } catch (e) {}
      syncIcon();
    });
  }

  var searchFocusBtn = document.getElementById("dockSearchBtn");
  if (searchFocusBtn) {
    searchFocusBtn.addEventListener("click", function (e) {
      var input = document.getElementById("heroSearchInput");
      if (input) {
        e.preventDefault();
        input.scrollIntoView({ behavior: "smooth", block: "center" });
        setTimeout(function () { input.focus(); }, 280);
      }
    });
  }

  var spot = document.getElementById("bgSpotlight");
  if (spot && window.matchMedia("(pointer: fine)").matches) {
    window.addEventListener("mousemove", function (e) {
      spot.style.setProperty("--mx", e.clientX + "px");
      spot.style.setProperty("--my", e.clientY + "px");
    }, { passive: true });
  }

  var items = document.querySelectorAll(".bh-reveal");
  if ("IntersectionObserver" in window && items.length) {
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          obs.unobserve(entry.target);
        }
      });
    }, { threshold: 0.08 });
    items.forEach(function (el) { obs.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add("is-visible"); });
  }
})();
