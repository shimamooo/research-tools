import { loadFont as loadFira } from "@remotion/google-fonts/FiraSans";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";
import { loadFont as loadSerif } from "@remotion/google-fonts/SourceSerif4";

// Fira Sans is the font of the Metropolis Beamer theme; captions are set in a book serif
// like a paper's figure captions.
export const SANS = loadFira("normal", {
  weights: ["300", "400", "500", "600", "700"],
  subsets: ["latin", "latin-ext"],
}).fontFamily;
loadFira("italic", { weights: ["400"], subsets: ["latin"] });
export const SERIF = loadSerif("normal", {
  weights: ["400", "600"],
  subsets: ["latin", "latin-ext"],
}).fontFamily;
loadSerif("italic", { weights: ["400"], subsets: ["latin"] });
export const MONO = loadMono("normal", {
  weights: ["400", "700"],
  subsets: ["latin", "latin-ext"],
}).fontFamily;

export const C = {
  bg: "#FAFAFA",
  teal: "#23373B", // Metropolis "mDarkTeal"
  orange: "#EB811B", // Metropolis "mLightBrown" (the orange)
  green: "#14B03D",
  red: "#D7263D",
  gray: "#6B7B7E",
  rule: "#D6DCDC",
  blue: "#3584E4", // GNOME selection blue
  term: "#1D1F2B",
  termBar: "#2A2C3A",
  termFg: "#E4E4EA",
  prompt: "#7EE787",
  path: "#79C0FF",
};

export const FPS = 30;
