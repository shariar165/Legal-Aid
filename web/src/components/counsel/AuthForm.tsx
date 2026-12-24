"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { api, ApiError, AuthError, sendAwake, serverAway } from "@/lib/api";
import { ERRORS } from "@/lib/errors";
import type { L10n, Lang } from "@/lib/citizen/i18n";
import { CITIZEN_LANG_KEY, usePref } from "@/lib/prefs";
import { useOnLeave } from "@/lib/useOnLeave";
import { safeNext, useSession } from "@/lib/useSession";
import { Icon } from "@/components/shared/Icons";
import styles from "./counsel.module.css";
import { Logo } from "@/components/brand/Logo";
import { ThemeToggle } from "@/components/shared/ThemeToggle";

const LANGS = ["bn", "en"] as const;

/* Citizen's Bangla home links here as well as Counsel, so the form speaks both languages (spec 36). */
const COPY = {
  login: {
    title: { bn: "সাইন ইন", en: "Sign in" },
    lead: { bn: "আপনার রাখা বিশ্লেষণগুলো যেকোনো ডিভাইসে খুলুন।", en: "Open your saved analyses on any device." },
    submit: { bn: "সাইন ইন করুন", en: "Sign in" },
    busy: { bn: "সাইন ইন হচ্ছে…", en: "Signing in…" },
    switchText: { bn: "অ্যাকাউন্ট নেই?", en: "New here?" },
    switchLink: { bn: "নতুন অ্যাকাউন্ট খুলুন", en: "Create an account" },
    switchHref: "/signup",
    password: "current-password",
  },
  signup: {
    title: { bn: "অ্যাকাউন্ট খুলুন", en: "Create your account" },
    lead: {
      bn: "আপনার বিশ্লেষণ শুধু আপনিই দেখবেন, আর যেকোনো ডিভাইসে খুলতে পারবেন।",
      en: "Keep your analyses private to you and open them on any device.",
    },
    submit: { bn: "অ্যাকাউন্ট খুলুন", en: "Create account" },
    busy: { bn: "অ্যাকাউন্ট খোলা হচ্ছে…", en: "Creating account…" },
    switchText: { bn: "আগে থেকেই অ্যাকাউন্ট আছে?", en: "Already have an account?" },
    switchLink: { bn: "সাইন ইন করুন", en: "Sign in" },
    switchHref: "/login",
    password: "new-password",
  },
} as const;

const T = {
  home: { bn: "যুক্তির প্রথম পাতা", en: "যুক্তি · Jukti home" },
  lang: { bn: "ভাষা", en: "Language" },
  email: { bn: "ইমেইল", en: "Email" },
  password: { bn: "পাসওয়ার্ড", en: "Password" },
  show: { bn: "দেখুন", en: "Show" },
  hide: { bn: "লুকান", en: "Hide" },
  waking: { bn: "সার্ভার চালু হচ্ছে…", en: "Waking the server…" },
  guest: {
    bn: "এই ডিভাইসে করা আপনার বিশ্লেষণগুলো অ্যাকাউন্টে চলে যাবে।",
    en: "The analyses you ran on this device will move into your account.",
  },
  hint: {
    bn: "অন্তত ১০টি অক্ষর। ভুলে গেলে পাসওয়ার্ড বদলানোর ব্যবস্থা এখনো নেই, তাই নিরাপদ জায়গায় লিখে রাখুন।",
    en: "At least 10 characters. There is no password reset yet, so keep it somewhere safe.",
  },
  small: {
    bn: "পাসওয়ার্ড শুধু সংকেত (hash) হিসেবে রাখা হয়। আপনার বিশ্লেষণ সার্ভারে এনক্রিপ্ট করা থাকে, খুলতে পারেন শুধু আপনি।",
    en: "Passwords are stored only as a salted hash. Your analyses are encrypted on the server and only you can open them.",
  },
} satisfies Record<string, L10n>;

/** What went wrong, by the answer's status: the server's own words are English only. */
function problem(e: unknown, mode: "login" | "signup"): L10n {
  if (serverAway(e)) return { bn: `${ERRORS.offline.title.bn}। ${ERRORS.offline.body.bn}`, en: `${ERRORS.offline.title.en}. ${ERRORS.offline.body.en}` };
  if (e instanceof AuthError) return { bn: "ইমেইল বা পাসওয়ার্ড ঠিক নয়।", en: "The email or the password is wrong." };
  const status = e instanceof ApiError ? e.status : 0;
  if (status === 409) return { bn: "এই ইমেইলে আগে থেকেই অ্যাকাউন্ট আছে। সাইন ইন করুন।", en: "An account with this email already exists. Sign in instead." };
  if (status === 422) return { bn: "ঠিক ইমেইল লিখুন, আর পাসওয়ার্ড দিন ১০ থেকে ১২৮ অক্ষরের।", en: "Enter a valid email address and a password of 10 to 128 characters." };
  if (status === 429)
    return mode === "login"
      ? { bn: "অনেকবার ভুল হয়েছে। ১৫ মিনিট পরে আবার চেষ্টা করুন।", en: "Too many failed attempts. Try again in 15 minutes." }
      : { bn: "এই মুহূর্তে অনেকে অ্যাকাউন্ট খুলছেন। একটু পরে আবার চেষ্টা করুন।", en: "Too many sign-ups right now. Try again later." };
  return { bn: "কাজটি হয়নি। আবার চেষ্টা করুন।", en: "That did not work. Please try again." };
}

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const t = COPY[mode];
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  // the language chosen in Citizen; without a choice, English for Counsel's visitors and Bangla for Citizen's
  const [lang, setLang] = usePref<Lang>(CITIZEN_LANG_KEY, LANGS, next.startsWith("/counsel") ? "en" : "bn");
  const { me } = useSession((m) => {
    if (m.kind === "account") router.replace(next);
  });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [waking, setWaking] = useState(false);
  const [error, setError] = useState<L10n | null>(null);

  // the next visitor to this page must never find the last one's password in it
  useOnLeave(() => {
    setEmail("");
    setPassword("");
    setShow(false);
    setBusy(false);
    setError(null);
  });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await sendAwake(
        () => (mode === "login" ? api.login(email, password) : api.signup(email, password)),
        () => setWaking(true),
      );
      router.replace(next);
    } catch (err) {
      setError(problem(err, mode));
      setBusy(false);
    } finally {
      setWaking(false);
    }
  };

  return (
    <div className={styles.page} lang={lang}>
      <header className={styles.topbar}>
        <div className={styles.topRow}>
          <Link href="/" className={styles.brand} aria-label={T.home[lang]}>
            <Logo size={36} className={styles.brandMark} />
            <span className={styles.brandText}>যুক্তি · Jukti</span>
          </Link>
          <div className={styles.actions}>
            <div className={`${styles.langSwitch} ${styles.authLang}`} role="group" aria-label={T.lang[lang]}>
              <button type="button" lang="bn" aria-pressed={lang === "bn"} onClick={() => setLang("bn")}>
                বাংলা
              </button>
              <button type="button" lang="en" aria-pressed={lang === "en"} onClick={() => setLang("en")}>
                EN
              </button>
            </div>
            <ThemeToggle className={styles.themeBtn} lang={lang} />
          </div>
        </div>
      </header>

      <main className={styles.authMain}>
        <form className={styles.authCard} onSubmit={submit}>
          <span className={styles.authIcon} aria-hidden="true">
            <Icon name="shieldCheck" size={22} />
          </span>
          <h1 className={styles.stateTitle}>{t.title[lang]}</h1>
          <p className={styles.stateText}>{t.lead[lang]}</p>

          {me?.kind === "guest" && (
            <p className={styles.authNote}>
              <Icon name="info" size={15} />
              <span>{T.guest[lang]}</span>
            </p>
          )}

          <label className={styles.authField}>
            <span>{T.email[lang]}</span>
            <input type="email" name="email" autoComplete="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className={styles.authField}>
            <span>{T.password[lang]}</span>
            <span className={styles.authPassword}>
              <input
                type={show ? "text" : "password"}
                name="password"
                autoComplete={t.password}
                required
                minLength={mode === "signup" ? 10 : undefined}
                maxLength={128}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                aria-describedby={mode === "signup" ? "pw-hint" : undefined}
              />
              <button type="button" className={styles.linkBtn} onClick={() => setShow((s) => !s)} aria-pressed={show}>
                {show ? T.hide[lang] : T.show[lang]}
              </button>
            </span>
            {mode === "signup" && (
              <small id="pw-hint" className={styles.authHint}>
                {T.hint[lang]}
              </small>
            )}
          </label>

          {error && (
            <p className={styles.errorBox} role="alert">
              <Icon name="alert" size={16} />
              <span>{error[lang]}</span>
            </p>
          )}

          <button type="submit" className={`${styles.primaryBtn} ${styles.authSubmit}`} disabled={busy}>
            {waking ? T.waking[lang] : busy ? t.busy[lang] : t.submit[lang]}
          </button>

          <p className={styles.authSwitch}>
            {t.switchText[lang]} <Link href={`${t.switchHref}?next=${encodeURIComponent(next)}`}>{t.switchLink[lang]}</Link>
          </p>
          <p className={styles.authSmall}>
            <Icon name="lock" size={13} />
            <span>{T.small[lang]}</span>
          </p>
        </form>
      </main>
    </div>
  );
}
