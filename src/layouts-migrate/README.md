# Slots & Frames: grid-first OBS layouts

**Idea:** each layout is an HTML page. Its CSS decides where everything goes, and `data-` attributes say which OBS source fills each region and which scene it's in. You measure the page, push, and OBS moves those sources onto exactly the boxes the CSS drew. No extra scenes are created.

```
melee-layout.html ──(Export slots)──► melee-layout.slots.json ──(slot-generator.py push)──► [SCENE] Melee
  CSS    = where                        generated, don't edit                        Framed Camera → 16,20 576×324
  data-* = what + which scene                                                        Chat          → 4,364 600×712
  also the visible frame in OBS                                                      Melee capture → 608,4 1308×1072
```

The same HTML file is also the browser source that draws the panels in OBS. The frame and the positions come from one file, so they can't disagree.

It works for **vertical canvases** too (Aitum Vertical): a layout says which canvas it targets, is measured at 1080×1920, and the script positions sources in that canvas's scenes.

> Earlier versions of this doc used `[SLOT]` scenes as an in-between layer. With the grid as the source of truth they added clutter without benefit, so sources are now positioned directly inside their scenes. If you created `[SLOT] Melee · …` scenes with the earlier script, delete them.

---

## 1. Concepts

- **Layout page:** your HTML/CSS. It's the authoring tool, and its own browser source in OBS (e.g. `[BROWSER] Melee Layout`). It only draws decoration: panels, borders, backgrounds.
- **Slot:** a tagged region in the layout. "This source, in this scene, goes exactly here."
- **What's authoritative:** the CSS for geometry, the `data-` attributes for contents. `*.slots.json` is a generated hand-off, like a lockfile.
- **Reuse** happens in CSS (shared variables and classes). If two layouts share a class, they share positions.
- **Canvas:** OBS's main canvas (1920×1080) or another one, like Aitum Vertical (1080×1920). Each layout targets one canvas. Sources are shared across canvases, and scenes belong to one canvas.

## 2. Tagging a layout

```html
<main class="container" data-layout="Melee" data-scene="[SCENE] Melee">
  <div class="section corner">
    <div class="cam-box" data-slot="cam" data-source="[COMPOSE] Framed Camera"></div>
  </div>
  <div class="section chat" data-slot="chat" data-source="[BROWSER] [MELEE] Streamlabs Chat"></div>
  <div class="game-area" data-slot="game" data-source="[GAME SOURCE] Melee" data-crop="404 0 404 0"></div>
</main>
```

| Attribute | On | Meaning |
|---|---|---|
| `data-layout` | container | Layout name, used in messages: `Melee · Cam` |
| `data-scene` | container | **Required.** The OBS scene whose sources get positioned |
| `data-canvas` | container | OBS canvas name, e.g. `Aitum Vertical`. Leave it off for the main canvas. |
| `data-canvas-size` | container | Size to measure at, e.g. `1080x1920`. Defaults to `1920x1080`. Must match that canvas in OBS. |
| `data-slot` | region | Slot id, unique within the layout |
| `data-source` | region | Exact OBS source name; must appear once, at top level, in the scene |
| `data-fit` | region | `bounds` (default): scale into the box keeping aspect, like `object-fit: contain`. For cameras, captures and media. `cover`: scale until the box is filled, like `object-fit: cover`, but the overflow spills past the box, so use it only on boxes touching the canvas edges (blurred full-canvas backgrounds). `native`: **push resizes the source itself** to the box (browser and color sources only), so it fills the box exactly. |
| `data-zoom` | region | `native` only, like CSS `zoom`. `0.75` renders the source at 1/0.75 of the box (more room, smaller-looking text) and shows it at 0.75; `1.28` makes it bigger. |
| `data-crop` | region | Optional `"left top right bottom"` crop, applied before fitting |
| `data-slot-name` | region | Optional override for the label after `·` |

**CSS rules for slot regions**
1. **Make the box the shape of what fills it.** For a 16:9 camera in a non-16:9 panel, use an inner element with `aspect-ratio: 16/9`.
2. **Fixed tracks only** (`px`, `fr`, `vw`/`vh`). Never put a slot region in an `auto` or content-sized row.
3. **Explicit grid areas** when one region overlaps others (like `.game-area` spanning the right column).

**Render size vs position**
- A source's *position* can differ per scene, but its *render size* (a browser source's width/height) is one setting shared everywhere, on every canvas. If two layouts need the same browser source at different `native` sizes, `push` refuses. Use a separate source, or share the box size through CSS (as `.side` and `.now-playing` do).
- Resizing a browser source reloads it, so don't push mid-stream.

**OBS rules for slotted sources**
- **Once per scene, at top level.** If a source appears twice, `push` refuses because it can't tell which copy to move. Grouped items have transforms relative to their group, so `push` refuses those too; move the source out of the group.
- **Pushed items get locked.** That only stops accidental drags in the UI; `push` can still move them.

## 3. Workflow

**Once**
1. Install Python, then run `py -m pip install obsws-python`.
2. In OBS: Tools → WebSocket Server Settings → Enable. Note the password, or set the `OBS_WS_PASSWORD` environment variable.
3. Layout:
   ```
   S:\Morklympious\streaming\
     stream-tools\slot-generator.py
     stream-tools\slots\*.slots.json               (exports go here)
     browser-sources\slots-export.js
     browser-sources\layouts\melee-layout.html
     browser-sources\layouts\vertical-melee.html   (vertical)
     browser-sources\layouts\shared.css            (16:9 templates)
     browser-sources\layouts\game-*.html           (16:9 templates)
   ```
   Every layout page loads `../slots-export.js`, so keep it one folder above `layouts`.
4. For vertical layouts: OBS needs **obs-websocket 5.7 or newer**, which added canvas support to scene requests. The script checks this and refuses vertical layouts on older versions, while still pushing horizontal ones.

**Each time you change a layout**
1. Edit the CSS and open the page in Chrome. Press Ctrl+Shift+M for the device toolbar, type the layout's canvas size (**1920 × 1080**, or **1080 × 1920** for vertical), zoom **100%**. DevTools shrinks a tall preview to fit your screen; that's fine. Pink outlines show each slot's label, scene, canvas, source, size and position.
2. Click **Export slots** and move the file from Downloads into `stream-tools\slots\`. Export is disabled unless the viewport matches the layout's canvas size.
3. From `S:\Morklympious\streaming\stream-tools`, with OBS running:
   ```powershell
   py .\slot-generator.py push .\slots\*.slots.json --dry-run   # what would change
   py .\slot-generator.py push .\slots\*.slots.json             # do it
   ```
   The command (`push` or `status`) always comes right after the script name. Don't add `-c` or any other flag before the script; `py` just takes the filename.
   - Unchanged items report `= already in place`, so it's safe to re-run.
   - A source that isn't in its scene is reported. `--add-missing` adds it on top; then drag it to the right layer.
   - It skips a layout whose canvas doesn't exist in OBS, or is a different size from what it was measured at.
   - It stops before changing anything if two files position the same source in the same scene differently, or need the same browser source at two different `native` sizes.
   - Exports from before canvas support still work; they're treated as main-canvas layouts.
4. Refresh the layout's browser source in OBS so the frame matches.

**Any time:** `py .\slot-generator.py status .\slots\*.slots.json` gives a read-only report. `✓` means in place, `~` means drifted (dragged or resized by hand), `✗` means missing, duplicated or grouped.

## 4. Melee, measured

The grid works out to 1920×1080 with 4px padding and gap, a 600px left column (31.25vw), and rows split 3fr/6fr.

| Slot | Rect (x, y, w × h) | Source | Was (hand-placed) |
|---|---|---|---|
| Melee · Cam | 16, 20, 576 × 324 | `[COMPOSE] Framed Camera` | 13, 19 at 0.30 scale |
| Melee · Chat | 4, 364, 600 × 712 | `[BROWSER] [MELEE] Streamlabs Chat` | 9, 370 at 0.74 scale, rendering 800×950 |
| Melee · Game | 608, 4, 1308 × 1072 | `[GAME SOURCE] Melee` | 607, 7, crop 401/396 |

- The camera is a 16:9 box centred in the 600×356 corner with a 12px inset.
- Chat is `native` with `zoom 0.75`: push makes the widget render at 800×949 and shows it at 0.75, the same text size as before but filling the box exactly (600 × 711.75; half-pixel rounding is fine).
- Melee is shown at **73:60** (Slippi's Melee aspect), not 4:3. The crop assumes a **2560×1440** Dolphin window (1752px of picture, 404px of bar each side), giving a 1304×1072 picture centred in the column. If the window size changes, update `data-crop`.

## 5. Vertical (Aitum Vertical canvas)

Your vertical scenes live on an OBS canvas named **Aitum Vertical** (1080×1920), alongside the main canvas. A vertical layout is an ordinary layout page with two more attributes:

```html
<main class="layout" data-layout="Melee V" data-scene="[SCENE-V] Melee"
      data-canvas="Aitum Vertical" data-canvas-size="1080x1920">
```

- **Measure it at 1080 × 1920** in the DevTools device toolbar.
- **In OBS, the page is a 1080×1920 browser source** inside the vertical scene.
- **Vertical scenes can use main-canvas scenes as sources** (e.g. `[COMPOSE] Framed Camera`); the script allows that.
- **Push both canvases in one go:** `py .\slot-generator.py push .\slots\*.slots.json`.

**Template: `vertical-melee.html`**, built on your real `[SCENE-V] Melee` sources:

| Slot | Rect (x, y, w × h) | Source | Notes |
|---|---|---|---|
| Melee V · Background | 0, 0, 1080 × 1920 | `Source Clone 4` (blurred Melee clone) | `cover`, crop 404/404 so the bars stay out of the blur |
| Melee V · Cam | 28, 28, 1024 × 576 | `[COMPOSE] Framed Camera` | 16:9 |
| Melee V · Game | 28, 628, 1024 × 842 | `[GAME SOURCE] Melee` | 73:60, crop 404/404; true height is 841.6, OBS centres it |
| Melee V · Now Playing | 28, 1700, 1024 × 192 | `[BROWSER] Spotify Now Playing` | `native`, zoom 1.28: keeps its 800×150 render, shown 1.28× larger |

Layer order in `[SCENE-V] Melee` (top → bottom): camera, game, Now Playing → the layout page → `Source Clone 4`. Things you can remove after switching: `Source Clone 3` (an empty clone), `[BACKGROUND] Light Border` (the CSS ring replaces it), and the extra `[GAME SOURCE] Fullscreen Game` item, if it's not doing anything there.

**Vertical patterns to try next**
- **Stacked** (the template): camera, game band, extras. Simple, and the whole game stays visible.
- **Game band + HUD crops:** the game in the middle, with `Clone - … (Health)` / `(Powers)` style crops as their own slots around it. Each crop is a slot with `data-crop`, so your CSS places the HUD pieces.
- **Camera-first** (Just Chatting): camera large on top, chat filling the bottom half.

## 6. Layout patterns for 16:9 games

Templates in `browser-sources/layouts/`, all sharing `shared.css` (palette, 4px gaps, `--game-w`, the side column, rings). Their source and scene names use the new kebab-case style (`cap-game`, `compose-camera-bare`, `widget-chat`, `scene-game-sidebar`). Create those in OBS, or edit the attributes to match your names.

| Pattern | File | Game | Camera | Covers the game? | Best for |
|---|---|---|---|---|---|
| Fullscreen + corner cam | `game-corner-cam.html` | 1920×1080 (100%) | 320×320 square, pick a corner | Yes, one corner | Games with a quiet corner; maximum picture |
| Sidebar | `game-sidebar.html` | 1440×810 (75%), centred | 468×624 portrait (3:4) | Never | HUD-heavy games; bands above/below for title and music |
| L-shape | `game-lshape.html` | 1440×810 (75%), top-left | 468×624 portrait (3:4) | Never | Same as sidebar, with one deep strip (258px) for alerts and music |

**Why 75%:** 1440 × 810 is an exact 0.75 scale of a 1080p capture, so the picture stays sharp and every box lands on whole pixels. The side column is whatever is left (468px). To try 80%, set `--game-w: 1536px`; the game becomes 1536×864 and the column 372px. Re-export after changing it.

**Camera crops for these:** each crops a 1920×1080 camera scene, then fits the result.
- Square 1:1: `data-crop="420 0 420 0"` (1080×1080)
- Portrait 3:4: `data-crop="555 0 555 0"` (810×1080)
- Portrait 9:16: `data-crop="656 0 656 0"` (608×1080), taller and narrower
- Shift the left/right values (keeping their sum) if you don't sit centred.

Use a **bare camera scene** (`compose-camera-bare`: webcam only, mirrored, no caption, logo or border) for cropped cameras. Cropping Framed Camera would cut its caption and logo. The layout's CSS ring or panel replaces the border.

**Other patterns worth trying later**
- **Inset frame:** the game at about 93% (1792×1008) in a framed panel, with the camera breaking out over the frame's corner, so it only covers margin.
- **Just Chatting / reaction:** a large camera with a small game or content box. It's the same grid with the columns swapped.
- **Circle cam:** a square slot with `border-radius: 50%` on a ring in CSS. The video stays square in OBS, so it needs an OBS image mask filter to match.

## 7. Naming scheme

| Prefix | Role | Examples |
|---|---|---|
| `[SCENE]` / `[SCENE-V]` | What you go live on | `[SCENE] Melee` |
| `[COMPOSE]` | Reusable part: what it is, not where it goes | `[COMPOSE] Framed Camera` |
| `[CAP]` | Raw capture, one per app | `[CAP] Game · Melee (Dolphin)` |
| `[WIDGET]` | Third-party browser widgets | `[WIDGET] Chat · jChat` |
| `[FX]` | Meme clips | `[FX] Corner · Catjam` |
| `[CLONE]` | Source clones, named for purpose | `[CLONE] Melee · Blur BG` |

If you rename a source in OBS, update its `data-source` and re-export. `push` reports sources it can't find.

## 8. Next

- Try `vertical-melee.html`: export at 1080×1920, run `status` first to confirm the script can see `[SCENE-V] Melee`, then push.
- Pick a 16:9 pattern, create its scene and sources, export, push.
- Tag the next existing layout (Segmented / Bleedecember). Move the camera in `[GAME] Fullscreen` out of its groups first.
- Optional: an alias file (`sources.json`) mapping short names to OBS names, so renames touch one place.
- Rename sources to the scheme and fold duplicate captures into one `[CAP]` each.
