<!--
Targets the Aitum Vertical canvas. Measure at 1080 x 1920 (DevTools device toolbar).
In OBS this page is a 1080x1920 browser source in [SCENE-V] Melee, layered
above the blurred background and below the camera, game and Now Playing.

Sources are the real ones from your vertical Melee scene:
    Source Clone 4  = blurred clone of [GAME SOURCE] Melee
    cover fit: scaled until it fills the canvas; the overflow lands off-canvas.
    Same 404 px crop as the game, so the black bars stay out of the blur.
-->
<main class="layout"
    data-layout="yarg-vertical"
    data-scene="scene-v-blember"
    data-canvas="Aitum Vertical"
    data-canvas-size="1080x1920"
>


<div class="ring"
        data-slot="cam"
        data-source="scene-camera-framed"></div>

<div class="ring"
        data-slot="game"
        data-source="game-source-yarg"
        data-crop="404 0 404 0"></div>

<div class="bottom">
</div>
<div class="background"
        data-slot="background"
        data-source="clone-game-source-yarg"
        data-fit="cover"
        data-crop="404 0 404 0"></div>

</main>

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
        background-color: transparent;
    }

    .bottom {
        display: grid;
        align-items: end;     /* pin Now Playing to the bottom of its row */
    }
</style>