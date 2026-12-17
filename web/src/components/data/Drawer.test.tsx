import { useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Drawer } from "@/components/data/Drawer";

describe("Drawer", () => {
  it("closes on Escape and returns focus to the opener", async () => {
    const opener = document.createElement("button");
    document.body.append(opener);
    opener.focus();

    function DrawerHarness() {
      const [open, setOpen] = useState(true);
      return (
        <Drawer
          open={open}
          onOpenChange={setOpen}
          title="Transaction"
          returnFocusTo={opener}
        >
          <p>Transaction details</p>
        </Drawer>
      );
    }

    render(<DrawerHarness />);

    expect(
      screen.getByRole("dialog", { name: "Transaction" }),
    ).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    await waitFor(() => expect(opener).toHaveFocus());

    opener.remove();
  });
});
