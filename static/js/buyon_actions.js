(function () {
  var toastTimer = null;

  function showToast(msg, cartUrl, isError) {
    var el = document.getElementById("bhToast");
    if (!el) return;
    el.innerHTML = "";
    var span = document.createElement("span");
    span.textContent = msg;
    el.appendChild(span);
    if (cartUrl && !isError) {
      var link = document.createElement("a");
      link.href = cartUrl;
      link.className = "bh-toast-link";
      link.textContent = "View Cart \u2192";
      el.appendChild(link);
    }
    el.className = "bh-toast is-open" + (isError ? " is-error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      el.classList.remove("is-open");
    }, 3200);
  }

  function updateLikeUI(productId, liked, likeCount) {
    document.querySelectorAll('.js-like-form[data-product-id="' + productId + '"]').forEach(function (form) {
      var btn = form.querySelector("button");
      if (!btn) return;
      btn.classList.toggle("is-liked", liked);
      btn.setAttribute("aria-pressed", liked ? "true" : "false");
      btn.title = liked ? "Remove from Liked" : "Like product";
      var icon = btn.querySelector("i");
      if (icon) {
        icon.className = liked ? "bi bi-heart-fill" : "bi bi-heart";
      }
      var label = btn.querySelector(".js-like-label");
      if (label) {
        label.textContent = liked ? "Liked" : "Like";
      }
      if (!liked && form.getAttribute("data-remove-on-unlike") === "1") {
        var card = form.closest(".bh-card");
        if (card) {
          card.style.opacity = "0";
          card.style.transform = "scale(0.95)";
          setTimeout(function () {
            card.remove();
            if (!document.querySelector(".bh-wishlist-grid .bh-card")) {
              window.location.reload();
            }
          }, 220);
        }
      }
    });

    var badge = document.getElementById("dockLikeBadge");
    if (badge) {
      badge.textContent = likeCount;
      badge.style.display = likeCount > 0 ? "inline-flex" : "none";
    }
  }

  function updateCartBadge(count) {
    var badge = document.getElementById("navCartBadge");
    if (badge) {
      badge.textContent = count;
      badge.style.display = count > 0 ? "inline-flex" : "none";
    }
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!(form instanceof HTMLFormElement)) return;

    if (form.classList.contains("js-like-form")) {
      e.preventDefault();
      var fd = new FormData(form);
      var csrf = fd.get("csrfmiddlewaretoken") || "";
      fetch(form.action, {
        method: "POST",
        body: fd,
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": csrf
        }
      })
        .then(function (r) { return r.json(); })
        .then(function (data) {
          if (data && data.ok) {
            updateLikeUI(data.product_id, data.liked, data.like_count);
            showToast(data.message, null, false);
          } else {
            showToast((data && data.message) || "Could not update liked items.", null, true);
          }
        })
        .catch(function () {
          form.submit();
        });
    } else if (form.classList.contains("js-cart-form")) {
      e.preventDefault();
      var fd2 = new FormData(form);
      var csrf2 = fd2.get("csrfmiddlewaretoken") || "";
      fetch(form.action, {
        method: "POST",
        body: fd2,
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": csrf2
        }
      })
        .then(function (r) { return r.json().then(function (j) { return { status: r.status, data: j }; }); })
        .then(function (res) {
          if (res.data && res.data.ok) {
            updateCartBadge(res.data.cart_count);
            showToast(res.data.message, res.data.cart_url, false);
          } else {
            showToast((res.data && res.data.message) || "Could not add to cart.", null, true);
          }
        })
        .catch(function () {
          form.submit();
        });
    }
  });
})();
