import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LowBaseBadge } from "../components/LowBaseBadge";

describe("LowBaseBadge", () => {
  it("warns when fewer than 50 respondents", () => {
    render(<LowBaseBadge n={12} />);
    expect(screen.getByText(/low base/i)).toHaveTextContent("n=12");
  });

  it("shows nothing at 50 or more", () => {
    const { container } = render(<LowBaseBadge n={50} />);
    expect(container).toBeEmptyDOMElement();
  });
});
