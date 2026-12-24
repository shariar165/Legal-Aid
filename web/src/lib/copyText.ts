/** Put text on the clipboard; false when the browser refuses. Links opened inside Facebook, Messenger and similar apps
 *  often have no clipboard API, so the old copy command is tried too (spec 36). */
export async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    box.value = text;
    box.readOnly = true;
    box.style.cssText = "position:fixed;top:0;opacity:0";
    document.body.append(box);
    const before = document.activeElement as HTMLElement | null;
    box.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {
      /* not allowed either */
    }
    box.remove();
    before?.focus({ preventScroll: true });
    return copied;
  }
}
