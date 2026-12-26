import { useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender } from "remotion";
import { resolveAsset } from "../../lib/resolveAsset";

/** Pictures for drawing on a canvas; the frame waits until they are there. */
export const usePictures = (srcs: string[]) => {
  const [handle] = useState(() => delayRender("Loading pictures"));
  const [images, setImages] = useState<HTMLImageElement[] | null>(null);
  useEffect(() => {
    Promise.all(srcs.map((src) => new Promise<HTMLImageElement>((done, fail) => {
      const img = new Image();
      img.onload = () => done(img);
      img.onerror = () => fail(new Error(`This picture did not load: ${src}`));
      img.src = resolveAsset(src);
    }))).then((all) => {
      setImages(all);
      requestAnimationFrame(() => continueRender(handle));
    }).catch((err) => cancelRender(err));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return images;
};

/** Draw a picture so that it fills the box, like object-fit: cover. */
export const cover = (g: CanvasRenderingContext2D, img: HTMLImageElement, x: number, y: number, w: number, h: number) => {
  const scale = Math.max(w / img.width, h / img.height);
  const [sw, sh] = [w / scale, h / scale];
  g.drawImage(img, (img.width - sw) / 2, (img.height - sh) / 2, sw, sh, x, y, w, h);
};
