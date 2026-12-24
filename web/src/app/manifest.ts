import type { MetadataRoute } from "next";

/* From the browser's menu a phone can put Jukti on its home screen, where it opens like an app (spec 36). */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "যুক্তি · Jukti",
    short_name: "যুক্তি",
    description: "চুক্তির ছবি তুলুন — সহজ ভাষায় জানুন কোথায় বিপদ আছে।",
    lang: "bn",
    start_url: "/",
    display: "standalone",
    background_color: "#f3eee3",
    theme_color: "#1f3d2b",
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icons/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
