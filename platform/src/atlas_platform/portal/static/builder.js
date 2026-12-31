// Live creative preview and policy checklist. Posts the form to the same server renderer that the
// page used for its first paint, so the preview is always the site's real markup.
(function () {
  var form = document.getElementById("creative-form");
  if (!form || !window.fetch) return;
  var token = document.querySelector('meta[name="csrf-token"]').content;
  var list = document.getElementById("checklist");
  var status = document.getElementById("checks-status");
  var grid = document.getElementById("previews");
  var timer = null, seq = 0;

  function mark(c) { return c.ok === true ? "Pass" : c.ok === false ? "Fix" : "Note"; }
  function paintChecklist(items, ready) {
    list.textContent = "";
    items.forEach(function (c) {
      var li = document.createElement("li");
      li.className = c.ok === true ? "ok" : c.ok === false ? "bad" : "";
      var m = document.createElement("span"); m.className = "mark"; m.textContent = mark(c);
      var body = document.createElement("span");
      var strong = document.createElement("strong"); strong.textContent = c.label;
      var detail = document.createElement("span"); detail.className = "muted"; detail.textContent = c.detail;
      body.appendChild(strong); body.appendChild(document.createElement("br")); body.appendChild(detail);
      li.appendChild(m); li.appendChild(body); list.appendChild(li);
    });
    status.textContent = ready ? "All required checks pass." : "Some required checks are not met yet.";
  }
  function paintPreviews(items) {
    grid.textContent = "";
    items.forEach(function (p) {
      var cell = document.createElement("div");
      cell.className = "pvcell" + (p.slot === "strip" || p.slot === "band" ? " wide" : "");
      var h = document.createElement("h3"); h.textContent = p.label;
      var box = document.createElement("div"); box.className = "pv"; box.setAttribute("inert", "");
      box.innerHTML = p.html; // markup built and escaped by the server (portal/render.py)
      cell.appendChild(h); cell.appendChild(box); grid.appendChild(cell);
    });
  }
  function refresh() {
    var mine = ++seq;
    var data = new FormData(form);
    fetch(form.dataset.preview, { method: "POST", body: data, headers: { "X-CSRF-Token": token }, credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then(function (j) { if (mine !== seq) return; paintChecklist(j.checklist, j.ready); paintPreviews(j.previews); })
      .catch(function () { status.textContent = "The live check is unavailable; save the draft and the checklist reloads."; });
  }
  function later() { clearTimeout(timer); timer = setTimeout(refresh, 350); }
  form.addEventListener("input", later);
  form.addEventListener("change", later);
})();
