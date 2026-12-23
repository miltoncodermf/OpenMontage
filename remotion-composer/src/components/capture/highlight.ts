import { createHighlighterCoreSync } from "shiki/core";
import { createJavaScriptRegexEngine } from "shiki/engine/javascript";
import bash from "shiki/langs/bash.mjs";
import css from "shiki/langs/css.mjs";
import html from "shiki/langs/html.mjs";
import json from "shiki/langs/json.mjs";
import markdown from "shiki/langs/markdown.mjs";
import python from "shiki/langs/python.mjs";
import tsx from "shiki/langs/tsx.mjs";
import yaml from "shiki/langs/yaml.mjs";
import light from "shiki/themes/github-light.mjs";

// Synchronous and bundled: no network, no async state while frames are captured.
const highlighter = createHighlighterCoreSync({
  themes: [light],
  langs: [bash, css, html, json, markdown, python, tsx, yaml],
  engine: createJavaScriptRegexEngine(),
});

const ALIAS: Record<string, string> = { ts: "tsx", typescript: "tsx", js: "tsx", javascript: "tsx", jsx: "tsx", py: "python", sh: "bash", md: "markdown", yml: "yaml" };
const cache = new Map<string, { content: string; color?: string }[][]>();

export function highlight(code: string, language = "text") {
  const lang = ALIAS[language] ?? language;
  const key = `${lang}\n${code}`;
  let lines = cache.get(key);
  if (!lines) {
    lines = highlighter.getLoadedLanguages().includes(lang)
      ? highlighter.codeToTokensBase(code, { lang: lang as never, theme: "github-light" })
      : code.split("\n").map((content) => [{ content }]);
    cache.set(key, lines);
  }
  return lines;
}
