// Region task page: filter projects by level and resource, entirely client-side.
(function () {
  const level = document.getElementById("f-level");
  const resource = document.getElementById("f-resource");
  const reset = document.getElementById("f-reset");
  const noMatch = document.getElementById("no-match");
  const projects = [...document.querySelectorAll("#projects .rr-proj")];
  if (!projects.length) return;

  const T = window.RRI18N || {};
  const fmt = (tpl, vals) => String(tpl).replace(/%\((\w+)\)s/g, (_, k) => vals[k]);

  function apply() {
    const lvl = parseInt(level.value, 10);
    const res = resource.value;
    let shown = 0;
    for (const p of projects) {
      const usesResource = !res || (" " + p.dataset.resources + " ").includes(" " + res + " ");
      p.classList.toggle("d-none", !usesResource);
      if (!usesResource) continue;
      shown++;

      const locked = !isNaN(lvl) && parseInt(p.dataset.level, 10) > lvl;
      p.classList.toggle("rr-dim", locked);
      const badge = p.querySelector(".rr-badge");
      if (!isNaN(lvl)) {
        badge.classList.remove("d-none", "text-bg-secondary", "text-bg-success");
        badge.classList.add(locked ? "text-bg-secondary" : "text-bg-success");
        badge.textContent = locked
          ? fmt(T.opens_at || "opens at %(lvl)s", {lvl: p.dataset.level})
          : (T.open || "open");
      } else {
        badge.classList.add("d-none");
      }

      for (const row of p.querySelectorAll("tbody tr")) {
        const high = !isNaN(lvl) && parseInt(row.dataset.level, 10) > lvl;
        row.classList.toggle("rr-dim", high);
        row.classList.toggle("table-warning", res && row.dataset.resource === res);
      }
    }
    noMatch.classList.toggle("d-none", shown > 0);
  }

  level.addEventListener("input", apply);
  resource.addEventListener("change", apply);
  reset.addEventListener("click", () => { level.value = ""; resource.value = ""; apply(); });
})();
