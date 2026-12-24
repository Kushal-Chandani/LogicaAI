// @vitest-environment jsdom
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PaymentStatus } from "@/components/payment-status";

const { router } = vi.hoisted(() => ({ router: { refresh: vi.fn() } }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

beforeEach(() => {
  vi.useFakeTimers();
  router.refresh.mockReset();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

const wait = async (polls: number) => {
  for (let i = 0; i < polls; i++) {
    await act(() => vi.advanceTimersByTimeAsync(2000));
  }
};

it("refreshes until the payment is confirmed", async () => {
  render(<PaymentStatus />);
  await wait(2);

  expect(router.refresh).toHaveBeenCalledTimes(2);
  expect(screen.getByRole("status").textContent).toContain("Confirming your payment");
});

it("stops refreshing after a while and warns against paying twice", async () => {
  render(<PaymentStatus />);
  await wait(30);

  expect(router.refresh).toHaveBeenCalledTimes(15);
  expect(screen.getByRole("status").textContent).toContain("Do not pay again");
});
