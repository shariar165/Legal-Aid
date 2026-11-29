import { Inter, Silkscreen, Source_Serif_4 } from "next/font/google";

/* Latin faces, loaded by the root layout for both modes (spec 20); the Bengali faces cover Bangla glyphs. */
export const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });
export const sourceSerif = Source_Serif_4({ variable: "--font-source-serif", subsets: ["latin"], preload: false }); // fetched where used (spec 29 step 6.2)

/* The pixel face of the council's deliberation scene; not preloaded, it is fetched only when that scene shows. */
export const silkscreen = Silkscreen({ variable: "--font-pixel", subsets: ["latin"], weight: ["400", "700"], preload: false });
