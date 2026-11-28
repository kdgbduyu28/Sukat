import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { highlight, searchTerms } from "../components/Quote";

describe("searchTerms", () => {
  it("keeps words to mark, drops exclusions and OR, cuts to a stem", () => {
    expect(searchTerms('charging -winter OR "sat nav"')).toEqual(["charg", "sat", "nav"]);
    expect(searchTerms("a an")).toEqual([]);
  });
});

describe("highlight", () => {
  it("marks every word starting with a term, as text, never HTML", () => {
    const { container } = render(<p>{highlight("Charging <b>is</b> slow; charged twice", ["charg"])}</p>);
    expect([...container.querySelectorAll("mark")].map((m) => m.textContent)).toEqual(["Charging", "charged"]);
    expect(container.querySelector("b")).toBeNull();
  });
});
