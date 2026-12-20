<style>
    .layout {
        position: relative;   /* anchors the absolutely positioned background */
        display: grid;
        width: 100vw;
        height: 100vh;
        padding: var(--pad);
        gap: var(--gap);
        grid-template-rows: 576px 842px 1fr;
    }

    /* Full-canvas background. Absolutely positioned, so it doesn't take a grid cell. */
    .background {
        position: absolute;
        inset: 0;
    }

    /* Light ring just outside a box. This page sits under the video in OBS,
       so the ring stays visible around it. */
    .ring {
        outline: 6px solid var(--color-m-light);
        outline-offset: 4px;
    }

    .bottom {
        display: grid;
        align-items: end;     /* pin Now Playing to the bottom of its row */
    }
    .now-playing { height: 192px; }
</style>

<div class="layout"
        data-layout="layout-v-melee"
        data-scene="scene-v-melee"
        data-canvas="Aitum Vertical"
        data-canvas-size="1080x1920">

    <div class="background"
            data-slot="background"
            data-source="Source Clone 4"
            data-fit="cover"
            data-crop="404 0 404 0"
    >
    </div>

    <div class="ring"
            data-slot="cam"
            data-source="scene-camera-framed"></div>

    <div class="ring"
            data-slot="game"
            data-source="game-source-melee"
            data-crop="404 0 404 0"></div>

    <div class="bottom">
        <!-- zoom 1.28: the widget keeps rendering at its current 800x150 and is
                shown 1.28x larger to fill 1024x192, so the text gets bigger. -->
        <div class="now-playing"
                data-slot="now-playing"
                data-source="[BROWSER] Spotify Now Playing"
                data-fit="native"
                data-zoom="1.28"></div>
    </div>
</div>
