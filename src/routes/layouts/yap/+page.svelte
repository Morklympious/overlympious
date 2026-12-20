
        
<style>


    .container {
        /* background-color: var(--color-m-light); */

        padding: var(--spacing-small);
        
        display: flex;
        justify-content: center;
        align-items: center;
        flex-direction: column;

        height: 100vh;
        width: 100vw;
    }

    .section {
        outline: 0.2rem solid var(--color-m-light);
    }

    .camera-area 
    {
        height: 75vh;
        width: 75vw;
    }

</style>

<body class="variables">
    <main class="container" data-layout="camera" data-scene="scene-yap">
        <div 
            class="camera-area"
            data-slot="camera"
            data-source="scene-camera-framed"
        >
        </div>
    </main>

</body>
