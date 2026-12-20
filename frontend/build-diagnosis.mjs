import { build } from "vite";
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Produce a standalone offline reader. No live dashboard, API, or private mapping accompanies a panel.
const root = fileURLToPath(new URL(".", import.meta.url));
const result = await build({
  root,
  configFile: false,
  define: { "process.env.NODE_ENV": '"production"' },
  build: {
    write: false,
    lib: { entry: "src/Diagnosis.tsx", formats: ["iife"], name: "Diagnosis" },
    cssCodeSplit: false,
  },
  esbuild: { jsx: "automatic" },
});
const files = [result].flat().flatMap((r) => r.output);
const js = files.find((f) => f.type === "chunk").code;
const css = files.find((f) => f.fileName.endsWith(".css")).source;
writeFileSync(
  process.argv[2],
  `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'">
<title>Timed diagnosis</title><style>${css}</style><div id="root"></div>
<script id="packet" type="application/json">__BLINDED_PACKET__</script><script>${js.replaceAll("</script", "<\\/script")}</script>`,
);
