import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ReasonList } from "./ReasonList";

describe("ReasonList", () => {
  it("uses the already-seen wording for R1", () => {
    render(
      <ReasonList
        reasons={[
          {
            type: "rule",
            code: "R1_duplicate_invoice",
            detail: "This vendor and invoice number were already seen.",
            weight: 0.85,
          },
        ]}
      />,
    );

    expect(
      screen.getByText(
        "This vendor and invoice number were already seen in the last 30 days.",
      ),
    ).toBeInTheDocument();
  });
});
