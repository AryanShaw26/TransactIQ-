import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { DataTable, type Column } from "@/components/data/DataTable";

interface Item {
  id: string;
  name: string;
  amount: number;
}

const rows: Item[] = [
  { id: "1", name: "Beta", amount: 20 },
  { id: "2", name: "Alpha", amount: 10 },
];

const columns: Column<Item>[] = [
  {
    key: "name",
    header: "Name",
    sortable: true,
    sortValue: (row) => row.name,
    render: (row) => row.name,
  },
  { key: "amount", header: "Amount", render: (row) => row.amount },
];

describe("DataTable", () => {
  it("sorts rows and supports keyboard activation and load more", () => {
    const onRowClick = vi.fn();
    const onLoadMore = vi.fn();
    render(
      <DataTable
        rows={rows}
        columns={columns}
        rowKey={(row) => row.id}
        onRowClick={onRowClick}
        hasMore
        onLoadMore={onLoadMore}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Name" }));
    expect(screen.getByRole("columnheader", { name: "Name" })).toHaveAttribute(
      "aria-sort",
      "ascending",
    );

    const tableRows = screen.getAllByRole("row");
    fireEvent.keyDown(tableRows[1], { key: "Enter" });
    expect(onRowClick).toHaveBeenCalledWith(rows[1], tableRows[1]);

    fireEvent.click(screen.getByRole("button", { name: "Load more" }));
    expect(onLoadMore).toHaveBeenCalledOnce();
  });

  it("renders error and empty states", () => {
    const { rerender } = render(
      <DataTable rows={[]} columns={columns} rowKey={(row) => row.id} />,
    );
    expect(screen.getByText("No items found")).toBeInTheDocument();

    rerender(
      <DataTable
        rows={rows}
        columns={columns}
        rowKey={(row) => row.id}
        error={{ message: "Unable to load records.", requestId: "req-123" }}
      />,
    );
    expect(screen.getByText("Unable to load records.")).toBeInTheDocument();
    expect(screen.getByText(/Request ID:/)).toHaveTextContent("req-123");
  });
});
