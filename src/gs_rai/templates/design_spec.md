# Goldman Sachs Risk Appetite Indicator (GS RAI) — Visual Design Specification ("Marquee Institutional Macro Terminal")

> **Author:** Kiva (Art Design Agent)  
> **Target Consumer:** Agito (Data Visualization Agent — interactive `dashboard.html`) & Institutional Email Templates (`email_weekly.html`, `email_alert.html`)  
> **Aesthetic Direction:** *Marquee Institutional Macro Terminal* — Goldman Sachs Global Investment Research (GIR / Marquee) analytical precision paired with executive **Light ("Marquee Paper" — default mode)** and **Dark ("Obsidian Terminal")** surfaces. Crisp paper-white chart canvases, hairline architectural dividers, tabular monospace quant metrics, zero chartjunk, and exact GS Marquee Principal Component series identity.

---

## 1. Critical CSP & Antigravity Generative UI Rules (Non-Negotiable)

1. **Single Allowlisted External Dependency Only:**
   - The **ONLY** external script permitted in `dashboard.html` is:
     ```html
     <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>
     ```
   - **ZERO** Google Fonts (`fonts.googleapis.com`), **ZERO** external charting or icon CDNs (no Chart.js, ECharts, Plotly, D3, ApexCharts, Highcharts, FontAwesome, Lucide CDN).
   - All time-series charts, Principal Component curves, stacked factor-decomposition bars, scatter/beta plots, variance-explained charts, sparklines, and UI icons MUST be **bespoke inline SVG** or **HTML5 Canvas** rendered in vanilla JavaScript.

2. **Host Semantic CSS Variable Injection Rule (CRITICAL):**
   - When rendered inside Antigravity's artifact iframe, the host automatically injects semantic theme variables on `:root`:
     `--background`, `--content`, `--card`, `--sidebar`, `--card-border`, `--border`, `--foreground`, `--muted-foreground`, `--placeholder`, `--code-foreground`, `--primary`, `--primary-foreground`, `--secondary`, `--secondary-foreground`, `--accent`, `--link`, `--success`, `--warning`, `--error`, `--chart-1` through `--chart-6`.
   - **NEVER declare local color fallback values on `:root` in `<style>` CSS.** Doing so overrides Antigravity's injected host theme tokens.
   - **NEVER reference host-internal `var(--vscode-*)` or `var(--app-*)` tokens.**
   - Instead, execute the **JavaScript Theme Bootstrap** (Section 3) before initial render: detect at runtime whether `--background` is already injected by Antigravity; if unset (standalone browser / GitHub Pages / downloaded HTML), apply the standalone **Marquee Paper (`light`, default)** or **Obsidian Terminal (`dark`)** token map via `document.documentElement.style.setProperty(...)`. Always set the PC-series tokens (`--pc1`–`--pc4`) so the 4 Principal Components preserve exact GS Marquee brand fidelity in both environments, and wire a Light/Dark toggle button plus live `themechange` listener.

3. **Responsive & Mobile-Friendly Discipline (`360px`+):**
   - Avoid `h-screen` / `min-h-screen` / `100vh` on top-level containers if rendered in an embedded iframe; rely on natural flow and padding.
   - Keep tab navigation, `Relative Date` pill bar, and wide quantitative tables safely scrollable (`overflow-x-auto whitespace-nowrap`) with sticky first columns on narrow viewports (`< 640px`).
   - Minimum typography floor: **`12px` (`text-xs`) everywhere**, including SVG `<text>` axis ticks, legend items, badge pills, and table headers.

---

## 2. Color System & Semantic Token Architecture

### 2.1 Executive Dual-Theme Palette (Light "Marquee Paper" Default & Dark "Obsidian Terminal")

| Semantic Token | Light Mode (`light` — **Default**) | Dark Mode (`dark`) | Role & Usage |
|---|---|---|---|
| `--background` | `#F4F6F9` | `#0B111C` | Page canvas / outer viewport backdrop |
| `--content` | `#F4F6F9` | `#0E1523` | Main content container backdrop |
| `--card` | `#FFFFFF` | `#121B2B` | Primary chart panels, KPI cards, quant tables (pure paper white in Light to match Marquee) |
| `--sidebar` | `#EEF2F6` | `#182336` | Table headers (`<thead>`), segmented pill tracks, collapsible stats bar, filter strips |
| `--card-border` | `#DDE3EC` | `#233047` | `1px` hairline card dividers, chart gridlines, table row rules |
| `--border` | `#C5CFDD` | `#334461` | Interactive pill outlines, zero-line anchor, inputs, toggle controls |
| `--foreground` | `#0B1F3A` | `#F1F5F9` | Primary headlines, KPI numerals, table values (Deep Marquee Navy ink in Light) |
| `--muted-foreground` | `#526075` | `#94A3B8` | Axis tick labels, metadata captions, units, inactive tabs |
| `--primary` | `#0E3B66` | `#4A90E2` | GS Marquee Navy — active tab underline, active Relative Date pill, CTA buttons |
| `--primary-foreground` | `#FFFFFF` | `#0B111C` | High-contrast ink directly on `--primary` solid fills |
| `--secondary` | `#EEF2F6` | `#182336` | Inactive pill backgrounds, secondary buttons, neutral badges |
| `--accent` | `#E3EAF2` | `#1F2D45` | Row hover highlights, active dropdown/filter hover states |
| `--link` | `#0E3B66` | `#60A5FA` | Interactive links, expandable disclosure triggers, audit links |
| `--success` | `#15803D` | `#22C55E` | Risk-On / bullish regime, positive WoW delta, high hit rate |
| `--warning` | `#D97706` | `#F59E0B` | Caution / stretched risk appetite, warning alerts, transition markers |
| `--error` | `#B91C1C` | `#EF4444` | Risk-Off / bearish regime, critical extreme alerts, negative momentum shock |

### 2.2 Exact Principal Component Brand Tokens (Matching GS GIR Marquee Reference)

These four colors are the visual anchor of the entire product across `dashboard.html`, `email_weekly.html`, and `email_alert.html`:

| Principal Component | Custom Token | Chart Token | Light Mode (`light`) | Dark Mode (`dark`) | Visual Character & Macro Role |
|---|---|---|---|---|---|
| **PC1: Global growth** | `--pc1` | `--chart-1` | `#0E3B66` | `#4A90E2` | **Deep Marquee Navy / Luminous Cerulean** — dominant growth-beta & risk-on factor |
| **PC2: Monetary policy** | `--pc2` | `--chart-2` | `#8ABAE0` | `#93C5FD` | **Ice Blue / Soft Sky** — real rates, curve pricing & central-bank policy stance |
| **PC3: Dollar** | `--pc3` | `--chart-3` | `#EF7D22` | `#F59242` | **Vivid Amber-Orange** — USD broad liquidity & global financial conditions |
| **PC4: Euro area risk** | `--pc4` | `--chart-4` | `#8C96A5` | `#9CA6B5` | **Cool Slate Grey** — European sovereign/credit spread & regional risk premium |

### 2.3 Headline RAI, Momentum & 5 Asset-Class Subindex Series Palette

| Series / Asset Class | Token | Light Mode (`light`) | Dark Mode (`dark`) | Styling Treatment |
|---|---|---|---|---|
| **Headline GS RAI** | `--rai-main` / `--chart-1` | `#0E3B66` | `#4A90E2` | `2.4px` solid primary curve with subtle area fill to `0` |
| **RAI Momentum (3M / 1M RoC)** | `--rai-mom` / `--chart-3` | `#EF7D22` | `#F59242` | Diverging histogram bars (`--success` / `--error` at 65% opacity) or `1.8px` overlay line |
| **Subindex 1: Equity Risk** | `--sub-equity` | `#0E3B66` | `#4A90E2` | `2.0px` solid |
| **Subindex 2: Credit Spreads** | `--sub-credit` | `#2563EB` | `#60A5FA` | `2.0px` solid |
| **Subindex 3: Rates & Curve** | `--sub-rates` | `#0D9488` | `#2DD4BF` | `2.0px` solid |
| **Subindex 4: FX & Carry** | `--sub-fx` | `#EF7D22` | `#F59242` | `2.0px` solid |
| **Subindex 5: Safe-Haven / Commodities** | `--sub-safe` | `#7C3AED` | `#A78BFA` | `2.0px` solid |

### 2.4 Regime Tone Badge System (`bullish` | `neutral` | `caution` | `bearish`)

Use `color-mix(in srgb, var(--token) 14%, transparent)` backgrounds with `1px solid color-mix(in srgb, var(--token) 40%, transparent)` borders and `var(--token)` text so badges adapt seamlessly across Light, Dark, and Antigravity-injected themes:

| `regime_tone` | Semantic Token | Prefix Glyph | Typical `regime_label` Examples |
|---|---|---|---|
| `bullish` | `--success` | `▲` | `Risk-On Expansion`, `Broad Risk Appetite` |
| `neutral` | `--muted-foreground` | `●` | `Balanced / Neutral`, `Mid-Cycle Consolidation` |
| `caution` | `--warning` | `◆` | `Stretched Euphoria`, `Contrarian Caution` |
| `bearish` | `--error` | `▼` | `Risk-Off Stress`, `Extreme Pessimism` |

### 2.5 Accessibility & Contrast Guardrails (WCAG AA / AAA)

- **Primary text:** `#0B1F3A` on `#FFFFFF` = `16.4:1` (AAA); `#F1F5F9` on `#121B2B` = `15.1:1` (AAA).
- **Muted labels:** `#526075` on `#FFFFFF` = `6.3:1` (AA+); `#94A3B8` on `#121B2B` = `6.4:1` (AA+).
- **PC2 Ice Blue (`#8ABAE0`) & PC4 Slate (`#8C96A5`) text legibility:** Because Ice Blue and Cool Slate are optimized for chart strokes on white paper, **never render light `#8ABAE0` or `#8C96A5` as small text on `#FFFFFF`**. Instead, display their exact brand swatch (`10px × 10px` rounded square or `14px × 3px` line segment) next to `--foreground` (`#0B1F3A`) text labels!
- **Color-blind redundancy:** Always pair directional colors with explicit signed prefixes (`+` / `-`), arrows (`▲` / `▼`), and clear text labels.

---

## 3. Standalone vs. Antigravity Theme Bootstrap (Drop-In JS)

**Do NOT put `:root { --background: ... }` in `<style>` CSS.** Include this bootstrap script at the top of `<script>` before any chart rendering:

```js
const MARQUEE_THEMES = {
  light: {
    "--background": "#F4F6F9",
    "--content": "#F4F6F9",
    "--card": "#FFFFFF",
    "--sidebar": "#EEF2F6",
    "--card-border": "#DDE3EC",
    "--border": "#C5CFDD",
    "--foreground": "#0B1F3A",
    "--muted-foreground": "#526075",
    "--primary": "#0E3B66",
    "--primary-foreground": "#FFFFFF",
    "--secondary": "#EEF2F6",
    "--accent": "#E3EAF2",
    "--link": "#0E3B66",
    "--success": "#15803D",
    "--warning": "#D97706",
    "--error": "#B91C1C",
    "--chart-1": "#0E3B66",
    "--chart-2": "#8ABAE0",
    "--chart-3": "#EF7D22",
    "--chart-4": "#8C96A5",
    "--chart-5": "#0D9488",
    "--chart-6": "#7C3AED",
  },
  dark: {
    "--background": "#0B111C",
    "--content": "#0E1523",
    "--card": "#121B2B",
    "--sidebar": "#182336",
    "--card-border": "#233047",
    "--border": "#334461",
    "--foreground": "#F1F5F9",
    "--muted-foreground": "#94A3B8",
    "--primary": "#4A90E2",
    "--primary-foreground": "#0B111C",
    "--secondary": "#182336",
    "--accent": "#1F2D45",
    "--link": "#60A5FA",
    "--success": "#22C55E",
    "--warning": "#F59E0B",
    "--error": "#EF4444",
    "--chart-1": "#4A90E2",
    "--chart-2": "#93C5FD",
    "--chart-3": "#F59242",
    "--chart-4": "#9CA6B5",
    "--chart-5": "#2DD4BF",
    "--chart-6": "#A78BFA",
  },
};

const PC_BRAND_TOKENS = {
  light: {
    "--pc1": "#0E3B66",
    "--pc2": "#8ABAE0",
    "--pc3": "#EF7D22",
    "--pc4": "#8C96A5",
    "--sub-equity": "#0E3B66",
    "--sub-credit": "#2563EB",
    "--sub-rates": "#0D9488",
    "--sub-fx": "#EF7D22",
    "--sub-safe": "#7C3AED",
    "--zero-line": "#94A3B8",
  },
  dark: {
    "--pc1": "#4A90E2",
    "--pc2": "#93C5FD",
    "--pc3": "#F59242",
    "--pc4": "#9CA6B5",
    "--sub-equity": "#4A90E2",
    "--sub-credit": "#60A5FA",
    "--sub-rates": "#2DD4BF",
    "--sub-fx": "#F59242",
    "--sub-safe": "#A78BFA",
    "--zero-line": "#475569",
  },
};

function applyPcBrandTokens(mode) {
  const tokens = PC_BRAND_TOKENS[mode] || PC_BRAND_TOKENS.light;
  const root = document.documentElement;
  for (const [k, v] of Object.entries(tokens)) {
    root.style.setProperty(k, v);
  }
}

function applyMarqueeTheme(mode) {
  const resolved = mode === "dark" ? "dark" : "light";
  const palette = MARQUEE_THEMES[resolved];
  const root = document.documentElement;
  for (const [k, v] of Object.entries(palette)) {
    root.style.setProperty(k, v);
  }
  applyPcBrandTokens(resolved);
  root.dataset.theme = resolved;
  root.classList.toggle("dark", resolved === "dark");
  root.classList.toggle("light", resolved === "light");
  try { localStorage.setItem("gs_rai_theme", resolved); } catch (_) {}
  window.dispatchEvent(new CustomEvent("marquee-theme-change", { detail: { mode: resolved } }));
}

function detectLuminanceMode(bgValue) {
  if (!bgValue) return "light";
  const v = bgValue.trim().toLowerCase();
  if (document.documentElement.classList.contains("light")) return "light";
  if (document.documentElement.classList.contains("dark")) return "dark";
  const hex = v.match(/^#([0-9a-f]{6})$/);
  if (hex) {
    const r = parseInt(hex[1].slice(0, 2), 16);
    const g = parseInt(hex[1].slice(2, 4), 16);
    const b = parseInt(hex[1].slice(4, 6), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) >= 140 ? "light" : "dark";
  }
  const rgb = v.match(/rgba?\(\s*(\d+),\s*(\d+),\s*(\d+)/);
  if (rgb) {
    return (0.299 * +rgb[1] + 0.587 * +rgb[2] + 0.114 * +rgb[3]) >= 140 ? "light" : "dark";
  }
  return "light";
}

function initMarqueeTheme() {
  const root = document.documentElement;
  const hostBg = getComputedStyle(root).getPropertyValue("--background").trim();
  if (hostBg) {
    // Antigravity iframe injected host tokens — respect host surfaces, apply exact PC brand tokens
    root.dataset.hostInjected = "true";
    const mode = detectLuminanceMode(hostBg);
    root.dataset.theme = mode;
    applyPcBrandTokens(mode);
    window.addEventListener("themechange", () => {
      const updatedBg = getComputedStyle(root).getPropertyValue("--background").trim();
      const nextMode = detectLuminanceMode(updatedBg);
      root.dataset.theme = nextMode;
      applyPcBrandTokens(nextMode);
      window.dispatchEvent(new CustomEvent("marquee-theme-change", { detail: { mode: nextMode } }));
    });
    return;
  }
  // Standalone browser / GitHub Pages — default to Marquee Paper Light matching GIR reference
  let saved = null;
  try { saved = localStorage.getItem("gs_rai_theme"); } catch (_) {}
  applyMarqueeTheme(saved === "dark" ? "dark" : "light");
}

function toggleMarqueeTheme() {
  const current = document.documentElement.dataset.theme || "light";
  applyMarqueeTheme(current === "dark" ? "light" : "dark");
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
```

> **Chart Repaint Rule:** Register `window.addEventListener("marquee-theme-change", renderActiveTabCharts)` so every SVG and Canvas visual updates strokes, zero-lines, gridlines, and tooltip colors immediately upon theme switch without losing active timeframe or filter state.

---

## 4. Typography System (Zero External Fonts)

Marquee GIR research uses crisp neo-grotesque institutional sans paired with precision tabular monospace for quant series:

| Role | Font Stack | Size / Line-Height | Weight & Tracking |
|---|---|---|---|
| **Masthead Title (`h1`)** | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` | `22px`–`26px` / `1.2` (`text-xl`–`text-2xl`) | `700`, `-0.02em` |
| **Chart / Section Heading (`h2`)** | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` | `16px`–`18px` / `1.3` (`text-base`–`text-lg`) | `700`, `-0.015em` |
| **Card / Sub-panel Title (`h3`)** | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` | `14px` / `1.35` (`text-sm`) | `600`, `0` |
| **Eyebrow / Desk Kicker** | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` | `12px` / `1.2` (`text-xs`) | `700`, `uppercase`, `+0.08em` |
| **Body / Research Narrative** | `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif` | `13px`–`14px` / `1.5` | `400`–`500` |
| **KPI Hero Numeral** | `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace` | `24px`–`30px` / `1.1` | `700`, `font-variant-numeric: tabular-nums` |
| **Quant Tables, Axis Ticks & Badges** | `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace` | `12px`–`13px` / `1.35` (`text-xs`) | `500`–`600`, `font-variant-numeric: tabular-nums` |

**Hard Floor:** Never use font sizes smaller than `12px` (`text-xs`) anywhere in `dashboard.html` (including SVG axis labels, legend text, pills, and footnotes).

---

## 5. Layout Grid, Marquee Chrome & Interactive Controls

### 5.1 Architectural Spacing & Surface Rules

- **Max Content Width:** `1380px` centered (`max-w-[1380px] mx-auto px-4 sm:px-6 lg:px-8`).
- **Elevation:** Flat Swiss-grid precision — use `1px solid var(--card-border)` hairlines and `--background` → `--card` → `--sidebar` luminance steps instead of heavy shadows.
- **Border Radius:** Primary chart/table panels `8px` (`rounded-lg`), KPI sub-cards `6px` (`rounded-md`), Marquee `Relative Date` pills `5px`, regime/status badges `4px`–`9999px`.
- **Section Spacing:** `20px`–`24px` (`space-y-5` / `space-y-6`) between major blocks; `16px` (`gap-4`) grid gutters; `20px` (`p-5`) card padding (`p-4` on `< 640px`).

### 5.2 Top Masthead & 5-Tab Navigation Bar

- **Masthead:**
  - Left: Subtle uppercase desk kicker (`GOLDMAN SACHS GIR RECONSTRUCTION · MARQUEE MACRO`), bold title **`Risk Appetite Indicator (GS RAI)`**, and live metadata pills (`As-Of: YYYY-MM-DD`, `27 Cross-Asset Components`, `Headline RAI` live badge).
  - Right: Compact **Macro Regime Pill** (colored by `regime_tone`), **Light / Dark Theme Toggle** (`☀ Paper` / `☾ Obsidian`), and optional CSV/JSON export trigger.
- **5-Tab Strip (Directly Below Masthead):**
  - Horizontally scrollable on mobile (`overflow-x-auto whitespace-nowrap flex gap-1 border-b border-[var(--card-border)]`).
  - Active tab: `2px` bottom border in `var(--primary)`, `font-weight: 700`, `color: var(--foreground)`.
  - Inactive tab: `color: var(--muted-foreground)`, hover `color: var(--foreground)` + subtle `--accent` pill fill.
  - Exact 5 tabs:
    1. `Principal Components`
    2. `Headline RAI & Subindices`
    3. `27-Component Decomposition`
    4. `Betas & Contrarian Signals`
    5. `Methodology & Audit`

### 5.3 Marquee `Relative Date` Pill Bar

Matches the exact Goldman Sachs Marquee chart toolbar aesthetic:

- **Presets (in order):** `1M` | `3M` | `6M` | `YTD` | `1Y` | `2Y` | `5Y` | `10Y` | `ALL`
- **Default Selection:** `5Y` (or `1Y`/`2Y` matching the active chart — default `5Y` for full cycle context, or `ALL` on long-horizon views).
- **Styling:**
  - Outer segmented container: `bg-[var(--sidebar)] border border-[var(--card-border)] rounded-md p-0.5 inline-flex items-center gap-0.5 overflow-x-auto max-w-full`.
  - Label prefix (desktop `sm:inline`): `Relative Date:` in `text-xs font-semibold text-[var(--muted-foreground)] mr-1.5`.
  - Active pill: `bg-[var(--primary)] text-[var(--primary-foreground)] font-semibold px-2.5 py-1 rounded text-xs font-mono tabular-nums`.
  - Inactive pill: `text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:bg-[var(--accent)] px-2.5 py-1 rounded text-xs font-mono tabular-nums transition-colors`.
  - Right-side date window indicator: `YYYY-MM-DD → YYYY-MM-DD` in `text-xs font-mono tabular-nums text-[var(--muted-foreground)]`.

### 5.4 `Show / Hide Statistics` Collapsible Panel

Matches the Marquee GIR analytical drawer below the main chart:

- **Toggle Control:** Positioned on the right end of the chart toolbar (`border border-[var(--border)] bg-[var(--card)] hover:bg-[var(--accent)] text-xs font-semibold px-3 py-1.5 rounded-md inline-flex items-center gap-1.5`):
  - Collapsed label: `⊞ Show Statistics`
  - Expanded label: `⊟ Hide Statistics`
- **Drawer Surface:** `mt-3 border-t border-[var(--card-border)] bg-[var(--sidebar)] rounded-md p-3 overflow-x-auto`.
- **Table Columns (dynamically recomputed over the active `Relative Date` slice):**
  `Series` (with 10px brand color swatch) | `Latest` | `1W Δ` | `1M Δ` | `Period Min` | `Period Max` | `Mean` | `Std Dev` | `5Y Pct`
- All numeric columns right-aligned in `12px` tabular monospace (`font-variant-numeric: tabular-nums`), with signed delta coloring (`--success` / `--error`).

---

## 6. SVG / Canvas Chart Styling Rules for Agito

1. **Zero Reference Line (Signature Marquee Anchor):**
   - Render `y = 0` as a crisp **solid** horizontal line: `stroke: var(--zero-line)` (`#94A3B8` Light / `#475569` Dark), `stroke-width="1.5"`, strictly distinct from dashed background gridlines.
2. **Horizontal Gridlines Only:**
   - `stroke: var(--card-border)`, `stroke-width="1"`, `stroke-dasharray="3 3"`. Omit vertical gridlines to maintain Marquee whitespace clarity.
   - Optional `±1σ` / `±2σ` reference guides: `stroke-dasharray="4 4"`, `stroke: var(--border)`, with right-aligned `12px` monospace edge tags (`+1.0`, `-1.0`).
3. **Axes & Ticks:**
   - No boxed frame or heavy black axis spines.
   - Left (or right, Marquee-style right Y-axis is optional — prefer **left Y-axis with right-edge latest-value pill tags** or clean left Y-axis with generous `48px` left padding) + subtle `1px` bottom baseline (`var(--card-border)`).
   - Tick labels: `12px` monospace (`var(--muted-foreground)`), clean integer/half-step ticks (`-2.0`, `-1.0`, `0.0`, `+1.0`, `+2.0`), auto-thinned X-axis date ticks (`MMM YY` or `YYYY` depending on window).
4. **Series Line Weights & Legend Interactivity:**
   - Primary series strokes: `2.2px` solid (`fill="none"`, `stroke-linejoin="round"`, `stroke-linecap="round"`).
   - Hover focus: hovering a legend chip highlights that curve (`stroke-width: 2.8px`) and subtly dims non-hovered curves (`opacity: 0.28`) for instant visual isolation.
   - Clicking a legend chip toggles the series on/off and rescales the Y-axis smoothly.
5. **Interactive Hover Crosshair & Floating Glass Tooltip:**
   - Mouse/touch move draws a crisp vertical crosshair (`1px`, `stroke-dasharray="3 3"`, `stroke: var(--muted-foreground)`).
   - Active data dots (`r="4"`, fill = series color, `stroke: var(--card)`, `stroke-width="1.5"`) snap to the nearest trading date on every visible curve.
   - Floating glass tooltip card:
     - `background: color-mix(in srgb, var(--card) 94%, transparent)`
     - `backdrop-filter: blur(8px)`
     - `border: 1px solid var(--border)`
     - `border-radius: 8px`, `padding: 10px 12px`, `min-width: 210px`
     - Header: trading date (`YYYY-MM-DD`, bold `12px` monospace) separated by a `1px` hairline.
     - Body: aligned rows with `10px` color dot + series name + right-aligned tabular value (and WoW/daily change where helpful).
     - **Viewport Clamping:** Flip tooltip to the left of the cursor whenever `mouseX > chartWidth * 0.62` so it never clips outside the SVG container or mobile screen.

---

## 7. Component Specifications for All 5 Dashboard Tabs

### Tab 1: Principal Components (Marquee Reconstruction)

- **Hero Marquee Chart Card (Full-Width):**
  - Header row: Title *"GS Risk Appetite Indicator — Principal Components (PC1–PC4)"*, subtitle *"Daily standardized cross-asset macro risk factors (z-score / Marquee scale)"*, right-aligned `Show / Hide Statistics` toggle button.
  - Control row: Left-aligned `Relative Date` pill bar (`1M`–`ALL`); right-aligned interactive 4-PC Legend Chips with exact brand swatches:
    - `■ PC1: Global growth` (`--pc1`: `#0E3B66` / `#4A90E2`)
    - `■ PC2: Monetary policy` (`--pc2`: `#8ABAE0` / `#93C5FD`)
    - `■ PC3: Dollar` (`--pc3`: `#EF7D22` / `#F59242`)
    - `■ PC4: Euro area risk` (`--pc4`: `#8C96A5` / `#9CA6B5`)
  - Main SVG Chart (`height: 380px` desktop, `290px` mobile): Crisp `0` line, 4-PC curves, hover crosshair + frosted tooltip, optional right-edge latest-value callout pills.
  - Collapsible `Statistics` table panel directly beneath the chart (collapsed or expanded via toggle).
- **4-Column PC Telemetry Strip (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4`):**
  - One crisp card per PC with `3px` top accent border in `--pc1`..`--pc4`.
  - Displays: Code + Name (`PC1 · Global growth`), Hero latest level (`+0.84`), WoW delta badge (`+0.12 WoW`), 5Y Z-Score & 5Y Percentile bar (`0`–`100%` horizontal track with marker), inline 60-day SVG sparkline, and concise macro `interpretation` caption.
- **Macro Regime Narrative Banner (Full-Width Card):**
  - Left `4px` accent border in `--primary`.
  - Displays `macro_regime.label`, `regime_tone` pill, `1M Cross-Asset Correlation` radial/bar gauge (`macro_regime.cross_asset_corr_1m`), and `macro_regime.summary` analytical paragraph.

### Tab 2: Headline RAI, Momentum & Asset-Class Subindices

- **Top KPI Row (`grid-cols-2 lg:grid-cols-4 gap-4`):**
  - Card 1: **Headline GS RAI Level** (`headline.value`, `headline.wow_delta`, `regime_label` badge).
  - Card 2: **RAI Momentum** (`headline.momentum`, `headline.momentum_wow`, directional arrow).
  - Card 3: **5Y Historical Percentile** (`headline.percentile_5y`, visual quantile progress bar).
  - Card 4: **1M Cross-Asset Correlation** (`macro_regime.cross_asset_corr_1m`, diversification vs. macro-driven tag).
- **Synchronized 2-Panel SVG Chart (Full-Width, shares `Relative Date` pill bar):**
  - **Top Panel (66% height):** Headline GS RAI line (`--pc1`, `2.4px`) with translucent regime zones (`> +1.0` Euphoria tint, `< -1.0` Stress tint, `0` solid anchor) and subtle area fill.
  - **Bottom Panel (34% height):** RAI Momentum diverging histogram bars (`--success` positive / `--error` negative) synchronized to the exact same hover crosshair date!
- **5 Asset-Class Subindices Strip (`grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3`):**
  - One card per subindex (`Equity`, `Credit`, `Rates`, `FX`, `Safe-Haven / Commodities`): top color swatch, subindex name, indicator count pill (`n=6`), current level, WoW delta badge, and mini percentile meter.
- **5-Subindex Comparative SVG Multi-Line Chart:**
  - Interactive legend toggling all 5 asset-class subindices (`--sub-equity`, `--sub-credit`, `--sub-rates`, `--sub-fx`, `--sub-safe`) over the active `Relative Date` window to inspect cross-asset breadth vs. divergence.

### Tab 3: 27-Component Factor Decomposition & R²

- **Top Analytical Split (`grid-cols-1 lg:grid-cols-12 gap-4`):**
  - **Left (7 cols) — Variance Explained & Cumulative R² SVG Chart:** Combined bar + line chart showing individual variance share of `PC1`–`PC4` (colored with exact `--pc1`..`--pc4` bars) and cumulative explanatory power curve (`%` right axis).
  - **Right (5 cols) — Top Weekly Component Movers Card:** Ranked diverging horizontal bar list of largest absolute `1W Δ` movers across the 27 indicators (`name`, `subindex` pill, `zscore`, `wow_delta`).
- **27-Component Factor Loadings Stacked Horizontal Bar SVG:**
  - Sort selector: `By Subindex` | `By PC1 Loading` | `By Total R²` | `By Latest Z-Score`.
  - Displays each component's signed or variance-contribution decomposition across `PC1`–`PC4` using exact `--pc1`–`--pc4` colors, with hover tooltip showing exact loadings and R².
- **Full 27-Component Quantitative Table:**
  - Filter pills: `All (27)` + 5 Subindex filter pills + `Extreme (|z| ≥ 1.5)` toggle + text search input.
  - Sortable columns (click header for asc/desc): `Indicator`, `Subindex`, `Latest Z-Score` (inline diverging mini-bar), `1W Δ`, `PC1`, `PC2`, `PC3`, `PC4`, `Model R²`, `Dominant Factor` (color-coded PC pill).
  - Mobile (`< 768px`): `overflow-x-auto` wrapper with sticky left `Indicator` column.

### Tab 4: Cross-Asset Betas & Contrarian Signals

- **Cross-Asset Factor Betas Matrix / Grouped Bar SVG:**
  - Toggleable view by factor (`Headline RAI` | `PC1 Global Growth` | `PC2 Monetary Policy` | `PC3 Dollar` | `PC4 Euro Area Risk`).
  - Horizontal diverging bar chart showing standardized sensitivity / beta of major global assets (SPX, SX5E, EM Equities, US 10Y, HY Credit, DXY, Gold, Crude Oil) to 1-unit moves in the selected factor, with `0` centerline and interactive hover tooltip.
- **Contrarian Forward-Return Regime Table & Bar Chart:**
  - Highlights the **currently active RAI bucket** (`contrarian_context.bucket`) with a subtle `--primary` left border (`3px`) and soft tinted row fill.
  - Columns: `RAI Regime Bucket` | `Obs Count` | `SPX 3M Avg` | `SPX 6M Avg` | `SPX 1Y Avg` | `SPX 1Y Hit Rate` (with inline horizontal progress bar).
  - Paired interactive **RAI Level vs. Forward SPX Return Scatter Plot** (inline SVG) highlighting the current observation with a pulsing/ringed `--primary` crosshair dot.
- **Extreme Signal & Regime Alert History Card:**
  - Compact reverse-chronological log of historical extreme RAI / PC breaches (`Date`, `Severity`, `Trigger`, `Level`, `Forward 3M SPX Outcome`).

### Tab 5: Methodology, Calibration & Data Audit

- **GS RAI Construction Architecture (Inline SVG Pipeline Diagram):**
  - Clean 4-stage institutional flow diagram rendered in SVG using semantic tokens:
    `27 Cross-Asset Series` → `Rolling Z-Score Standardization & Sign Alignment` → `5 Subindices & Equal/Risk-Weighted Headline RAI` → `4-Factor PCA (PC1–PC4) & Marquee Scale Calibration`.
- **PCA Sign Convention & Calibration Reference Table:**
  - Documents each PC's economic sign orientation (e.g., `+PC1 = Pro-Growth / Risk-On`, `+PC2 = Hawkish / Tighter Policy`, `+PC3 = Stronger USD`, `+PC4 = Lower Euro Area Stress`), variance share, calibration anchor window, and `calibration_note`.
- **Live Data Quality & Coverage Audit Panel:**
  - 4 KPI tiles (`Active Indicators`, `Sample Start → End`, `Missingness %`, `Latest Refresh HKT`).
  - Per-indicator coverage audit table (`Indicator`, `Source / Ticker`, `Subindex`, `Start Date`, `Latest Date`, `Coverage %`, `Status` badge: `OK` / `STALE` / `PROXY`).

---

## 8. Number Formatting Conventions

| Metric Type | Format Pattern | Example |
|---|---|---|
| Headline RAI / PC Level / Z-Score | Signed 2 decimals (`+0.00` / `-0.00`) | `+0.84`, `-1.26` |
| Weekly Change (`wow_delta`) | Signed 2 decimals with `WoW` or `Δ` label | `+0.14`, `-0.31` |
| Standardized Z-Score (`zscore_5y`) | Signed 2 decimals + `σ` | `+1.15σ`, `-0.48σ` |
| Historical Percentile (`percentile_5y`) | Rounded integer ordinal (`0`–`100`) | `78th`, `12th`, `91st` |
| Forward Returns (`spx_3m_avg`, etc.) | Signed 1 decimal + `%` | `+4.2%`, `-1.8%` |
| Hit Rate (`spx_1y_hit`) / Coverage / Variance Share | 0–1 decimal + `%` | `76%`, `84.3%` |
| Model `R²` / Correlation (`cross_asset_corr_1m`) | 2 decimals (`0.00` or `+0.00`) | `0.86`, `0.42` |
| Missing / Unavailable Values | Em-dash (`—`), never `NaN`, `null`, or `undefined` | `—` |
