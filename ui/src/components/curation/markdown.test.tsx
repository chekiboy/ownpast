import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Markdown } from "./markdown";

const paragraph = (text: string) => render(<Markdown text={text} />).container.querySelector("p") as HTMLElement;

describe("inline markdown", () => {
  it("renders bold that contains code as bold with the code inside", () => {
    const p = paragraph("Pick **use `redis` here** now");
    expect(p.textContent).toBe("Pick use redis here now");
    expect(p.querySelector("strong")?.textContent).toBe("use redis here");
    expect(p.querySelector("strong code")?.textContent).toBe("redis");
  });

  it("keeps ** inside code literal", () => {
    const p = paragraph("call **f `**kwargs` here");
    expect(p.textContent).toBe("call **f **kwargs here");
    expect(p.querySelector("code")?.textContent).toBe("**kwargs");
    expect(p.querySelector("strong")).toBeNull();
  });

  it("renders bold and code side by side", () => {
    const p = paragraph("**a** then `b`");
    expect(p.querySelector("strong")?.textContent).toBe("a");
    expect(p.querySelector("code")?.textContent).toBe("b");
  });

  it("does not let an unclosed ** take a later code span and bold", () => {
    const p = paragraph("call **f `**kwargs` and **args**");
    expect(p.textContent).toBe("call **f **kwargs and args");
    expect(p.querySelector("code")?.textContent).toBe("**kwargs");
    expect(p.querySelector("strong")?.textContent).toBe("args");
  });

  it("does not open bold on a ** followed by a space", () => {
    const p = paragraph("x ** y, see `pow`, then **note**");
    expect(p.querySelectorAll("strong")).toHaveLength(1);
    expect(p.querySelector("strong")?.textContent).toBe("note");
  });

  it("leaves a ** followed by a space literal before a closing ** with no space", () => {
    const p = paragraph("a ** b** c");
    expect(p.textContent).toBe("a ** b** c");
    expect(p.querySelector("strong")).toBeNull();
  });

  it("renders links, also inside bold", () => {
    const p = paragraph("see [docs](https://example.com/a) and **read [this](https://example.com/b)**");
    const links = [...p.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")]);
    expect(links).toEqual([
      ["docs", "https://example.com/a"],
      ["this", "https://example.com/b"],
    ]);
    expect(p.querySelector("strong a")?.textContent).toBe("this");
  });

  it("renders bold that holds a lone backtick as bold", () => {
    const p = paragraph("**bold with a lone ` tick** end");
    expect(p.textContent).toBe("bold with a lone ` tick end");
    expect(p.querySelector("strong")?.textContent).toBe("bold with a lone ` tick");
    expect(p.querySelector("code")).toBeNull();
  });

  it("leaves an unclosed ** as text", () => {
    const p = paragraph("**open `x` end");
    expect(p.textContent).toBe("**open x end");
    expect(p.querySelector("strong")).toBeNull();
  });
});
