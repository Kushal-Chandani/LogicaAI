// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { BillingStatus } from "@/components/billing-status";
import { MessageList } from "@/components/message-list";
import { ReportList } from "@/components/report-list";
import { ApiError, reportFileName } from "@/lib/api";

const { api, downloadReport } = vi.hoisted(() => ({ api: vi.fn(), downloadReport: vi.fn() }));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api,
  downloadReport,
}));

beforeEach(() => {
  api.mockReset();
  downloadReport.mockReset();
});
afterEach(cleanup);

const report = { id: "r1", thread_id: "t1", title: "Moon", created_at: "2026-12-24T12:00:00+00:00" };

it("downloads a report and shows failures", async () => {
  api.mockResolvedValue([report]);
  render(<ReportList />);
  fireEvent.click(await screen.findByLabelText("Download Moon"));
  await waitFor(() => expect(downloadReport).toHaveBeenCalledWith(report));

  downloadReport.mockRejectedValue(new ApiError(404, "Report not found"));
  await waitFor(() => expect(screen.getByText("Download PDF")).toBeTruthy());
  fireEvent.click(screen.getByLabelText("Download Moon"));
  expect((await screen.findByRole("alert")).textContent).toBe("Report not found");
});

it("deletes a report after confirmation", async () => {
  api.mockResolvedValue([report]);
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  render(<ReportList />);
  const button = await screen.findByLabelText("Delete report Moon");
  fireEvent.click(button);
  expect(api).toHaveBeenCalledTimes(1);

  confirm.mockReturnValue(true);
  fireEvent.click(button);
  expect(await screen.findByText(/No reports yet/)).toBeTruthy();
  expect(api).toHaveBeenLastCalledWith("/reports/r1", "DELETE");
});

it.each([
  ["Why? How/when: a\\b", "Why How when a b.pdf"],
  ["Größe", "Größe.pdf"],
  ["???", "report.pdf"],
  ["x".repeat(200), `${"x".repeat(80)}.pdf`],
])("makes a safe file name from %j", (title, name) => {
  expect(reportFileName(title)).toBe(name);
});

it("shows the credit history in plain words", async () => {
  api.mockResolvedValue([
    { id: "2", delta: -1, reason: "agent_run", created_at: "2026-12-24T12:00:00+00:00" },
    { id: "1", delta: 5, reason: "stripe_payment", created_at: "2026-12-24T11:00:00+00:00" },
  ]);
  render(<BillingStatus credits={1} />);

  expect(await screen.findByText("Card payment")).toBeTruthy();
  expect(screen.getByText("+5")).toBeTruthy();
  expect(screen.getByText("-1")).toBeTruthy();
  expect(screen.getByText(/You have 1 credit\./)).toBeTruthy();
  expect(screen.getByText("Buy credits").getAttribute("href")).toBe("/paywall?buy=credits");
});

it("links citations that have a source and lists the searches", () => {
  const { container } = render(
    <MessageList
      messages={[
        {
          id: "m1",
          role: "assistant",
          content: "Far [1, 2]. List[0] stays, so does [7].",
          sources: [
            { id: 1, title: "One", url: "https://www.one.example/a" },
            { id: 2, title: "Two", url: "https://two.example" },
          ],
          activity: [
            { query: "moon", count: 6 },
            { query: "sun", count: null },
          ],
        },
      ]}
    />,
  );

  const inText = [...container.querySelectorAll("p a")].map((link) => [link.textContent, link.getAttribute("href")]);
  expect(inText).toEqual([
    ["1", "https://www.one.example/a"],
    ["2", "https://two.example"],
  ]);
  expect(container.querySelector("p")!.textContent).toBe("Far [1, 2]. List[0] stays, so does [7].");
  expect(screen.getByText("one.example")).toBeTruthy();
  expect(screen.getByText("Ran 2 web searches")).toBeTruthy();
  expect(container.textContent).toContain("“sun”: failed");
});
