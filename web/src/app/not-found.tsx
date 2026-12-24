import type { Metadata } from "next";
import Link from "next/link";
import { Both, PlainPage, plainMain, plainQuiet } from "@/components/shared/PlainPage";

export const metadata: Metadata = {
  title: "পাতাটি নেই · Page not found · Jukti",
};

export default function NotFound() {
  return (
    <PlainPage
      title={{ bn: "এই পাতাটি নেই", en: "This page does not exist" }}
      text={{ bn: "ঠিকানাটি ভুল হতে পারে, বা পাতাটি সরানো হয়েছে।", en: "The address may be mistyped, or the page has moved." }}
    >
      <Link href="/" className={plainMain}>
        <Both bn="শুরুতে যান" en="Go to the start" />
      </Link>
      <Link href="/counsel" className={plainQuiet}>
        <Both bn="আইনজীবী / এনজিও মোড" en="Lawyer / NGO mode" />
      </Link>
    </PlainPage>
  );
}
