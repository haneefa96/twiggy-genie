import { describe, expect, it } from "vitest";
import { formatPaise, formatRupees } from "./format";

describe("Indian rupee formatting", () => {
  it("formats paise as rupees", () => {
    expect(formatPaise(25000)).toContain("250");
  });

  it("formats rupee values", () => {
    expect(formatRupees(499)).toContain("499");
  });
});
