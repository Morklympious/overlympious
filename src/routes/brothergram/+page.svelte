<script>
    import Postcard from "components/postcard/postcard.svelte";
    const { data } = $props();

    const finish = () => brothergram.play();
    
    /** @type {HTMLVideoElement} */
    let brothergram;
</script>

<style>
    @keyframes breathe {
        0%, 100% {
            color: inherit;
        }

        50% {
            color: var(--color-mork-secondary);
        }
    }

    .page {
        font-family: "Quantify";
        display: flex;

        justify-content: center;
        align-items: center;

        height: 100vh;
        width: 100vw;

        /** Remove when you ship, you fuck. */
        background-color: transparent;

        color: var(--color-light);
    }

    .animation-breathe {
        animation-name: breathe;
        animation-duration: 4s;
        animation-iteration-count: infinite;
    }

    .video {
        width: 100%;
        height: 100%;
        padding: 1rem;
    }

    .back-container {
        display: flex;
        flex-direction: column;
        justify-content: center;
        align-items: center;
    }

    .fancy {
        font-family: "Meow Script";
        font-size: 0.8em;
    }

    .text {
        font-size: 0.8em;
    }
</style>

{#snippet front()}
    <div class="front-container">
        <h1 class="text animation-breathe"> BROTHERGRAM </h1>
    </div>
{/snippet}

{#snippet back()}
    <div class="back-container">
        <p class="text fancy">You are now listening to...</p>
        <p class="text animation-breathe"> {data.brothergram.split("brothergram/")[1]} </p>
        <p class="text fancy">... via brothergram</p>
    </div>
    <audio class="video" volume=0.3 bind:this={brothergram}>
        <source src={data.brothergram} />
    </audio>
{/snippet}

<!-- <h1 class="title animation-breathe">BROTHERGRAM</h1> -->
<div class="page">
    <Postcard {front} {back} done={finish}/>
</div>