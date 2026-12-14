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
 * Canvases (e.g. Aitum Vertical):
 *   <main data-layout="Melee V" data-scene="[SCENE-V] Melee"
 *         data-canvas="Aitum Vertical" data-canvas-size="1080x1920">
 *   data-canvas       OBS canvas name. Leave it off for the main canvas.
 *   data-canvas-size  size to measure at. Defaults to 1920x1080.
 *
 * Measurements are only valid when the browser viewport is exactly the
 * canvas size in CSS pixels, because layouts use vw/vh. Use DevTools' device
 * toolbar (Ctrl+Shift+M), type that size in, and keep the zoom at 100%.
 * Export is disabled otherwise. A tall size like 1080x1920 is fine: DevTools
 * shrinks the preview to fit your screen without changing the CSS pixels.
 */
(function () {
    "use strict";

    // In OBS this page is a browser source. Don't draw any debug UI there.
    if (window.obsstudio) {
        return;
    }

    // OBS's main canvas (Settings -> Video -> Base (Canvas) Resolution).
    // Layouts for other canvases say their size with data-canvas-size.
    const DEFAULT_CANVAS_SIZE = { width: 1920, height: 1080 };

    // "1080x1920" -> { width: 1080, height: 1920 }. Returns null if malformed.
    function parseSize(text) {
        const match = /^\s*(\d+)\s*x\s*(\d+)\s*$/i.exec(text || "");
        return match ? { width: Number(match[1]), height: Number(match[2]) } : null;
    }

    // The canvas a layout element targets: { name, width, height }.
    // name is null for OBS's main canvas.
    function layoutCanvas(layoutEl, warnings) {
        let size = DEFAULT_CANVAS_SIZE;
        if (layoutEl.dataset.canvasSize) {
            size = parseSize(layoutEl.dataset.canvasSize);
            if (!size) {
                warnings.push(`${layoutEl.dataset.layout}: data-canvas-size must look like "1080x1920"`);
                size = DEFAULT_CANVAS_SIZE;
            }
        }
        return { name: layoutEl.dataset.canvas || null, width: size.width, height: size.height };
    }

    // The viewport this page has to be measured at. Every layout on one page
    // must agree, since there's only one viewport. Returns null if they don't.
    function requiredViewport() {
        const sizes = new Set();
        document.querySelectorAll("[data-layout]").forEach((el) => {
            const { width, height } = layoutCanvas(el, []);
            sizes.add(`${width}x${height}`);
        });
        if (sizes.size > 1) {
            return null;
        }
        const only = sizes.size === 1 ? [...sizes][0] : `${DEFAULT_CANVAS_SIZE.width}x${DEFAULT_CANVAS_SIZE.height}`;
        return parseSize(only);
    }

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

        // bounds: fit inside the box (CSS object-fit: contain)
        // cover:  fill the box, overflow spills past it (for full-canvas blurred backgrounds)
        // native: the source renders at the box size itself (browser/color sources)
        const fit = el.dataset.fit || "bounds";
        if (!["bounds", "cover", "native"].includes(fit)) {
            warnings.push(`${where}: data-fit must be "bounds", "cover" or "native", got "${fit}"`);
            return null;
        }

        const crop = parseCrop(el.dataset.crop);
        if (!crop) {
            warnings.push(`${where}: data-crop must be four whole numbers "left top right bottom"`);
            return null;
        }

        // data-zoom works like CSS zoom, for native slots only: 0.75 renders the
        // source at 1/0.75 of the box (so text looks smaller) and scales it to fit.
        let zoom = 1;
        if (el.dataset.zoom !== undefined) {
            zoom = Number(el.dataset.zoom);
            if (!(zoom > 0)) {
                warnings.push(`${where}: data-zoom must be a number above 0, got "${el.dataset.zoom}"`);
                return null;
            }
            if (fit !== "native") {
                warnings.push(`${where}: data-zoom only applies to data-fit="native", ignored`);
                zoom = 1;
            }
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
            zoom: zoom,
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
                canvas: layoutCanvas(layoutEl, warnings),
                slots: slots,
            });
        });

        if (!requiredViewport()) {
            warnings.push("layouts on this page have different data-canvas-size values; put each canvas size in its own page");
        }

        // A data-slot outside any data-layout would otherwise be silently ignored.
        document.querySelectorAll("[data-slot]").forEach((el) => {
            if (!el.closest("[data-layout]")) {
                warnings.push(`data-slot "${el.dataset.slot}" is not inside a data-layout, ignored`);
            }
        });

        // Version 3: each layout carries its own canvas (name + size).
        const data = {
            version: 3,
            page: location.pathname.split("/").pop(),
            exportedAt: new Date().toISOString(),
            layouts: layouts,
        };
        return { data, warnings };
    }

    function viewportMatches() {
        const want = requiredViewport();
        return !!want && window.innerWidth === want.width && window.innerHeight === want.height;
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
        .slot-outline.full span { top: auto; bottom: 4px; }  /* full-canvas slots: keep out of the way */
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
                if (x === 0 && y === 0 && w === innerWidth && h === innerHeight) {
                    outline.classList.add("full");
                }
                Object.assign(outline.style, { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` });
                outline.innerHTML = "<span></span>";
                outline.firstChild.textContent =
                    `${slot.label}  →  ${layout.scene || "(no data-scene)"}` +
                    (layout.canvas.name ? `  [${layout.canvas.name}]` : "") +
                    `\n${slot.source}\n` +
                    `${w}×${h} at ${x},${y}  fit:${slot.fit}` +
                    (slot.zoom !== 1 ? `  zoom:${slot.zoom}` : "") +
                    (slot.crop.some((n) => n > 0) ? `  crop:${slot.crop.join(" ")}` : "");
                overlay.prepend(outline);
            }
        }

        const ok = viewportMatches();
        const want = requiredViewport();
        const slotCount = data.layouts.reduce((n, l) => n + l.slots.length, 0);
        const canvasNames = [...new Set(data.layouts.map((l) => l.canvas.name || "main canvas"))].join(", ");
        const status = overlay.querySelector("#slots-status");
        if (ok) {
            status.innerHTML = `<span class="ok">Viewport ${innerWidth}×${innerHeight} ✓</span> · ${slotCount} slot(s) · `;
            status.append(canvasNames); // appended as text, since canvas names come from the page
        } else if (want) {
            status.innerHTML = `<span class="bad">Viewport is ${innerWidth}×${innerHeight}, needs ${want.width}×${want.height}.</span>
               Use the DevTools device toolbar (Ctrl+Shift+M) at 100% zoom.`;
        } else {
            status.innerHTML = `<span class="bad">Layouts on this page need different viewport sizes.</span>`;
        }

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
