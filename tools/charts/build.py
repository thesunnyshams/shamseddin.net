#!/usr/bin/env python3
"""Draw the three site figures as static inline SVG in the style of ggplot2 theme_bw.

Usage: python3 tools/charts/build.py
Reads data.json when it exists. Otherwise extracts the data from
public/index.html and saves it to data.json. Standard library only.
"""
import json
import random
import re
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE.parent.parent / "public" / "index.html"
DATA = HERE / "data.json"
OUT = HERE / "out"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FS = 13  # text size in SVG units; the narrow drawing is shown at about 1:1 on a phone


# ---------- data ----------

def table_after(html, fig_id):
    start = html.index('id="%s"' % fig_id)
    table = html[html.index("<table", start):html.index("</table>", start)]
    rows = re.findall(r"<tr>(.*?)</tr>", table.split("<tbody>")[1], re.S)
    return [[re.sub(r"<[^>]+>", "", c).strip()
             for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)] for r in rows]


def extract():
    html = INDEX.read_text(encoding="utf-8")
    pct = lambda s: float(s.rstrip("%"))
    threshold = [{"kmh": int(a), "share": pct(b), "hours": int(c.replace(",", ""))}
                 for a, b, c in table_after(html, "fig-threshold")]
    months = [{"month": m, "wind": pct(w), "current": pct(c), "either": pct(e)}
              for m, w, c, e in table_after(html, "fig-months")]
    census = []
    strip = html[html.index("<figure", html.index("Black Hole Census mass strip")):]
    strip = strip[:strip.index("</figure>")]
    for part in strip.split('<div class="cstrip-row"')[1:]:
        count = int(re.search(r'data-count="(\d+)"', part).group(1))
        name = re.search(r'cstrip-name"><span>(.*?)</span>', part).group(1)
        ticks = re.search(r'class="cstrip-ticks"[^>]* d="([^"]*)"', part).group(1)
        xs = [float(v) for v in re.findall(r"M([\d.]+) ", ticks)]
        assert len(xs) == count, (name, len(xs), count)
        census.append({"name": name, "x": xs})
    assert len(threshold) == 21 and len(months) == 13 and len(census) == 4
    return {"threshold": threshold, "months": months, "census": census}


# ---------- drawing ----------

def n(v):
    return ("%.1f" % v).rstrip("0").rstrip(".")


def text(x, y, s, anchor="middle", extra=""):
    return '<text x="%s" y="%s" text-anchor="%s"%s>%s</text>' % (n(x), n(y), anchor, extra, s)


class Panel:
    """One plot panel: linear scales, gridlines, border, outward ticks, axis titles."""

    def __init__(self, w, h, left, right, top, bottom, xlim, ylim):
        self.w, self.h = w, h
        self.l, self.r, self.t, self.b = left, w - right, top, h - bottom
        self.xlim, self.ylim = xlim, ylim

    def x(self, v):
        a, b = self.xlim
        return self.l + (v - a) / (b - a) * (self.r - self.l)

    def y(self, v):
        a, b = self.ylim
        return self.b - (v - a) / (b - a) * (self.b - self.t)

    def frame(self, xt, yt, xtitle, ytitle, xticks_only=()):
        """xt and yt are lists of (value, label markup, or list of lines)."""
        grid = "".join("M%s %sV%s" % (n(self.x(v)), n(self.t), n(self.b)) for v, _ in xt)
        grid += "".join("M%s %sH%s" % (n(self.l), n(self.y(v)), n(self.r)) for v, _ in yt)
        ticks = "".join("M%s %sv4" % (n(self.x(v)), n(self.b))
                        for v in [v for v, _ in xt] + list(xticks_only))
        ticks += "".join("M%s %sh-4" % (n(self.l), n(self.y(v))) for v, _ in yt)
        labels = [text(self.x(v), self.b + 18, s) for v, s in xt]
        for v, s in yt:
            lines = s if isinstance(s, list) else [s]
            y0 = self.y(v) + 4.5 - (len(lines) - 1) * 7.5
            labels += [text(self.l - 7, y0 + i * 15, t, "end") for i, t in enumerate(lines)]
        cy = (self.t + self.b) / 2
        titles = [text((self.l + self.r) / 2, self.b + 38, xtitle),
                  text(12, cy, ytitle, extra=' transform="rotate(-90 12 %s)"' % n(cy))]
        under = '<path class="chart-grid" d="%s"/>' % grid
        over = ('<rect class="chart-border" x="%s" y="%s" width="%s" height="%s"/>'
                '<path class="chart-tick" d="%s"/><g class="chart-label">%s</g>'
                '<g class="chart-title">%s</g>') % (
            n(self.l), n(self.t), n(self.r - self.l), n(self.b - self.t),
            ticks, "".join(labels), "".join(titles))
        return under, over


def svg(w, h, size, label, body):
    return ('<svg class="chart-svg chart-svg--%s" viewBox="0 0 %d %d" role="img" '
            'aria-label="%s" font-size="%d">%s</svg>') % (size, w, h, escape(label), FS, body)


def polyline(pts, k):
    return '<path class="chart-line chart-s%d" d="M%s"/>' % (
        k, "L".join("%s %s" % (n(x), n(y)) for x, y in pts))


def marker(x, y, k):
    if k == 1:
        d = '<circle cx="%s" cy="%s" r="3.2"/>' % (n(x), n(y))
    elif k == 2:
        d = '<path d="M%s %sl3.9 6.8h-7.8z"/>' % (n(x), n(y - 4.5))
    else:
        d = '<rect x="%s" y="%s" width="5.8" height="5.8"/>' % (n(x - 2.9), n(y - 2.9))
    return d


def threshold_svg(rows, size):
    w, h = (680, 360) if size == "wide" else (343, 280)
    p = Panel(w, h, 58, 10, 8, 46, (19, 41), (0, 65))
    under, over = p.frame([(v, str(v)) for v in range(20, 41, 5)],
                          [(v, "%d%%" % v) for v in range(0, 61, 20)],
                          "Wind speed threshold (km/h)", "Share of hours")
    line = polyline([(p.x(r["kmh"]), p.y(r["share"])) for r in rows], 1)
    label = ("Line chart. Share of hours with wind at or above each speed, falling from "
             "%s%% at %d km/h to %s%% at %d km/h." % (
                 rows[0]["share"], rows[0]["kmh"], rows[-1]["share"], rows[-1]["kmh"]))
    return svg(w, h, size, label, under + line + over)


SERIES = [("wind", "Wind at or above 28 km/h"), ("current", "Current above 3 knots"),
          ("either", "Either")]


def months_svg(rows, size):
    rows = [r for r in rows if r["month"] != "Whole period"]
    assert [r["month"][:3] for r in rows] == MONTHS
    wide = size == "wide"
    w, h = (680, 360) if wide else (343, 350)
    p = Panel(w, h, 58, 214 if wide else 10, 8, 46 if wide else 116, (0.4, 12.6), (0, 100))
    step = 1 if wide else 2
    under, over = p.frame([(i + 1, MONTHS[i]) for i in range(0, 12, step)],
                          [(v, "%d%%" % v) for v in range(0, 101, 25)],
                          "Month", "Share of time",
                          () if wide else range(2, 13, 2))
    body = ""
    for k, (key, _) in enumerate(SERIES, 1):
        pts = [(p.x(i + 1), p.y(r[key])) for i, r in enumerate(rows)]
        body += polyline(pts, k) + '<g class="chart-point chart-s%d">%s</g>' % (
            k, "".join(marker(x, y, k) for x, y in pts))
    legend = ""
    lx = p.r + 12 if wide else p.l + 24
    ly = (p.t + p.b) / 2 - 22 if wide else p.b + 62
    for k, (_, name) in enumerate(SERIES, 1):
        y = ly + (k - 1) * 22
        legend += '<path class="chart-line chart-s%d" d="M%s %sh20"/>' % (k, n(lx), n(y))
        legend += '<g class="chart-point chart-s%d">%s</g>' % (k, marker(lx + 10, y, k))
        legend += text(lx + 27, y + 4.5, name, "start")
    lo = lambda key: min(r[key] for r in rows)
    hi = lambda key: max(r[key] for r in rows)
    label = ("Line chart by month, January to December. Wind at or above 28 km/h ranges from "
             "%s%% to %s%% of the time, current above 3 knots from %s%% to %s%%, and either from "
             "%s%% to %s%%." % (lo("wind"), hi("wind"), lo("current"), hi("current"),
                                lo("either"), hi("either")))
    return svg(w, h, size, label, under + body + over + '<g class="chart-label">%s</g>' % legend)


def wrap(s, width):
    lines = [""]
    for word in s.split(" "):
        if lines[-1] and len(lines[-1]) + 1 + len(word) > width:
            lines.append("")
        lines[-1] = (lines[-1] + " " + word).strip()
    return lines


def power(e):
    if e <= 2:
        return str(10 ** e)
    return '10<tspan dy="-5" font-size="11.5">%d</tspan>' % e


def census_svg(rows, size):
    wide = size == "wide"
    w, h = (680, 360) if wide else (343, 380)
    p = Panel(w, h, 174 if wide else 142, 10, 8, 46, (-0.3, 11.3), (0.4, len(rows) + 0.6))
    names = [(len(rows) - i, wrap("%s (%d)" % (r["name"], len(r["x"])), 22 if wide else 18))
             for i, r in enumerate(rows)]
    under, over = p.frame([(e, power(e)) for e in range(0, 11, 2)], names,
                          "Mass (solar masses)", "Population")
    rng = random.Random(1076)  # fixed seed, so every build draws the same jitter
    dots = ""
    for i, r in enumerate(rows):
        for x in r["x"]:
            # 0 to 1000 in the source stands for log10(mass) from 0 to 11
            dots += '<path d="M%s %sh.01"/>' % (
                n(p.x(x * 11 / 1000)), n(p.y(len(rows) - i + rng.uniform(-0.38, 0.38))))
    label = "Strip plot of black hole masses on a log axis from 1 to 100 billion solar masses. " + \
        "Rows: %s." % ", ".join("%s, %d" % (r["name"], len(r["x"])) for r in rows)
    return svg(w, h, size, label, under + '<g class="chart-jitter">%s</g>' % dots + over)


def table(head, rows):
    return ("<details><summary>Data</summary><table><thead><tr>%s</tr></thead><tbody>\n%s\n"
            "</tbody></table></details>") % (
        "".join('<th scope="col">%s</th>' % c for c in head),
        "\n".join('<tr><th scope="row">%s</th>%s</tr>' % (
            r[0], "".join("<td>%s</td>" % c for c in r[1:])) for r in rows))


CAPTIONS = {
    "fig-threshold": "Figure 1. Share of hours with sustained wind at or above each speed at Race Rocks, 2021 to 2025. Data: Environment and Climate Change Canada, station 10943, 43,545 hourly observations.",
    "fig-months": "Figure 2. Share of time in each month with wind at or above 28 km/h, current above 3 knots, or either, 2023 to 2025. Data: Environment and Climate Change Canada; currents are Canadian Hydrographic Service predictions for station 07090. The text gives July wind for 2021 to 2025.",
    "fig-census": "Figure 3. Masses of the 1,297 black holes in the catalog, by population. Masses are model-based estimates. Points are spread vertically only to keep them apart.",
}


def figure(fig_id, draw, rows, data_table=""):
    parts = [draw(rows, "wide"), draw(rows, "narrow"), data_table,
             "<figcaption>%s</figcaption>" % CAPTIONS[fig_id]]
    return '<figure class="chart" id="%s">\n%s\n</figure>\n' % (
        fig_id, "\n".join(x for x in parts if x))


CSS = """/* Charts in the style of ggplot2 theme_bw. Generated by tools/charts/build.py. */
:root, [data-theme="dark"] {
  --chart-text: #B4BAC3;
  --chart-axis: #8A919C;
  --chart-grid: #20252D;
  --chart-border: #6B727D;
  --chart-1: #6F9FCB;
  --chart-2: #CC8A4E;
  --chart-3: #A9AEB6;
}
[data-theme="light"] {
  --chart-text: #40454D;
  --chart-axis: #4D535C;
  --chart-grid: #E1E4E8;
  --chart-border: #5B616A;
  --chart-1: #2F6394;
  --chart-2: #B0602A;
  --chart-3: #5F656E;
}
.chart { margin: 2rem 0; }
.chart-svg { display: block; width: 100%; max-width: 680px; height: auto; font-family: inherit; font-weight: 400; }
.chart-svg--narrow { display: none; max-width: 480px; }
@media (max-width: 640px) {
  .chart-svg--wide { display: none; }
  .chart-svg--narrow { display: block; }
}
.chart-svg text { fill: var(--chart-text); font-weight: 400; letter-spacing: 0; }
.chart-grid { fill: none; stroke: var(--chart-grid); stroke-width: 1; }
.chart-border { fill: none; stroke: var(--chart-border); stroke-width: 1; }
.chart-tick { fill: none; stroke: var(--chart-axis); stroke-width: 1; }
.chart-grid, .chart-border, .chart-tick { shape-rendering: crispEdges; }
.chart-s1 { --chart-c: var(--chart-1); }
.chart-s2 { --chart-c: var(--chart-2); }
.chart-s3 { --chart-c: var(--chart-3); }
.chart-line { fill: none; stroke: var(--chart-c); stroke-width: 1.4; stroke-linejoin: round; }
.chart-point { fill: var(--chart-c); }
.chart-jitter { fill: none; stroke: var(--chart-1); stroke-width: 3; stroke-linecap: round; stroke-opacity: .7; }
.chart figcaption, .chart details { max-width: 680px; margin-top: .75rem; font-size: .875rem; line-height: 1.5; color: var(--chart-text); }
.chart summary { cursor: pointer; }
.chart table { margin-top: .5rem; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.chart th, .chart td { padding: .2rem 1rem .2rem 0; font-weight: 400; text-align: right; }
.chart th:first-child { text-align: left; }
"""

PREVIEW = """<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Chart preview</title>
<link rel="stylesheet" href="charts.css">
<style>
body { margin: 0 auto; padding: 16px; max-width: 760px; font-family: system-ui, sans-serif; background: #0B0E13; color: #ddd; }
[data-theme="light"] body { background: #F6F7F9; color: #222; }
</style>
</head>
<body>
<button type="button" onclick="var r = document.documentElement; r.dataset.theme = r.dataset.theme === 'dark' ? 'light' : 'dark'">Toggle dark / light</button>
<script>if (location.hash === "#light") document.documentElement.dataset.theme = "light";</script>
%s</body>
</html>
"""


def main():
    if DATA.exists():
        data = json.loads(DATA.read_text(encoding="utf-8"))
    else:
        data = extract()
        DATA.write_text(json.dumps(data) + "\n", encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    t, m, c = data["threshold"], data["months"], data["census"]
    figs = {
        "fig-threshold": figure("fig-threshold", threshold_svg, t, table(
            ["Wind speed (km/h)", "Share of hours", "Hours"],
            [[r["kmh"], "%.1f%%" % r["share"], format(r["hours"], ",")] for r in t])),
        "fig-months": figure("fig-months", months_svg, m, table(
            ["Month", "Wind", "Current", "Either"],
            [[r["month"]] + ["%.1f%%" % r[k] for k, _ in SERIES] for r in m])),
        "fig-census": figure("fig-census", census_svg, c),
    }
    for name, html in figs.items():
        (OUT / (name + ".html")).write_text(html, encoding="utf-8")
    (OUT / "charts.css").write_text(CSS, encoding="utf-8")
    (OUT / "preview.html").write_text(PREVIEW % "".join(figs.values()), encoding="utf-8")


if __name__ == "__main__":
    main()
