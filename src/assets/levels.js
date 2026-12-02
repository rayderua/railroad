// Level calculator, client-side. Data (exp per level, region unlocks) is embedded in the
// page as JSON; experience in the game restarts from zero at every level up.
(function () {
  const data = JSON.parse(document.getElementById("rr-data").textContent);
  const exp = data.exp;                 // exp[i] = experience to go from level i+1 to i+2
  const reached = [0, 0];               // reached[L] = total experience from level 1 to level L
  for (let lv = 1; lv <= data.max; lv++) reached[lv + 1] = reached[lv] + (exp[lv - 1] || 0);

  const level = document.getElementById("c-level");
  const inLevel = document.getElementById("c-exp");
  const target = document.getElementById("c-target");
  const need = document.getElementById("c-need");
  const from = document.getElementById("c-from");
  const bar = document.getElementById("c-bar");
  const progress = document.getElementById("c-progress");

  const n = (x) => Math.round(x).toLocaleString("en-US").replace(/,/g, " ");
  const total = (lv, within) => (reached[lv] || 0) + (within || 0);

  const T = window.RRI18N || {};
  const fmt = (tpl, vals) => String(tpl).replace(/%\((\w+)\)s/g, (_, k) => vals[k]);

  function recompute() {
    let lv = Math.max(1, Math.min(parseInt(level.value, 10) || 1, data.max));
    const levelExp = exp[lv - 1] || 0;
    let within = Math.max(0, Math.min(parseInt(inLevel.value, 10) || 0, levelExp));
    let tgt = Math.max(lv, Math.min(parseInt(target.value, 10) || lv, data.max));

    const remaining = Math.max(0, total(tgt) - total(lv, within));
    need.textContent = fmt(T.exp_n || "%(n)s exp", {n: n(remaining)});
    from.textContent = fmt(T.from_to || "from level %(a)s to level %(b)s", {a: lv, b: tgt});

    const pct = levelExp ? (within * 100 / levelExp) : 0;
    bar.style.width = pct.toFixed(1) + "%";
    progress.textContent = fmt(T.in_level || "%(done)s / %(total)s exp in level %(lvl)s",
                               {done: n(within), total: n(levelExp), lvl: lv});

    document.querySelectorAll("tr[data-level]").forEach((row) => {
      const at = parseInt(row.dataset.level, 10);
      const cell = row.querySelector(".rr-reach");
      const left = total(at) - total(lv, within);
      cell.innerHTML = left <= 0
        ? '<span class="text-success">' + (T.reached || "reached") + '</span>' : n(left);
    });
  }

  [level, inLevel, target].forEach((el) => el.addEventListener("input", recompute));
  recompute();
})();
