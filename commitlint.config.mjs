import conventional from "conventional-changelog-conventionalcommits";
import { gitmojis } from "gitmojis";

const catalogForms = new Set(gitmojis.flatMap(({ emoji }) => [emoji, emoji.replaceAll("\uFE0F", "")]));
const escapedEmoji = [...catalogForms]
  .sort((left, right) => right.length - left.length)
  .map((emoji) => emoji.replace(/[.*+?^\$\{\}()|[\]\\]/g, "\\$&"))
  .join("|");
const emojiPrefix = String.raw`^(?:${escapedEmoji}) `;
const conventionalFields = String.raw`([a-z]+)(?:\(([^()\r\n]+)\))?`;
const matchedHeader = new RegExp(String.raw`${emojiPrefix}${conventionalFields}!?: ([^\r\n]+)$`);
const matchedBreakingHeader = new RegExp(String.raw`${emojiPrefix}${conventionalFields}!: ([^\r\n]+)$`);
const preset = await conventional();

export default {
  extends: ["@commitlint/config-conventional"],
  defaultIgnores: false,
  parserPreset: {
    ...preset,
    parserOpts: {
      ...preset.parser,
      headerPattern: matchedHeader,
      breakingHeaderPattern: matchedBreakingHeader,
      headerCorrespondence: ["type", "scope", "subject"],
    },
  },
};
