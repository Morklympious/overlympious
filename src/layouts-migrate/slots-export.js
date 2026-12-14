/*
 * slots-export.js
 * ------------------------------------------------------------------
 * Turns a layout page into slot data for OBS.
 *
 * The layout's CSS decides WHERE things go. The data attributes say
 * WHAT goes there, and in which OBS scene:
 *
 *   <main data-layout="Melee" data-scene="[SCENE] Melee">
 *     <div data-slot="cam" data-source="[COMPOSE] Framed Camera"></div>
 *   </main>
 *
 * This script finds every [data-slot] element, reads where the browser
 * actually drew it (getBoundingClientRect), and exports that as JSON.
 * slots.py then finds each source inside the layout's scene and moves it
 * onto that rect.
 *
 * Behaviour:
 *   - Inside OBS (window.obsstudio exists): does nothing. The page is just your frame.
 *   - In a normal browser: draws an outline over each slot and shows a toolbar
 *     with "Export slots" (downloads JSON) and "Copy JSON".
 *   - Press D to hide or show the overlay.
 *   - From the DevTools console: slotsExport.measure() returns the data.
 *
 * Measurements are only valid at exactly 1920x1080 CSS pixels, because the
 * layout uses vw/vh. Use DevTools' device toolbar (Ctrl+Shift+M), set it to
 * 1920 x 1080, and keep the zoom at 100%. Export is disabled otherwise.
 */
(function () {
    "use strict";

    // In OBS this page is a browser source. Don't draw any debug UI there.
    if (window.obsstudio) {
        return;
    }

    // Must match OBS: Settings -> Video -> Base (Canvas) Resolution.
    const CANVAS = { width: 1920, height: 1080 };

    // ----------------------------------------------------------------
    // Measuring
    // ----------------------------------------------------------------

    // "cam" -> "Cam", "game-area" -> "Game Area"
    function titleCase(text) {
        return text
            .split(/[-_\s]+/)
            .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
            .join(" ");
    }

    // "404 0 404 0" -> [404, 0, 404, 0]. Returns null if malformed.
    function parseCrop(text) {
        if (!text) {
            return [0, 0, 0, 0];
        }
        const parts = text.trim().split(/\s+/).map(Number);
        const valid = parts.length === 4 && parts.every((n) => Number.isInteger(n) && n >= 0);
        return valid ? parts : null;
    }

    // Rounds a measured value to a whole pixel. If the browser produced a
    // fraction (e.g. from fr or vw maths), record a warning so you know the
    // OBS box is up to half a pixel off from what CSS drew.
    function toPixel(value, label, warnings) {
        const rounded = Math.round(value);
        if (Math.abs(value - rounded) > 0.01) {
            warnings.push(`${label} is ${value.toFixed(2)}px, rounded to ${rounded}px`);
        }
        return rounded;
    }

    // Reads one [data-slot] element into a plain object.
    function readSlot(el, layoutName, warnings) {
        const id = el.dataset.slot;
        const where = `${layoutName} / ${id}`;

        const source = el.dataset.source;
        if (!source) {
            warnings.push(`${where}: no data-source, skipped`);
            return null;
        }

        const fit = el.dataset.fit || "bounds";
        if (fit !== "bounds" && fit !== "native") {
            warnings.push(`${where}: data-fit must be "bounds" or "native", got "${fit}"`);
            return null;
        }

        const crop = parseCrop(el.dataset.crop);
        if (!crop) {
            warnings.push(`${where}: data-crop must be four whole numbers "left top right bottom"`);
            return null;
        }

        // Position relative to the top-left of the viewport. The page never
        // scrolls (it's exactly one screen), so this equals canvas coordinates.
        const box = el.getBoundingClientRect();
        const rect = [
            toPixel(box.left, `${where} x`, warnings),
            toPixel(box.top, `${where} y`, warnings),
            toPixel(box.width, `${where} width`, warnings),
            toPixel(box.height, `${where} height`, warnings),
        ];

        if (rect[2] === 0 || rect[3] === 0) {
            warnings.push(`${where}: box has zero size (is it display:none or empty?)`);
        }

        return {
            id: id,
            // Human-readable name for messages: "Melee · Cam". Override with data-slot-name="...".
            label: `${layoutName} · ${el.dataset.slotName || titleCase(id)}`,
            source: source,
            fit: fit,
            crop: crop,
            rect: rect,
        };
    }

    // Measures every layout on the page. Returns { data, warnings }.
    function measure() {
        const warnings = [];
        const layouts = [];

        document.querySelectorAll("[data-layout]").forEach((layoutEl) => {
            const name = layoutEl.dataset.layout;
            const slots = [];
            const seenIds = new Set();
            const seenSources = new Set();

            // slots.py positions sources inside this scene, so it's required.
            if (!layoutEl.dataset.scene) {
                warnings.push(`${name}: no data-scene, so slots.py won't know which OBS scene to update`);
            }

            // Only slots whose nearest layout is this one. That way layouts can
            // live side by side in one page later without mixing up their slots.
            layoutEl.querySelectorAll("[data-slot]").forEach((el) => {
                if (el.closest("[data-layout]") !== layoutEl) {
                    return;
                }
                if (seenIds.has(el.dataset.slot)) {
                    warnings.push(`${name}: duplicate data-slot "${el.dataset.slot}", second one skipped`);
                    return;
                }
                seenIds.add(el.dataset.slot);

                const slot = readSlot(el, name, warnings);
                if (!slot) {
                    return;
                }
                // One source can only be in one place per scene.
                if (seenSources.has(slot.source)) {
                    warnings.push(`${name}: "${slot.source}" is used by two slots, second one skipped`);
                    return;
                }
                seenSources.add(slot.source);
                slots.push(slot);
            });

            layouts.push({
                name: name,
                scene: layoutEl.dataset.scene || null,
                slots: slots,
            });
        });

        // A data-slot outside any data-layout would otherwise be silently ignored.
        document.querySelectorAll("[data-slot]").forEach((el) => {
            if (!el.closest("[data-layout]")) {
                warnings.push(`data-slot "${el.dataset.slot}" is not inside a data-layout, ignored`);
            }
        });

        const data = {
            version: 2,
            page: location.pathname.split("/").pop(),
            exportedAt: new Date().toISOString(),
            canvas: CANVAS,
            layouts: layouts,
        };
        return { data, warnings };
    }

    function viewportIsCanvas() {
        return window.innerWidth === CANVAS.width && window.innerHeight === CANVAS.height;
    }

    // ----------------------------------------------------------------
    // Exporting
    // ----------------------------------------------------------------

    function exportFileName() {
        // melee-layout.html -> melee-layout.slots.json
        const page = location.pathname.split("/").pop() || "layout.html";
        return page.replace(/\.html?$/i, "") + ".slots.json";
    }

    function downloadJson() {
        const { data } = measure();
        const blob = new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" });
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = exportFileName();
        link.click();
        URL.revokeObjectURL(link.href);
    }

    function copyJson(button) {
        const { data } = measure();
        navigator.clipboard.writeText(JSON.stringify(data, null, 2)).then(
            () => flash(button, "Copied"),
            () => flash(button, "Copy failed")
        );
    }

    function flash(button, text) {
        const original = button.textContent;
        button.textContent = text;
        setTimeout(() => (button.textContent = original), 1200);
    }

    // ----------------------------------------------------------------
    // Debug overlay (browser only)
    // ----------------------------------------------------------------
    // Everything below lives in one fixed-position layer added at the end of
    // <body>. It never changes the layout's own elements, so it can't affect
    // what gets measured.

    const STYLE = `
        #slots-overlay { position: fixed; inset: 0; pointer-events: none; z-index: 2147483647;
                         font: 13px/1.3 ui-monospace, Consolas, monospace; }
        #slots-overlay.hidden .slot-outline { display: none; }
        .slot-outline { position: absolute; outline: 2px dashed #ff3db8; background: rgba(255, 61, 184, 0.08); }
        .slot-outline span { position: absolute; left: 4px; top: 4px; padding: 3px 6px;
                             background: #ff3db8; color: #fff; white-space: pre; }
        #slots-toolbar { position: absolute; right: 12px; bottom: 12px; pointer-events: auto;
                         background: rgba(10, 12, 18, 0.92); color: #eee; padding: 10px 12px;
                         border-radius: 8px; max-width: 560px; }
        #slots-toolbar button { font: inherit; margin: 6px 6px 0 0; padding: 4px 10px; cursor: pointer; }
        #slots-toolbar button:disabled { cursor: not-allowed; opacity: 0.5; }
        #slots-toolbar .bad { color: #ff8080; }
        #slots-toolbar .ok { color: #7dffa0; }
        #slots-toolbar ul { margin: 6px 0 0 16px; padding: 0; color: #ffd27a; }
    `;

    function buildOverlay() {
        const style = document.createElement("style");
        style.textContent = STYLE;
        document.head.appendChild(style);

        const overlay = document.createElement("div");
        overlay.id = "slots-overlay";
        overlay.innerHTML = `
            <div id="slots-toolbar">
                <div id="slots-status"></div>
                <button id="slots-export">Export slots</button>
                <button id="slots-copy">Copy JSON</button>
                <ul id="slots-warnings"></ul>
            </div>`;
        document.body.appendChild(overlay);

        overlay.querySelector("#slots-export").addEventListener("click", downloadJson);
        overlay.querySelector("#slots-copy").addEventListener("click", (e) => copyJson(e.target));

        window.addEventListener("keydown", (e) => {
            if (e.key.toLowerCase() === "d") {
                overlay.classList.toggle("hidden");
            }
        });

        return overlay;
    }

    // Redraws outlines and the status line. Runs on load and on every resize.
    function render(overlay) {
        const { data, warnings } = measure();

        overlay.querySelectorAll(".slot-outline").forEach((el) => el.remove());
        for (const layout of data.layouts) {
            for (const slot of layout.slots) {
                const [x, y, w, h] = slot.rect;
                const outline = document.createElement("div");
                outline.className = "slot-outline";
                Object.assign(outline.style, { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` });
                outline.innerHTML = "<span></span>";
                outline.firstChild.textContent =
                    `${slot.label}  →  ${layout.scene || "(no data-scene)"}\n${slot.source}\n` +
                    `${w}×${h} at ${x},${y}  fit:${slot.fit}` +
                    (slot.crop.some((n) => n > 0) ? `  crop:${slot.crop.join(" ")}` : "");
                overlay.prepend(outline);
            }
        }

        const ok = viewportIsCanvas();
        const slotCount = data.layouts.reduce((n, l) => n + l.slots.length, 0);
        const status = overlay.querySelector("#slots-status");
        status.innerHTML = ok
            ? `<span class="ok">Viewport ${innerWidth}×${innerHeight} ✓</span> · ${slotCount} slot(s)`
            : `<span class="bad">Viewport is ${innerWidth}×${innerHeight}, needs ${CANVAS.width}×${CANVAS.height}.</span>
               Use the DevTools device toolbar (Ctrl+Shift+M) at 100% zoom.`;

        // Wrong-size measurements would put things in the wrong place in OBS,
        // so don't allow exporting them at all.
        overlay.querySelector("#slots-export").disabled = !ok;
        overlay.querySelector("#slots-copy").disabled = !ok;

        const list = overlay.querySelector("#slots-warnings");
        list.innerHTML = "";
        for (const warning of warnings) {
            const item = document.createElement("li");
            item.textContent = warning;
            list.appendChild(item);
        }
    }

    // Wait for web fonts, so text can't shift a region after we've measured it.
    document.fonts.ready.then(() => {
        const overlay = buildOverlay();
        render(overlay);
        window.addEventListener("resize", () => render(overlay));
    });

    // Handy from the console, and used by tests.
    window.slotsExport = { measure, downloadJson };
})();
