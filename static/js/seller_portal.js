(function () {
  window.addSpecRow = function (keyVal, valVal) {
    var list = document.getElementById("specRowsList");
    if (!list) return;
    var row = document.createElement("div");
    row.className = "bh-spec-row";
    row.innerHTML =
      '<input type="text" name="spec_key" placeholder="Spec name (e.g. Color)" value="">' +
      '<input type="text" name="spec_val" placeholder="Value (e.g. Matte Black)" value="">' +
      '<button type="button" class="bh-btn-sm bh-btn-sm-danger" onclick="this.parentElement.remove()" title="Remove row">' +
      '<i class="bi bi-x-lg"></i></button>';
    var inputs = row.querySelectorAll("input");
    if (keyVal) inputs[0].value = keyVal;
    if (valVal) inputs[1].value = valVal;
    list.appendChild(row);
  };

  document.addEventListener("change", function (e) {
    var inp = e.target;
    if (!inp || inp.type !== "file") return;
    var outId = inp.getAttribute("data-preview-target");
    if (!outId) return;
    var out = document.getElementById(outId);
    if (!out) return;
    if (!inp.files || !inp.files.length) {
      out.textContent = "No files chosen yet";
      return;
    }
    var names = [];
    for (var i = 0; i < inp.files.length; i++) {
      names.push(inp.files[i].name);
    }
    out.textContent = inp.files.length + " file(s) selected: " + names.join(", ");
  });
})();
