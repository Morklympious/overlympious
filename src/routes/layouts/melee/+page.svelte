<style>

            * { box-sizing: border-box; }
            .variables {
                --color-m-dark: #191C24;
                --color-m-light: #F7F4EA;

                --color-background: #444;

                --spacing-small: 0.25rem;

                /* NEW: gap between the camera and the edge of its corner panel (left/right). */
                --cam-inset: 12px;
            }

            .container {
                /* background-color: var(--color-m-light); */

                padding: var(--spacing-small);
                display: grid;
                grid-template-rows: 3fr 6fr;
                grid-template-columns: 31.25vw 8fr;
                /* NEW: named areas. Same cells as before, but now every region is placed
                   explicitly, so the overlapping .game-area below can't push the others around. */
                grid-template-areas:
                    "corner game"
                    "chat   game";
                gap: var(--spacing-small);

                height: 100vh;
                width: 100vw;
            }

            .section {
                outline: 0.2rem solid var(--color-m-light);
            }

            .corner { grid-area: corner; }
            .header { 
                grid-area: header; 
                outline: none;
            }

            .chat   { 
                grid-area: chat; 
                position: relative;
            }

            .chat::before {
                content: "";
                position: absolute;
                inset: 0;
                background-image: url("/assets/falcon.png");
                background-size: contain;
                background-position: center;
                background-repeat: no-repeat;
                opacity: 0.2;
            }

            .game   { 
                grid-area: game;
            }

            /* NEW: the corner is 600x356, which isn't 16:9. The camera gets its own 16:9 box
               centred inside it, so the measured box is exactly the camera (576x324). */
            .corner {
                display: grid;
                place-items: center;
            }
            
            .cam-box {
                width: calc(100% - var(--cam-inset));
                /* aspect-ratio: 16 / 9; */
                height:100%;
        
            }

            /* NEW: Melee covers both right-hand sections, so its slot spans the whole right column.
               It's transparent; .header and .game still draw underneath as before. */
            .game-area {
                grid-column: 2;
                grid-row: 1 / -1;
            }
        </style>
    <body class="variables">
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
        <main class="container" data-layout="Melee" data-scene="scene-melee">
            <div class="section corner">

                <div class="cam-box"
                     data-slot="cam"
                     data-source="scene-camera-framed"></div>
            </div>

            <div class="section header"></div>
            <div class="section chat"
                 data-slot="chat"
                 data-source="browser-stream-chat"></div>
            <div class="section game"></div>

            <!-- Crop assumes a 2560x1440 Dolphin window showing Melee at 73:60
                 (1752 px of picture, 404 px of black bar each side). If you change
                 Dolphin's window size, update the crop. -->
            <div class="game-area"
                 data-slot="game"
                 data-source="game-source-melee"
                 data-crop="404 0 404 0"></div>
        </main>

    
    </body>
