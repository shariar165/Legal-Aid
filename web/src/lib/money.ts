/** Money as the backend prints it (naming.amount): "1,200", and the fraction only when there is one ("90.50", "8.275"). */
export function amount(n: number): string {
  return n.toLocaleString("en-US", { minimumFractionDigits: Number.isInteger(n) ? 0 : 2, maximumFractionDigits: 3 });
}
