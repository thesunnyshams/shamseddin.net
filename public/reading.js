/* Upgrades the plain Bowcast sentence with a live number. The page is already
   correct without this file: the sentence ships complete, and on any failure,
   timeout or missing probability it is left exactly as it was. Never write a
   fallback number into the slot where a real one belongs.

   /api/now is CORS-enabled and edge-cached by Bowcast. nowProb is the chance
   for the current hour; cities without one (nowIsProb false) carry only a
   conditions score, which is a different scale, so they are left out. */
(function () {
  var line = document.getElementById("reading");
  if (!line || !window.fetch) return;

  var controller = new AbortController();
  var budget = setTimeout(function () { controller.abort(); }, 10000);

  fetch("https://bowcast.app/api/now", { signal: controller.signal, headers: { accept: "application/json" } })
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
    .then(function (json) {
      var made = Date.parse(json.generatedAt);
      var age = Date.now() - made;
      if (!isFinite(made) || age > 2 * 60 * 60 * 1000 || age < -5 * 60 * 1000) return;

      var cities = (json.cities || []).filter(function (c) {
        return c.nowIsProb && isFinite(c.nowProb) && c.nowProb >= 0 && c.nowProb <= 100;
      });
      if (!cities.length) return;
      var best = cities.reduce(function (a, b) { return b.nowProb > a.nowProb ? b : a; });
      if (!(best.nowProb > 0)) return;

      var link = document.createElement("a");
      link.href = "https://bowcast.app/now/";
      link.textContent = "bowcast.app/now";
      var time = new Date(made).toISOString().slice(11, 16);
      line.replaceChildren(
        "Highest chance of a rainbow right now: " + Math.round(best.nowProb) + "% in " + best.name +
          ", out of " + cities.length + " cities with a forecast at " + time + " UTC. The full list is at ",
        link,
        "."
      );
      /* The line changed length, so tell motion.js to re-measure its triggers. */
      document.dispatchEvent(new CustomEvent("layout:changed"));
    })
    .catch(function () {})
    .finally(function () { clearTimeout(budget); });
})();
