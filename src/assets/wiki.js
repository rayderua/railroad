// Shared behaviour for the static wiki.

// Open a collapsed <details> that a "#id" link points at (the task graph, a building).
function openFromHash() {
  const target = location.hash && document.getElementById(location.hash.slice(1));
  if (target && target.tagName === "DETAILS") target.open = true;
}
window.addEventListener("hashchange", openFromHash);
openFromHash();
