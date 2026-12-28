// Render frame ranges of one composition with a single bundle and browser. Called by lib/incremental_render.py:
//   node render-parts.mjs job.json
// Each part is written under a temporary name and renamed when complete, so an interrupted run keeps finished parts.
// Several of these can work on one job: a part belongs to the one that first writes its name into the job's "claims" folder.
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderMedia, selectComposition } from "@remotion/renderer";

const here = path.dirname(fileURLToPath(import.meta.url));
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const serveUrl = await bundle({ entryPoint: path.join(here, "src/index.tsx"), ...(job.publicDir ? { publicDir: job.publicDir } : {}) });
const shared = {
  serveUrl,
  chromiumOptions: job.gl ? { gl: job.gl } : {},
  browserExecutable: job.browserExecutable ?? null,
  ...(job.timeoutMs ? { timeoutInMilliseconds: job.timeoutMs } : {}),
};
const browser = await openBrowser("chrome", { browserExecutable: shared.browserExecutable, chromiumOptions: shared.chromiumOptions });
const take = (output) => {
  if (!job.claims) return true;
  try {
    fs.writeFileSync(path.join(job.claims, path.basename(output)), "", { flag: "wx" });
    return true;
  } catch (e) {
    if (e.code === "EEXIST") return false;
    throw e;
  }
};
const compositionFor = async (inputProps) => {
  const c = await selectComposition({ ...shared, puppeteerInstance: browser, id: job.composition, inputProps });
  return { ...c, ...(job.width ? { width: job.width, height: job.height } : {}) };
};
try {
  if (job.parts.length) {
    const composition = await compositionFor(job.props);
    if (composition.durationInFrames !== job.frames) throw new Error(`expected ${job.frames} frames, composition has ${composition.durationInFrames}`);
    for (const part of job.parts) {
      if (!take(part.output)) continue;
      const tmp = part.output.replace(/\.mp4$/, `.${process.pid}.tmp.mp4`);
      await renderMedia({
        ...shared, puppeteerInstance: browser, composition, inputProps: job.props, codec: "h264", crf: 18, muted: true,
        concurrency: job.concurrency ?? null, frameRange: [part.from, part.to - 1], outputLocation: tmp,
      });
      fs.renameSync(tmp, part.output);
      console.log(`part ${part.from}-${part.to}`);
    }
  }
  if (job.audio && take(job.audio.output)) {
    const tmp = job.audio.output.replace(/\.wav$/, `.${process.pid}.tmp.wav`);
    await renderMedia({
      ...shared, puppeteerInstance: browser, composition: await compositionFor(job.audio.props), inputProps: job.audio.props,
      codec: "wav", concurrency: job.concurrency ?? null, outputLocation: tmp,
    });
    fs.renameSync(tmp, job.audio.output);
  }
} finally {
  await browser.close({ silent: true });
  fs.rmSync(serveUrl, { recursive: true, force: true });
}
