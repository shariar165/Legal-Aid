"use client";

import { useLayoutEffect } from "react";
import { applyTheme } from "@/lib/theme";
import ErrorPage from "./error";
import "./globals.css";

/* The root layout itself failed: this replaces it, so it brings its own document. The web fonts are declared in that
 * layout; here their names stand for the system ones. */
const FACES = { "--font-inter": "system-ui", "--font-hind-siliguri": "system-ui", "--font-source-serif": "Georgia", "--font-noto-serif-bengali": "serif" } as React.CSSProperties;

export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  useLayoutEffect(() => applyTheme(), []);
  return (
    <html lang="bn" style={FACES}>
      <body>
        <title>যুক্তি · Jukti</title>
        <ErrorPage error={error} retry={retry} />
      </body>
    </html>
  );
}
