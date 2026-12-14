#!/usr/bin/env python3
"""
slot-generator.py: position OBS sources from exported layout slots, over obs-websocket.

Each layout says which OBS scene it belongs to (data-scene) and which source
fills each region (data-source). `push` finds that source inside that scene
and sets its transform to the region's rect. No extra scenes are created.

For data-fit="native" (browser and color sources), push also sets the source's
own width/height so it renders at the box size, divided by data-zoom if given.

Layouts with data-canvas (e.g. "Aitum Vertical") target that canvas's scenes.
That needs obs-websocket 5.7 or newer, which added canvas support.

    py .\\slot-generator.py push   .\\slots\\*.slots.json --dry-run   show what would change
    py .\\slot-generator.py push   .\\slots\\*.slots.json             apply it
    py .\\slot-generator.py status .\\slots\\*.slots.json             read-only report
    py .\\slot-generator.py inspect "[SCENE-V] Melee" --canvas "Aitum Vertical"
                                                                    read-only: what OBS reports for a scene

Options:
    --add-missing   if a source isn't in its scene yet, add it (on top) and position it
    --host localhost --port 4455 --password ...   (or set OBS_WS_PASSWORD)

Needs:  py -m pip install obsws-python
"""
import argparse
import getpass
import glob
import json
import logging
import os
import re
import sys

# Alignment flags from libobs: LEFT=1, RIGHT=2, TOP=4, BOTTOM=8, centre=0.
ALIGN_TOP_LEFT = 1 | 4
ALIGN_CENTER = 0

# Export formats this script understands.
#   2: one canvas per file (always the main canvas)
#   3: each layout says its own canvas (name + size)
EXPORT_VERSIONS = {2, 3}

# obs-websocket added canvasUuid to scene requests in 5.7.0.
CANVAS_SUPPORT = (5, 7, 0)

# Source kinds whose own render size is a setting we can change.
# Cameras, game/window captures and media files get their size from the device,
# window or file, so they use fit "bounds" or "cover" instead.
RESIZABLE_KINDS = {"browser_source", "color_source", "color_source_v3"}


def render_size(slot):
    """How big the source itself should render for a "native" slot.

    zoom works like CSS zoom: 0.75 renders the source at 1/0.75 of the box
    (more room, so smaller-looking text), then scales it to fill the box.
    Crop is added back on, since it's removed before display."""
    x, y, w, h = slot["rect"]
    zoom = slot.get("zoom", 1)
    left, top, right, bottom = slot["crop"]
    return (round(w / zoom) + left + right, round(h / zoom) + top + bottom)


def canvas_label(canvas_name):
    return canvas_name or "main canvas"


# ---------------------------------------------------------------------------
# Loading exported slot files
# ---------------------------------------------------------------------------

def expand(patterns):
    """Expand globs ourselves, since Windows shells don't."""
    paths = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern))
        paths.extend(matches if matches else [pattern])
    return paths


def load_layouts(paths):
    """Read every .slots.json file and return a flat list of layouts.

    Every layout ends up with layout["canvas"] = {"name", "width", "height"},
    where name is None for OBS's main canvas.

    Refuses to continue if two layouts would position the same source in the
    same scene differently (the last one would silently win), or need the same
    source at two different render sizes."""
    layouts = []
    claimed = {}  # (canvas, scene, source) -> (rect info, file)
    sizes = {}    # source -> (render size, file): a source has ONE render size everywhere

    for path in paths:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
        version = doc.get("version")
        if version not in EXPORT_VERSIONS:
            sys.exit(f"{path}: export version {version!r} isn't supported "
                     f"(expected one of {sorted(EXPORT_VERSIONS)}). "
                     "Re-export it with the current slots-export.js.")

        for layout in doc["layouts"]:
            if version == 2:
                # Version 2 files predate canvases: everything is on the main canvas.
                layout["canvas"] = {"name": None, **doc["canvas"]}
            layout["file"] = path
            layouts.append(layout)

            for slot in layout["slots"]:
                slot.setdefault("zoom", 1)
                key = (layout["canvas"]["name"], layout.get("scene"), slot["source"])
                spec = (slot["fit"], tuple(slot["crop"]), tuple(slot["rect"]), slot["zoom"])
                if key in claimed and claimed[key][0] != spec:
                    sys.exit(f"'{slot['source']}' in '{key[1]}' ({canvas_label(key[0])}) is positioned "
                             f"differently by {claimed[key][1]} and {path}")
                claimed[key] = (spec, path)

                # Positions can differ per scene, but a source renders at one size,
                # on every canvas, because sources are shared between canvases.
                if slot["fit"] == "native":
                    size = render_size(slot)
                    prev = sizes.get(slot["source"])
                    if prev and prev[0] != size:
                        sys.exit(f"'{slot['source']}' needs to render at {prev[0][0]}x{prev[0][1]} for "
                                 f"{prev[1]} but {size[0]}x{size[1]} for {path}. A source has one render "
                                 "size, so use a separate source for one of them.")
                    sizes[slot["source"]] = (size, path)

    if not layouts:
        sys.exit("no layouts found")
    return layouts


# ---------------------------------------------------------------------------
# OBS connection
# ---------------------------------------------------------------------------

def connect(args):
    """Open a request client. Kept as its own function so tests can replace it."""
    import obsws_python as obsws

    # obsws-python logs full tracebacks on every failed request; we report errors ourselves.
    logging.getLogger("obsws_python").setLevel(logging.CRITICAL)

    password = args.password or os.environ.get("OBS_WS_PASSWORD")
    if password is None:
        password = getpass.getpass("OBS websocket password (blank if none): ")
    try:
        return obsws.ReqClient(host=args.host, port=args.port, password=password, timeout=5)
    except Exception as e:  # refused, timed out, bad password...
        sys.exit(f"Couldn't connect to OBS at {args.host}:{args.port} ({e}).\n"
                 "Is OBS running with Tools -> WebSocket Server Settings -> Enable checked?")


class Obs:
    """Thin wrapper so the rest of the script reads like what it does.

    Every request goes through req(), which sends raw obs-websocket requests.
    That's what lets us add canvasUuid: the library's convenience methods
    predate canvases and have no parameter for it.

    Scene-related methods take `canvas`: a canvas UUID, or None for the main canvas."""

    def __init__(self, client):
        self.c = client

    def req(self, request, **data):
        """Send one request and return its response data (or {} if it has none)."""
        return self.c.send(request, data or None, raw=True) or {}

    @staticmethod
    def _in_scene(scene, canvas):
        """Request fields naming a scene, plus its canvas when it isn't the main one."""
        fields = {"sceneName": scene}
        if canvas:
            fields["canvasUuid"] = canvas
        return fields

    # -- reads --
    def websocket_version(self):
        """(major, minor, patch) of obs-websocket, e.g. (5, 7, 1)."""
        text = self.req("GetVersion")["obsWebSocketVersion"]
        return tuple(int(n) for n in re.findall(r"\d+", text)[:3])

    def main_canvas_size(self):
        v = self.req("GetVideoSettings")
        return (v["baseWidth"], v["baseHeight"])

    def canvases(self):
        """{canvas name: (uuid, (width, height))} for every canvas OBS has."""
        out = {}
        for c in self.req("GetCanvasList")["canvases"]:
            video = c.get("canvasVideoSettings") or {}
            out[c["canvasName"]] = (c["canvasUuid"], (video.get("baseWidth"), video.get("baseHeight")))
        return out

    def scene_names(self, canvas=None):
        return set(self.scene_uuids(canvas))

    def scene_uuids(self, canvas=None):
        """{scene name: scene UUID} for one canvas (the main one by default)."""
        fields = {"canvasUuid": canvas} if canvas else {}
        return {s["sceneName"]: s.get("sceneUuid") for s in self.req("GetSceneList", **fields)["scenes"]}

    def input_uuids(self):
        """{input name: input UUID}. Inputs are global."""
        return {i["inputName"]: i.get("inputUuid") for i in self.req("GetInputList")["inputs"]}

    def input_kinds(self):
        """{input name: kind}. Inputs are shared by every canvas."""
        return {i["inputName"]: i["inputKind"] for i in self.req("GetInputList")["inputs"]}

    def items(self, scene, canvas=None):
        """Top-level items: [{'sourceName', 'sceneItemId', 'isGroup', ...}, ...]"""
        return self.req("GetSceneItemList", **self._in_scene(scene, canvas))["sceneItems"]

    def group_items(self, group, canvas=None):
        return self.req("GetGroupSceneItemList", **self._in_scene(group, canvas))["sceneItems"]

    def input_req(self, request, name, canvas=None, **data):
        """A request about one input, by name. Inputs are normally global, so ask
        without a canvas first; if OBS can't find it that way, ask again on the
        layout's canvas. Raises the last error if both fail."""
        attempts = [{}] + ([{"canvasUuid": canvas}] if canvas else [])
        last = None
        for extra in attempts:
            try:
                return self.req(request, inputName=name, **extra, **data)
            except Exception as e:
                last = e
        raise last

    def input_kind(self, name, canvas=None):
        """Kind of an input looked up by name, or None if OBS has no input by that name."""
        try:
            return self.input_req("GetInputSettings", name, canvas).get("inputKind")
        except Exception:
            return None

    def input_size(self, name, kind, canvas=None):
        """The size a source currently renders at. OBS only stores settings you've
        changed, so fall back to the kind's defaults (800x600 for browser sources)."""
        defaults = self.req("GetInputDefaultSettings", inputKind=kind)["defaultInputSettings"]
        settings = self.input_req("GetInputSettings", name, canvas)["inputSettings"]
        merged = {**defaults, **settings}
        return (merged.get("width"), merged.get("height"))

    def transform(self, scene, item_id, canvas=None):
        return self.req("GetSceneItemTransform", **self._in_scene(scene, canvas),
                        sceneItemId=item_id)["sceneItemTransform"]

    # -- writes --
    def add_item(self, scene, source, canvas=None):
        if not canvas:
            return self.req("CreateSceneItem", sceneName=scene,
                            sourceName=source, sceneItemEnabled=True)["sceneItemId"]

        # On another canvas, don't send canvasUuid here: obs-websocket then looks up
        # the SOURCE only within that canvas too, so inputs and main-canvas scenes
        # come back as "not found". UUIDs are unique across canvases, so identify
        # both the scene and the source by UUID instead.
        scene_uuid = self.scene_uuids(canvas).get(scene)
        source_uuid = (self.input_uuids().get(source)
                       or self.scene_uuids(canvas).get(source)
                       or self.scene_uuids().get(source))
        if scene_uuid and source_uuid:
            return self.req("CreateSceneItem", sceneUuid=scene_uuid,
                            sourceUuid=source_uuid, sceneItemEnabled=True)["sceneItemId"]
        if scene_uuid:
            # Source UUID unknown (e.g. OBS left it out of GetInputList): scene by UUID,
            # source by name with no canvas, which searches globally.
            return self.req("CreateSceneItem", sceneUuid=scene_uuid,
                            sourceName=source, sceneItemEnabled=True)["sceneItemId"]

        # No UUIDs at all (very old obs-websocket): fall back to names.
        return self.req("CreateSceneItem", **self._in_scene(scene, canvas),
                        sourceName=source, sceneItemEnabled=True)["sceneItemId"]

    def set_transform(self, scene, item_id, t, canvas=None):
        self.req("SetSceneItemTransform", **self._in_scene(scene, canvas),
                 sceneItemId=item_id, sceneItemTransform=t)

    def lock(self, scene, item_id, canvas=None):
        self.req("SetSceneItemLocked", **self._in_scene(scene, canvas),
                 sceneItemId=item_id, sceneItemLocked=True)

    def resize(self, name, width, height, canvas=None):
        # overlay=True: change only width/height, keep every other setting.
        self.input_req("SetInputSettings", name, canvas,
                       inputSettings={"width": width, "height": height}, overlay=True)


# ---------------------------------------------------------------------------
# Canvases
# ---------------------------------------------------------------------------

class Canvases:
    """Resolves a layout's canvas to (uuid, scenes) once per run, with checks.

    uuid is None for the main canvas, which is what every request defaults to."""

    def __init__(self, obs):
        self.obs = obs
        self.cache = {}           # canvas name -> (uuid, size) or problem string
        self._version = None
        self._list = None
        self.main_scenes = obs.scene_names()  # vertical scenes can nest main-canvas scenes

    def resolve(self, layout):
        """Returns (uuid, problem). problem is None if the layout can be applied."""
        want = layout["canvas"]
        name = want["name"]

        if name not in self.cache:
            self.cache[name] = self._lookup(name)
        found = self.cache[name]
        if isinstance(found, str):
            return None, found

        uuid, size = found
        if size[0] is not None and size != (want["width"], want["height"]):
            return None, (f"{canvas_label(name)} is {size[0]}x{size[1]} in OBS, but this layout was "
                          f"measured at {want['width']}x{want['height']}. Fix data-canvas-size and re-export.")
        return uuid, None

    def _lookup(self, name):
        if name is None:
            return (None, self.obs.main_canvas_size())

        if self._version is None:
            self._version = self.obs.websocket_version()
        if self._version < CANVAS_SUPPORT:
            have = ".".join(map(str, self._version))
            return (f"canvas '{name}' needs obs-websocket 5.7 or newer to reach its scenes; this OBS has "
                    f"{have}. Update OBS, or leave this layout out of the push.")

        if self._list is None:
            self._list = self.obs.canvases()
        if name not in self._list:
            names = ", ".join(f"'{n}'" for n in sorted(self._list)) or "none"
            return f"OBS has no canvas named '{name}' (it has: {names}). Check data-canvas."
        return self._list[name]


# ---------------------------------------------------------------------------
# What kind of thing is a source?
# ---------------------------------------------------------------------------

class SourceKinds:
    """Answers "what kind is this source?" (e.g. browser_source), or None for scenes
    and names OBS doesn't know.

    Asks in order of how direct the answer is:
      1. the scene item itself (GetSceneItemList reports each item's inputKind)
      2. OBS's global input list (one request, cached)
      3. OBS directly, by name: globally, then on the layout's canvas
    Steps 2 and 3 matter for sources that aren't in the scene yet."""

    def __init__(self, obs):
        self.obs = obs
        self.listed = obs.input_kinds()
        self.asked = {}

    def kind(self, name, canvas=None, item=None):
        if item and item.get("inputKind"):
            return item["inputKind"]
        if name in self.listed:
            return self.listed[name]
        key = (name, canvas)
        if key not in self.asked:
            self.asked[key] = self.obs.input_kind(name, canvas)
        return self.asked[key]


# ---------------------------------------------------------------------------
# Finding the item a slot refers to
# ---------------------------------------------------------------------------

def find_item(obs, scene, source, canvas=None):
    """Locate `source` among the top-level items of `scene`.

    Returns (item, problem). Exactly one of them is None. item is the scene item
    as OBS reports it: sceneItemId, sourceName, inputKind (None for scenes), ...
      - found once at top level      -> (item, None)
      - found more than once         -> (None, "appears N times ...")
      - only inside a group          -> (None, "is inside group ...")
      - not in the scene at all      -> (None, "missing")
    """
    items = obs.items(scene, canvas)
    hits = [i for i in items if i["sourceName"] == source]
    if len(hits) == 1:
        return hits[0], None
    if len(hits) > 1:
        return None, (f"appears {len(hits)} times in the scene, so it's ambiguous which one to move. "
                      "Remove the extra copy, or nest one in its own scene.")

    # Grouped items have transforms relative to their group, so a canvas rect
    # can't be applied to them directly. Report rather than guess.
    for group in (i for i in items if i.get("isGroup")):
        if any(g["sourceName"] == source for g in obs.group_items(group["sourceName"], canvas)):
            return None, f"is inside group '{group['sourceName']}'. Move it out of the group to slot it."

    return None, "missing"


# ---------------------------------------------------------------------------
# Slot -> OBS transform
# ---------------------------------------------------------------------------

BOUNDS_TYPES = {
    "bounds": "OBS_BOUNDS_SCALE_INNER",  # fit inside the box   (CSS object-fit: contain)
    "cover": "OBS_BOUNDS_SCALE_OUTER",   # fill the box, spill  (CSS object-fit: cover, minus the clipping)
}


def slot_transform(slot):
    """The scene item transform that puts the source exactly on the slot rect.

    bounds: OBS scales the (cropped) source to fit inside w x h, keeping aspect,
            centred in the box.
    cover:  OBS scales it until it fills w x h, keeping aspect, centred. The
            overflow spills past the box, so use it on boxes touching the canvas
            edges (blurred backgrounds), where the spill lands off-canvas.
    native: the source is resized to render_size(slot) and shown at scale = zoom,
            so it fills the box exactly (1:1 pixels when zoom is 1).
    """
    x, y, w, h = slot["rect"]
    left, top, right, bottom = slot["crop"]
    t = {
        "positionX": float(x),
        "positionY": float(y),
        "rotation": 0.0,
        "alignment": ALIGN_TOP_LEFT,
        "scaleX": 1.0,
        "scaleY": 1.0,
        "cropLeft": left,
        "cropTop": top,
        "cropRight": right,
        "cropBottom": bottom,
    }
    if slot["fit"] in BOUNDS_TYPES:
        t.update({
            "boundsType": BOUNDS_TYPES[slot["fit"]],
            "boundsAlignment": ALIGN_CENTER,
            "boundsWidth": float(w),
            "boundsHeight": float(h),
        })
    else:
        zoom = float(slot.get("zoom", 1))
        t.update({"boundsType": "OBS_BOUNDS_NONE", "scaleX": zoom, "scaleY": zoom})
    return t


def transform_drift(actual, wanted):
    """Fields where OBS differs from the slot (e.g. someone dragged the item)."""
    keys = ["positionX", "positionY", "rotation", "alignment",
            "cropLeft", "cropTop", "cropRight", "cropBottom", "boundsType"]
    if wanted["boundsType"] != "OBS_BOUNDS_NONE":
        keys += ["boundsWidth", "boundsHeight", "boundsAlignment"]
    else:
        keys += ["scaleX", "scaleY"]
    drift = []
    for k in keys:
        a, b = actual.get(k), wanted[k]
        if isinstance(b, float) and isinstance(a, (int, float)):
            # Scale is a ratio, so it needs a much tighter tolerance than pixels.
            tolerance = 0.001 if k.startswith("scale") else 0.5
            if abs(a - b) > tolerance:
                drift.append(f"{k} {a:g} (want {b:g})")
        elif a != b:
            drift.append(f"{k} {a} (want {b})")
    return drift


def layout_header(layout):
    canvas = layout["canvas"]["name"]
    return f"\n{layout['name']} -> {layout.get('scene')}" + (f"  [{canvas}]" if canvas else "")


# ---------------------------------------------------------------------------
# push
# ---------------------------------------------------------------------------

def cmd_push(args):
    layouts = load_layouts(expand(args.files))
    obs = Obs(connect(args))
    dry = args.dry_run

    canvases = Canvases(obs)
    kinds = SourceKinds(obs)
    problems = 0
    resized = set()             # a source shared by several layouts only needs resizing once

    def say(symbol, label, action):
        print(f"  {symbol} {label}: {'would ' + action if dry else action}")

    def ensure_render_size(slot, kind, canvas):
        """For native slots: make the source render at exactly the size the box needs."""
        source = slot["source"]
        if slot["fit"] != "native" or source in resized:
            return
        resized.add(source)
        want = render_size(slot)
        have = obs.input_size(source, kind, canvas)
        if have == want:
            return
        # Browser sources reload when resized, so avoid pushing this mid-stream.
        say("↔", slot["label"], f"resize '{source}' from {have[0]}x{have[1]} to {want[0]}x{want[1]}"
            + (f" (shown at zoom {slot['zoom']:g})" if slot["zoom"] != 1 else ""))
        if not dry:
            obs.resize(source, *want, canvas=canvas)

    for layout in layouts:
        scene = layout.get("scene")
        print(layout_header(layout))
        if not scene:
            print("  ✗ layout has no data-scene, skipped")
            problems += 1
            continue

        canvas, problem = canvases.resolve(layout)
        if problem:
            print(f"  ✗ {problem}")
            problems += 1
            continue

        scenes = obs.scene_names(canvas)
        if scene not in scenes:
            print(f"  ✗ scene '{scene}' doesn't exist on the {canvas_label(layout['canvas']['name'])}, skipped")
            problems += 1
            continue

        for slot in layout["slots"]:
            source, label = slot["source"], slot["label"]
            wanted = slot_transform(slot)
            x, y, w, h = slot["rect"]

            # Look in the scene first. If the source is there, it exists, whatever
            # any global list says, and the scene item tells us its kind.
            item, problem = find_item(obs, scene, source, canvas)
            item_id = item["sceneItemId"] if item else None
            kind = kinds.kind(source, canvas, item)

            # Not in the scene: then it has to exist somewhere to be added. It can be
            # an input, a scene on this canvas, or a main-canvas scene (your vertical
            # scenes nest [COMPOSE] Framed Camera, for example).
            if problem == "missing" and kind is None \
                    and source not in scenes and source not in canvases.main_scenes:
                canvas_flag = (f' --canvas "{layout["canvas"]["name"]}"' if layout["canvas"]["name"] else "")
                print(f"  ✗ {label}: OBS has no source named '{source}'. Check data-source, or run "
                      f"`inspect \"{scene}\"{canvas_flag}` to see the exact names in that scene.")
                problems += 1
                continue

            # "native" means we set the source's own size, which only some kinds have.
            if slot["fit"] == "native" and problem in (None, "missing") and kind not in RESIZABLE_KINDS:
                what = kind or "a scene"
                print(f"  ✗ {label}: fit \"native\" needs a browser or color source, but '{source}' "
                      f"is {what}. Use fit \"bounds\" for it.")
                problems += 1
                continue

            try:
                # Not in the scene yet: optionally add it.
                if problem == "missing":
                    if not args.add_missing:
                        print(f"  ✗ {label}: '{source}' isn't in this scene (add it, or use --add-missing)")
                        problems += 1
                        continue
                    say("+", label, f"add '{source}' on top of the scene; drag it to the right layer after")
                    ensure_render_size(slot, kind, canvas)
                    say("~", label, f"place at {x},{y} {w}x{h}")
                    if not dry:
                        item_id = obs.add_item(scene, source, canvas)
                        obs.set_transform(scene, item_id, wanted, canvas)
                        obs.lock(scene, item_id, canvas)
                    continue

                if problem:
                    print(f"  ✗ {label}: '{source}' {problem}")
                    problems += 1
                    continue

                # Found exactly once. Size the source first (native only), then move the
                # item if it isn't already there, then lock it. Locking only stops
                # accidental drags in the OBS UI; this script can still move it.
                ensure_render_size(slot, kind, canvas)
                drift = transform_drift(obs.transform(scene, item_id, canvas), wanted)
                if drift:
                    say("~", label, f"move '{source}' ({', '.join(drift)})")
                    if not dry:
                        obs.set_transform(scene, item_id, wanted, canvas)
                else:
                    print(f"  = {label}: already in place")
                if not dry:
                    obs.lock(scene, item_id, canvas)

            except Exception as e:  # OBS refused a request: report it, carry on with the rest
                print(f"  ✗ {label}: OBS refused the change ({e})")
                problems += 1

    if dry:
        print("\n(dry run: nothing changed)")
    return 1 if problems else 0


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def cmd_status(args):
    layouts = load_layouts(expand(args.files))
    obs = Obs(connect(args))
    canvases = Canvases(obs)
    kinds = SourceKinds(obs)

    for layout in layouts:
        scene = layout.get("scene")
        print(layout_header(layout) + f"  ({layout['file']})")
        canvas, problem = canvases.resolve(layout)
        if problem:
            print(f"  ✗ {problem}")
            continue
        if not scene or scene not in obs.scene_names(canvas):
            print(f"  ✗ scene {scene!r} not found on the {canvas_label(layout['canvas']['name'])}")
            continue
        for slot in layout["slots"]:
            item, problem = find_item(obs, scene, slot["source"], canvas)
            if problem == "missing":
                print(f"  ✗ {slot['label']}: '{slot['source']}' isn't in the scene")
            elif problem:
                print(f"  ✗ {slot['label']}: '{slot['source']}' {problem}")
            else:
                drift = transform_drift(obs.transform(scene, item["sceneItemId"], canvas), slot_transform(slot))
                kind = kinds.kind(slot["source"], canvas, item)
                if slot["fit"] == "native" and kind in RESIZABLE_KINDS:
                    have, want = obs.input_size(slot["source"], kind, canvas), render_size(slot)
                    if have != want:
                        drift.append(f"renders at {have[0]}x{have[1]} (want {want[0]}x{want[1]})")
                if drift:
                    print(f"  ~ {slot['label']}: drifted: {', '.join(drift)}")
                else:
                    print(f"  ✓ {slot['label']}")
    return 0


# ---------------------------------------------------------------------------
# inspect
# ---------------------------------------------------------------------------

def cmd_inspect(args):
    """Show what OBS reports for one scene, read-only: the canvas, every item
    (top of the stack first), each item's exact name and kind, and whether it's
    in OBS's global input list. For working out why a source "can't be found"."""
    obs = Obs(connect(args))
    version = obs.websocket_version()
    print(f"obs-websocket {'.'.join(map(str, version))}")

    canvas = None
    if args.canvas:
        if version < CANVAS_SUPPORT:
            sys.exit("This OBS's websocket predates canvas support (5.7), so it can't look inside "
                     f"'{args.canvas}'.")
        found = obs.canvases()
        if args.canvas not in found:
            sys.exit(f"No canvas named '{args.canvas}'. OBS has: " + ", ".join(f"'{n}'" for n in sorted(found)))
        canvas, size = found[args.canvas]
        print(f"canvas '{args.canvas}': {size[0]}x{size[1]}, uuid {canvas}")
    else:
        w, h = obs.main_canvas_size()
        print(f"main canvas: {w}x{h}")

    scenes = obs.scene_names(canvas)
    if args.scene not in scenes:
        print(f"\nNo scene named '{args.scene}' on this canvas. Scenes here:")
        for name in sorted(scenes):
            print(f"  '{name}'")
        if not args.canvas:
            print("(For a vertical scene, add --canvas \"Aitum Vertical\".)")
        return 1

    listed = obs.input_kinds()
    items = obs.items(args.scene, canvas)
    # OBS lists items bottom-first; show them the way the Sources dock does.
    items = sorted(items, key=lambda i: i.get("sceneItemIndex", 0), reverse=True)
    print(f"\n'{args.scene}': {len(items)} item(s), top of the stack first\n")

    for i in items:
        name = i["sourceName"]
        if i.get("isGroup"):
            what = "group"
        elif i.get("inputKind"):
            what = i["inputKind"]
        else:
            what = "scene"
        notes = []
        if what not in ("group", "scene") and name not in listed:
            notes.append("NOT in OBS's global input list")
        if name != name.strip():
            notes.append("name has leading/trailing spaces")
        t = obs.transform(args.scene, i["sceneItemId"], canvas)
        where = f"at {t.get('positionX', 0):g},{t.get('positionY', 0):g}"
        bounds = t.get("boundsType", "OBS_BOUNDS_NONE")
        if bounds != "OBS_BOUNDS_NONE":
            # With a bounds box, OBS's reported width/height ignore the box, so show the box.
            fit = {"OBS_BOUNDS_SCALE_INNER": "fit inside", "OBS_BOUNDS_SCALE_OUTER": "cover"}.get(bounds, bounds)
            where += f", {fit} {t.get('boundsWidth', 0):g}x{t.get('boundsHeight', 0):g} box"
        elif t.get("width") is not None:
            where += f", {t['width']:g}x{t['height']:g}"
        sw, sh = t.get("sourceWidth"), t.get("sourceHeight")
        if sw is not None:
            where += f", source {sw:g}x{sh:g}"
            if not sw or not sh:
                notes.append("source is 0x0 right now (game not running, or a clone of something that isn't)")
        print(f"  '{name}'")
        print(f"      {what}, item {i['sceneItemId']}, {where}" + (f"  <- {'; '.join(notes)}" if notes else ""))

    # A scene with the same name on another canvas is easy to confuse with this one,
    # e.g. an empty vertical scene next to a populated main-canvas one.
    if canvas and args.scene in obs.scene_names():
        other = obs.items(args.scene)
        print(f"\nNote: the main canvas ALSO has a scene named '{args.scene}', with {len(other)} item(s). "
              "If those are the sources you expected, that scene is on the wrong canvas.")
    elif not items:
        print("  (empty: this scene has no sources on this canvas)")
    return 0

# ---------------------------------------------------------------------------

def main(argv=None):
    # Connection options are accepted after the command: `slot-generator.py push x.json --port 4456`
    conn = argparse.ArgumentParser(add_help=False)
    conn.add_argument("--host", default="localhost")
    conn.add_argument("--port", type=int, default=4455)
    conn.add_argument("--password", default=None)

    p = argparse.ArgumentParser(description="Position OBS sources from exported layout slots.")
    sub = p.add_subparsers(dest="cmd", required=True)

    push = sub.add_parser("push", parents=[conn], help="position sources in their scenes")
    push.add_argument("files", nargs="+", help=".slots.json files (globs ok)")
    push.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    push.add_argument("--add-missing", action="store_true",
                      help="add sources that aren't in their scene yet (placed on top)")
    push.set_defaults(fn=cmd_push)

    status = sub.add_parser("status", parents=[conn], help="read-only report of each layout vs OBS")
    status.add_argument("files", nargs="+")
    status.set_defaults(fn=cmd_status)

    inspect = sub.add_parser("inspect", parents=[conn],
                             help="read-only: show exactly what OBS reports for one scene")
    inspect.add_argument("scene", help='scene name, e.g. "[SCENE-V] Melee"')
    inspect.add_argument("--canvas", default=None, help='canvas name, e.g. "Aitum Vertical" (omit for main)')
    inspect.set_defaults(fn=cmd_inspect)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
