(function () {
  var hero = document.getElementById("bhHeroSlideshow");
  if (!hero) return;

  var pedestalSlides = Array.prototype.slice.call(hero.querySelectorAll(".bh-pedestal-slide"));
  var cardSlides = Array.prototype.slice.call(hero.querySelectorAll(".bh-spotlight-slide"));
  var dots = Array.prototype.slice.call(hero.querySelectorAll(".bh-slide-dot"));
  var counter = document.getElementById("bhSlideCounter");
  var reasonPill = document.getElementById("bhSlideReason");
  var prevBtn = document.getElementById("bhSlidePrev");
  var nextBtn = document.getElementById("bhSlideNext");

  var total = cardSlides.length;
  if (total <= 1) return;

  var INTERVAL_MS = 4500;
  var current = 0;
  var timer = null;
  var hoveredOrFocused = false;
  var prefersReduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function syncReason(idx) {
    var activeCard = cardSlides[idx];
    if (!activeCard || !reasonPill) return;
    var label = activeCard.getAttribute("data-reason") || "Fresh Pick";
    var icon = activeCard.getAttribute("data-icon") || "bi-stars";
    var tone = activeCard.getAttribute("data-tone") || "default";

    reasonPill.className = "bh-reason-pill is-" + tone;
    reasonPill.textContent = "";
    var iEl = document.createElement("i");
    iEl.className = "bi " + icon;
    reasonPill.appendChild(iEl);
    var span = document.createElement("span");
    span.textContent = label;
    reasonPill.appendChild(span);
  }

  function restartDotProgress(idx) {
    dots.forEach(function (dot, i) {
      var active = i === idx;
      dot.classList.toggle("is-active", active);
      dot.setAttribute("aria-selected", active ? "true" : "false");
      if (active) {
        var bar = dot.querySelector("span");
        if (bar) {
          bar.style.animation = "none";
          void bar.offsetWidth;
          bar.style.animation = "";
        }
      }
    });
  }

  function goTo(index) {
    var prev = current;
    var next = ((index % total) + total) % total;
    if (next === prev) {
      restartDotProgress(next);
      return;
    }

    pedestalSlides.forEach(function (el, i) {
      el.classList.toggle("is-active", i === next);
      el.classList.toggle("is-prev", i === prev);
      el.setAttribute("aria-hidden", i === next ? "false" : "true");
    });

    cardSlides.forEach(function (el, i) {
      el.classList.toggle("is-active", i === next);
      el.setAttribute("aria-hidden", i === next ? "false" : "true");
    });

    current = next;
    if (counter) counter.textContent = (next + 1) + " / " + total;
    syncReason(next);
    restartDotProgress(next);
  }

  function stopTimer() {
    if (timer) {
      clearInterval(timer);
      timer = null;
    }
  }

  function startTimer() {
    stopTimer();
    if (prefersReduced || hoveredOrFocused || document.hidden) {
      hero.classList.add("is-paused");
      return;
    }
    hero.classList.remove("is-paused");
    timer = setInterval(function () {
      goTo(current + 1);
    }, INTERVAL_MS);
  }

  if (prevBtn) {
    prevBtn.addEventListener("click", function () {
      goTo(current - 1);
      startTimer();
    });
  }

  if (nextBtn) {
    nextBtn.addEventListener("click", function () {
      goTo(current + 1);
      startTimer();
    });
  }

  dots.forEach(function (dot, i) {
    dot.addEventListener("click", function () {
      goTo(i);
      startTimer();
    });
  });

  hero.addEventListener("mouseenter", function () {
    hoveredOrFocused = true;
    stopTimer();
    hero.classList.add("is-paused");
  });

  hero.addEventListener("mouseleave", function () {
    hoveredOrFocused = false;
    startTimer();
  });

  hero.addEventListener("focusin", function () {
    hoveredOrFocused = true;
    stopTimer();
    hero.classList.add("is-paused");
  });

  hero.addEventListener("focusout", function (e) {
    if (!hero.contains(e.relatedTarget)) {
      hoveredOrFocused = false;
      startTimer();
    }
  });

  hero.addEventListener("keydown", function (e) {
    if (e.target && (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA")) return;
    if (e.key === "ArrowLeft") {
      goTo(current - 1);
      startTimer();
    } else if (e.key === "ArrowRight") {
      goTo(current + 1);
      startTimer();
    }
  });

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) {
      stopTimer();
      hero.classList.add("is-paused");
    } else {
      startTimer();
    }
  });

  // Touch swipe on mobile
  var touchX = 0;
  var touchY = 0;
  hero.addEventListener("touchstart", function (e) {
    if (!e.touches || !e.touches.length) return;
    touchX = e.touches[0].clientX;
    touchY = e.touches[0].clientY;
  }, { passive: true });

  hero.addEventListener("touchend", function (e) {
    if (!e.changedTouches || !e.changedTouches.length) return;
    var dx = e.changedTouches[0].clientX - touchX;
    var dy = e.changedTouches[0].clientY - touchY;
    if (Math.abs(dx) > 45 && Math.abs(dy) < 40) {
      goTo(dx < 0 ? current + 1 : current - 1);
      startTimer();
    }
  }, { passive: true });

  syncReason(0);
  restartDotProgress(0);
  startTimer();
})();
