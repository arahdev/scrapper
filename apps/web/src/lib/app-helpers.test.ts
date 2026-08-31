import { describe, expect, it } from "vitest";

import { maskUsername } from "./app-helpers";

describe("maskUsername", () => {
  it("masks normal usernames", () => {
    expect(maskUsername("ridwan_hafidz12")).toBe("rid***12");
    expect(maskUsername("abcdef")).toBe("abc***ef");
  });

  it("masks long usernames", () => {
    expect(maskUsername("bayurizkifaoji.official")).toBe("bay***al");
    expect(maskUsername("lordwhitemanegara")).toBe("lor***ra");
  });

  it("handles short usernames gracefully", () => {
    expect(maskUsername("a")).toBe("a***");
    expect(maskUsername("ab")).toBe("a***");
    expect(maskUsername("abc")).toBe("a***c");
  });

  it("handles missing usernames", () => {
    expect(maskUsername(null)).toBe("-");
    expect(maskUsername(undefined)).toBe("-");
    expect(maskUsername("")).toBe("-");
    expect(maskUsername("   ")).toBe("-");
  });

  it("masks usernames with dots underscores numbers and symbols", () => {
    expect(maskUsername("polaroid.bapra")).toBe("pol***ra");
    expect(maskUsername("ab_cd.12!")).toBe("ab_***2!");
  });

  it("keeps already masked usernames stable", () => {
    expect(maskUsername("rid***12")).toBe("rid***12");
    expect(maskUsername("a***")).toBe("a***");
    expect(maskUsername("abc***secret")).toBe("abc***et");
  });
});
