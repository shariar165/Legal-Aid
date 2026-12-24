import type { Metadata, Viewport } from "next";
import { Hind_Siliguri, Noto_Serif_Bengali } from "next/font/google";
import { ThemeSync } from "@/components/shared/ThemeToggle";
import { inter, sourceSerif } from "@/lib/fonts";
import { THEME_SCRIPT } from "@/lib/theme";
import "./globals.css";

/* spec 29 step 6.2: `/` preloads only Inter and Hind Siliguri (the weights Citizen uses: 500 falls back to 400). The
   serif faces are declared here but not preloaded, so a browser fetches them only where text uses them: Counsel,
   /docs and the money hero. */
const hindSiliguri = Hind_Siliguri({
  variable: "--font-hind-siliguri",
  subsets: ["bengali", "latin"],
  weight: ["400", "600", "700"],
});

const notoSerifBengali = Noto_Serif_Bengali({
  variable: "--font-noto-serif-bengali",
  subsets: ["bengali"],
  weight: ["400", "600", "700"],
  preload: false,
});

/* A shared link shows app/opengraph-image.png, with each page's own title and description (spec 36). The picture needs
   a full address: the live site's, also from a preview deployment. */
export const metadata: Metadata = {
  metadataBase: new URL("https://jukti-bd.vercel.app"),
  title: "যুক্তি · Jukti",
  description: "চুক্তির ছবি তুলুন — সহজ ভাষায় জানুন কোথায় বিপদ আছে। Contract safety check for migrant workers.",
  openGraph: { type: "website", siteName: "যুক্তি · Jukti", locale: "bn_BD", alternateLocale: "en_US" },
  twitter: { card: "summary_large_image" },
};

export const viewport: Viewport = {
  /* the forest bar, in each theme (spec 26) */
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#1F3D2B" },
    { media: "(prefers-color-scheme: dark)", color: "#12221A" },
  ],
};

/* app/manifest.ts makes the site installable. The offer stays in the browser's menu: Chrome's own banner would cover the
   bottom of the screen, where the buttons are. */
const NO_INSTALL_BANNER = `addEventListener("beforeinstallprompt",function(e){e.preventDefault()});`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    /* both modes share one set of faces (spec 20): Latin faces first, the Bengali ones for Bangla glyphs */
    /* suppressHydrationWarning: the inline theme script sets data-theme on <html> before React hydrates (spec 26) */
    <html
      lang="bn"
      className={`${inter.variable} ${sourceSerif.variable} ${hindSiliguri.variable} ${notoSerifBengali.variable}`}
      suppressHydrationWarning
    >
      <head>
        {/* runs while the HTML is parsed, so a dark-mode reader never sees a light flash */}
        <script dangerouslySetInnerHTML={{ __html: `${THEME_SCRIPT};${NO_INSTALL_BANNER}` }} />
      </head>
      {/* browser extensions (e.g. ColorZilla) add attributes to <body> before hydration */}
      <body suppressHydrationWarning>
        <ThemeSync />
        {children}
      </body>
    </html>
  );
}
