export const dollars = (amount: number) =>
  amount > 0 && amount < 0.01
    ? "under $0.01"
    : amount.toLocaleString("en-US", { style: "currency", currency: "USD" });
