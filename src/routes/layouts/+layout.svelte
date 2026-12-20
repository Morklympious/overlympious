<script>
    import "$lib/styles/layout.css";
    import { onMount } from "svelte";
    import { go } from "$lib/slots/slots-export.js";
    
    let { children } = $props();

    onMount(go);

</script>

{@render children()}
