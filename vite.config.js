import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vite";
import json from "vite-plugin-devtools-json";

export default defineConfig({
	plugins : [ sveltekit(), json() ],
});
