"use client";

import { Both, PlainPage, plainMain, plainQuiet } from "@/components/shared/PlainPage";

/* on purpose a full page load: what broke may still be in this page's memory */
// eslint-disable-next-line @next/next/no-location-assign-relative-destination
const startOver = () => window.location.assign("/");

/* A screen that broke while it was drawn (spec 36). The analysis is on the server, so nothing is lost: "Try again"
 * draws the same address once more. */
export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <PlainPage
      title={{ bn: "পাতাটি দেখানো গেল না", en: "This page could not be shown" }}
      text={{ bn: "আমাদের দিকে একটি সমস্যা হয়েছে। আপনার চুক্তি বা ফলাফল হারায়নি।", en: "Something went wrong on our side. Your contract and results are not lost." }}
    >
      <button type="button" className={plainMain} onClick={() => retry()}>
        <Both bn="আবার চেষ্টা করুন" en="Try again" />
      </button>
      <button type="button" className={plainQuiet} onClick={startOver}>
        <Both bn="শুরুতে যান" en="Go to the start" />
      </button>
    </PlainPage>
  );
}
