// Single frames of the Explainer, each with its own props and canvas. Called by lib/thumbnails.py:
//   node render-stills.mjs job.json      job: {"publicDir", "gl", "browserExecutable", "stills": [{"props", "frame", "output"}]}
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderStill, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const serveUrl = await bundle({ entryPoint: path.join(here, "src/index.tsx"), ...(job.publicDir ? { publicDir: job.publicDir } : {}) });
const shared = { serveUrl, chromiumOptions: job.gl ? { gl: job.gl } : {}, browserExecutable: job.browserExecutable ?? null };
const puppeteerInstance = await openBrowser("chrome", { browserExecutable: shared.browserExecutable, chromiumOptions: shared.chromiumOptions });
try {
  for (const { props: inputProps, frame, output } of job.stills) {
    const composition = await selectComposition({ ...shared, puppeteerInstance, id: "Explainer", inputProps });
    await renderStill({ ...shared, puppeteerInstance, composition, inputProps, frame, output, imageFormat: "jpeg", jpegQuality: 92 });
    console.log(output);
  }
} finally {
  await puppeteerInstance.close({ silent: true });
  fs.rmSync(serveUrl, { recursive: true, force: true });
}
