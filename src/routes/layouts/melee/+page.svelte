<script>
	import { onMount } from "svelte";
    import MeleeLandscape from "./melee-landscape.svelte";
	import MeleePortrait from "./melee-portrait.svelte";

    import { MediaQuery } from "svelte/reactivity";

    const isHorizontal = new MediaQuery("orientation: landscape");
    let orientation = $state("");
    onMount(() => {
        orientation = isHorizontal.current ? "landscape" : "portrait";
        console.log({ orientation });
    });

</script>

<!--
    data-layout   layout name, used in messages:  "Melee · Cam"
    data-scene    the OBS scene whose sources slots.py positions

    On each region OBS should fill:
    data-slot     slot id, unique within the layout
    data-source   exact OBS source name that goes in the slot
    data-fit      "bounds" (default): scale the source into the box, keeping its aspect ratio
                    "native": 1:1 pixels; size the source itself to match the box
    data-crop     optional "left top right bottom" crop, applied before fitting
-->
<main>
    {#if isHorizontal.current}
        <MeleeLandscape />
    {:else}
        <MeleePortrait />
    {/if}
</main>
