import { createContext, useContext, useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender } from "remotion";
import "@fontsource-variable/noto-sans-sc";

/** Words that the scenes add themselves. Everything else on screen comes from the props, already in the video's language. */
const ZH: Record<string, string> = {
  "Source: ": "来源：", Confirmed: "属实", Likely: "很可能", Disputed: "有争议", "Not true": "不对",
  "What we know": "已知", "Not known yet": "尚不清楚", "As of ": "截至 ",
  Sources: "资料来源", "Pictures and clips": "图片与影像",
  "Chapter #": "第 # 章",
  "REAL RECORDING": "真实影像", "SOUND RECORDING": "真实录音",
  "NORTH AMERICA": "北美洲", "SOUTH AMERICA": "南美洲", ASIA: "亚洲", AUSTRALIA: "澳大利亚", AFRICA: "非洲", EUROPE: "欧洲",
  "PACIFIC OCEAN": "太平洋", ATLANTIC: "大西洋", "INDIAN OCEAN": "印度洋",
};

export const LanguageContext = createContext<string>("en");
export const useWords = () => {
  const zh = useContext(LanguageContext) === "zh";
  return (text: string) => (zh ? ZH[text] ?? text : text);
};

const FAMILY = "Noto Sans SC Variable";
export const CJK = `'${FAMILY}'`;
const HAN = /[\u3000-\u303f\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]/g;

/** Load the parts of the Chinese font that this video needs before any frame is captured. */
export const useChineseFont = (props: unknown, language?: string) => {
  const [handle] = useState(() => (language === "zh" ? delayRender("Loading the Chinese font") : null));
  useEffect(() => {
    if (handle === null) return;
    const text = [...new Set((JSON.stringify(props) + Object.values(ZH).join("")).match(HAN) || [])].join("");
    // The file is variable, so one weight loads all of them.
    document.fonts.load(`700 40px '${FAMILY}'`, text)
      .then((faces) => (faces.length || !text ? continueRender(handle) : cancelRender(new Error("The Chinese font did not load"))))
      .catch((err) => cancelRender(err));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
};

/** Rough width of a line in em: Chinese characters are square, Latin ones a little over half as wide. */
export const emWidth = (text: string) => [...text].reduce((w, c) => w + (/[\u2e80-\uffef]/.test(c) ? 1 : /[%WM@—−]/.test(c) ? 0.95 : /[.,:;'|!il ]/.test(c) ? 0.32 : 0.6), 0);
