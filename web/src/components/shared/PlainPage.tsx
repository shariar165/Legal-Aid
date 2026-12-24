/* A page with only a message on it: an address that does not exist, or a screen that failed (spec 36). It speaks both
 * languages, because neither page can know which one the reader chose. No hooks: Next sends the 404 with every route. */

import { Logo } from "@/components/brand/Logo";
import styles from "./plainPage.module.css";

export interface TwoWays {
  bn: string;
  en: string;
}

export function PlainPage({ title, text, children }: { title: TwoWays; text: TwoWays; children: React.ReactNode }) {
  return (
    <main className={styles.page} lang="bn">
      <div className={styles.card}>
        <Logo size={48} />
        <h1 className={styles.title}>
          {title.bn}
          <span lang="en">{title.en}</span>
        </h1>
        <p className={styles.text}>{text.bn}</p>
        <p className={styles.text} lang="en">
          {text.en}
        </p>
        <div className={styles.actions}>{children}</div>
      </div>
    </main>
  );
}

/** a button's label in both languages */
export function Both({ bn, en }: TwoWays) {
  return (
    <>
      {bn} <span lang="en">{en}</span>
    </>
  );
}

export const plainMain = styles.main;
export const plainQuiet = styles.quiet;
