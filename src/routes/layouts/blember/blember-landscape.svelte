<main class="container" data-layout="" data-scene="scene-blember">
        <div 
            class="section cam-box"
            data-slot="cam"
            data-source="scene-camera-framed"
        >
        </div>
        <div class="section header">
            <h1>Season of Blember</h1>
            <p class="subtitle">(!pin / !poster / 3301 DEAD NOTES (bitch))</p>
            <p class="subtitle">FCs: 1</p>
        </div>
        <div 
            class="section chat"
            data-slot="chat"
            data-source="browser-stream-chat"
        >
        </div>
        <div 
            class="section game-area game"
            data-slot="game"
            data-source="game-source-yarg"
        >
        </div>
</main>

<style>
    .container {
        /* background-color: var(--color-m-light); */

        padding: var(--spacing-small);
        display: grid;
        grid-template-rows: 3fr 6fr;
        grid-template-columns: 31.25vw 8fr;
        /* NEW: named areas. Same cells as before, but now every region is placed
            explicitly, so the overlapping .game-area below can't push the others around. */
        grid-template-areas:
            "corner header"
            "chat   game";
        gap: var(--spacing-small);

        height: 100vh;
        width: 100vw;
    }

    .section {
        outline: 0.2rem solid var(--color-m-light);
    }



    .header { 
        grid-area: header; 
        border-top: 0.2rem solid var(--color-m-light);
        border-bottom: none;
        font-family: "Quantify";
        font-size: 8rem;
        text-align: center;
        vertical-align: center;
        color: var(--color-m-light);

        display: flex;
        flex-flow: column;
        justify-content: center;
        align-items: center;
        /* background-color: #191C24; */
    }

    .subtitle { font-size: 2rem; }
    .chat   { 
        grid-area: chat; 
        position: relative; 
    }

    .chat::before {
        content: "";
        opacity: 0.25;
        background-image: url("/assets/blember-tree.png");
        background-size: contain;
        background-repeat: no-repeat;
        position: absolute;
        inset: 0;
    }

    .game   { 
        grid-area: game; 
    }
</style>