/* Motion, driven by GSAP and ScrollTrigger (self-hosted in vendor/, so the site
   still makes no third-party request).

   Two jobs:

   1. The scroll reveals that reveal.js used to do, with real easing and a
      proper stagger instead of a CSS transition-delay ladder.
   2. The margin reticle: a scale down the open right field whose point tracks
      the reader's position in the document and whose fiducials light as their
      section comes up.

   Both are enhancements and neither is load-bearing. Content is visible by
   default in CSS, the reticle does not exist in the markup, and if GSAP fails
   to load this file returns immediately and the site is exactly what it was
   before: correct, complete, and still.

   prefers-reduced-motion skips all of it, including the reticle, because a
   point that slides is still motion whatever it reports. */

(function () {
  if (!window.gsap || !window.ScrollTrigger) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

  gsap.registerPlugin(ScrollTrigger);

  /* ---- reveals ----------------------------------------------------------- */

  /* Root cause of the "blank gaps while scrolling" bug: GSAP's default lag
     smoothing treats any frame gap over 500 ms as a hiccup and advances its
     clock by only 33 ms. On a throttled or busy tab (a visible tab can still
     run at a few frames a second) a 0.6 s tween with a 55 ms per-child
     stagger then took many seconds of wall time, so the reader was looking at
     text that was still fading in. Tweens now follow the wall clock, run as
     one unit per entry, and each one is force-completed if it overstays. */
  gsap.ticker.lagSmoothing(0);

  var DURATION = 0.4;
  var MAX_STAGGER_TOTAL = 0.16;
  var OVERSTAY_MS = 900;
  var viewport = function () { return window.innerHeight || document.documentElement.clientHeight; };

  var revealed = [];
  var tweens = [];

  /* Anything already on screen, or above it (a reload part-way down the page),
     is left alone: it is never hidden, so nothing the reader can see waits on
     an animation. Only content still below the fold is revealed. */
  function belowFold(node) {
    return node.getBoundingClientRect().top > viewport() * 0.92;
  }

  function reveal(items, trigger) {
    if (!items.length || !belowFold(trigger)) return;
    revealed = revealed.concat(items);
    var tween = gsap.from(items, {
      opacity: 0,
      y: 10,
      duration: DURATION,
      ease: "power3.out",
      stagger: items.length > 1 ? Math.min(0.04, MAX_STAGGER_TOTAL / (items.length - 1)) : 0,
      clearProps: "opacity,transform",
      scrollTrigger: {
        trigger: trigger,
        start: "top bottom+=60",
        once: true,
        onEnter: function () {
          window.setTimeout(function () { tween.progress(1); }, OVERSTAY_MS);
        }
      }
    });
    tweens.push(tween);
  }

  /* Everything the reveal touches is kept so a failure part-way through can be
     undone. gsap.from hides its targets the moment it is called; if the loop
     then threw, the page would be left with invisible sections and no way back.
     Clearing props is the difference between a degraded page and a blank one. */
  function restoreAll() {
    tweens.forEach(function (tween) { tween.kill(); });
    if (revealed.length) gsap.set(revealed, { clearProps: "all" });
  }

  try {
    document.querySelectorAll("[data-reveal-group]").forEach(function (group) {
      /* A whole entry, section or block arrives as one unit. Only the page
         header and footer, which are short, stagger their children. */
      var asUnit = !/^(HEADER|FOOTER)$/.test(group.tagName);
      var items = asUnit ? [group] : Array.prototype.filter.call(group.children, function (child) {
        return child.tagName !== "SCRIPT" && !child.hasAttribute("hidden");
      });
      reveal(items, group);
    });

    document.querySelectorAll("[data-reveal]").forEach(function (item) {
      if (item.closest("[data-reveal-group]")) return;
      reveal([item], item);
    });
  } catch (error) {
    restoreAll();
  }

  /* Trigger positions are measured once, at setup. Web fonts swapping in and
     reading.js writing its label both change layout afterwards, so positions
     go stale and reveals fire late. Refresh after fonts load, after the window
     load event, whenever a script announces a layout change, and whenever the
     document itself changes height. Debounced into one refresh. */
  var refreshTimer = 0;
  function scheduleRefresh() {
    window.clearTimeout(refreshTimer);
    refreshTimer = window.setTimeout(function () { ScrollTrigger.refresh(); }, 80);
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(scheduleRefresh);
  window.addEventListener("load", scheduleRefresh);
  document.addEventListener("layout:changed", scheduleRefresh);
  if (window.ResizeObserver) {
    var lastHeight = document.documentElement.scrollHeight;
    new ResizeObserver(function () {
      var height = document.documentElement.scrollHeight;
      if (Math.abs(height - lastHeight) < 2) return;
      lastHeight = height;
      scheduleRefresh();
    }).observe(document.body);
  }

  /* reveal.js carried a timed fallback in case its observer never answered.
     The same guarantee is needed here, for a different reason: GSAP hides its
     targets synchronously but restores them on a requestAnimationFrame ticker.
     If that ticker never runs, the page is left blank rather than merely
     unanimated. So if the ticker has barely advanced while the page has been
     visible, the reveal is abandoned and every target put back. Checked again
     on unhide, because a tab loaded in the background has a paused ticker and
     is the ordinary way to hit this. */
  function guardReveal() {
    if (document.hidden || !revealed.length) return;
    if (gsap.ticker.frame > 3) return;
    restoreAll();
  }
  window.setTimeout(guardReveal, 2500);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) window.setTimeout(guardReveal, 2500);
  });

  /* ---- the margin reticle ------------------------------------------------ */

  var sections = Array.prototype.filter.call(
    document.querySelectorAll("main section[aria-labelledby]"),
    function (section) {
      return !!document.getElementById(section.getAttribute("aria-labelledby"));
    }
  );
  if (!sections.length) return;

  var reticle = document.createElement("aside");
  reticle.className = "field-reticle";
  reticle.setAttribute("aria-hidden", "true");

  var track = document.createElement("div");
  track.className = "reticle-track";
  track.innerHTML =
    '<span class="reticle-rule"></span>' +
    '<span class="reticle-cap reticle-cap--start"></span>' +
    '<span class="reticle-cap reticle-cap--end"></span>' +
    '<span class="reticle-ticks"></span>';

  /* One fiducial per section, placed at the section's own share of the
     document rather than at an even spacing: the scale reports the shape of
     this page, not a decorative rhythm. */
  var marks = sections.map(function (section) {
    var mark = document.createElement("span");
    mark.className = "reticle-mark";
    var label = document.createElement("span");
    label.className = "reticle-label";
    label.textContent = document.getElementById(section.getAttribute("aria-labelledby")).textContent;
    mark.appendChild(label);
    track.appendChild(mark);
    return { section: section, node: mark };
  });

  var point = document.createElement("span");
  point.className = "reticle-point";
  track.appendChild(point);

  reticle.appendChild(track);
  document.body.appendChild(reticle);

  function place() {
    var height = document.documentElement.scrollHeight;
    if (height <= 0) return;
    marks.forEach(function (mark) {
      var top = mark.section.getBoundingClientRect().top + window.scrollY;
      mark.node.style.top = ((top / height) * 100).toFixed(3) + "%";
    });
  }
  place();
  ScrollTrigger.addEventListener("refresh", place);

  gsap.fromTo(
    point,
    { top: "0%" },
    {
      top: "100%",
      ease: "none",
      scrollTrigger: {
        trigger: document.body,
        start: "top top",
        end: "bottom bottom",
        scrub: 0.4
      }
    }
  );

  marks.forEach(function (mark) {
    ScrollTrigger.create({
      trigger: mark.section,
      start: "top 60%",
      end: "bottom 40%",
      onToggle: function (self) {
        mark.node.classList.toggle("is-active", self.isActive);
      }
    });
  });

  /* Players and closing players change the document's height. Recomputing on
     that event keeps the scale honest instead of leaving it describing a page
     that is no longer this length. */
  document.addEventListener("click", function (event) {
    if (!event.target.closest || !event.target.closest(".session-play")) return;
    window.setTimeout(function () { ScrollTrigger.refresh(); }, 60);
  });
})();
