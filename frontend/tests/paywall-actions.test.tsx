// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { PaywallActions } from "@/components/paywall-actions";

const fetchMock = vi.fn();
const location = { href: "" };

beforeEach(() => {
  fetchMock.mockReset();
  location.href = "";
  vi.stubGlobal("fetch", fetchMock);
  // jsdom cannot navigate, so capture the assignment instead.
  vi.stubGlobal(
    "window",
    new Proxy(window, { get: (target, key) => (key === "location" ? location : Reflect.get(target, key, target)) }),
  );
  render(<PaywallActions accessToken="token" />);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const redeem = () => fireEvent.click(screen.getByText("Redeem coupon"));
const pay = () => fireEvent.click(screen.getByText(/^Pay/));

it("redeems the entered coupon and opens the app", async () => {
  fetchMock.mockResolvedValue(Response.json({ credits: 5, status: "active" }));
  fireEvent.change(screen.getByLabelText("Coupon code"), { target: { value: "MY_CODE" } });
  redeem();

  await waitFor(() => expect(location.href).toBe("/app"));
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("http://localhost:8000/billing/redeem-coupon");
  expect(init.method).toBe("POST");
  expect(init.headers.Authorization).toBe("Bearer token");
  expect(JSON.parse(init.body)).toEqual({ code: "MY_CODE" });
});

it("shows the error when the coupon is rejected", async () => {
  fetchMock.mockResolvedValue(new Response("Invalid coupon code", { status: 400 }));
  redeem();

  expect(await screen.findByText("Invalid coupon code")).toBeTruthy();
  expect(location.href).toBe("");
});

it("opens Stripe checkout", async () => {
  fetchMock.mockResolvedValue(Response.json({ checkout_url: "https://checkout.stripe.com/c/1" }));
  pay();

  await waitFor(() => expect(location.href).toBe("https://checkout.stripe.com/c/1"));
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("http://localhost:8000/billing/create-checkout-session");
  expect(init.headers.Authorization).toBe("Bearer token");
});

it("shows a fallback error when checkout fails without details", async () => {
  fetchMock.mockResolvedValue(new Response("", { status: 500 }));
  pay();

  expect(await screen.findByText("Checkout could not be started.")).toBeTruthy();
});

it.each([
  ["coupon", redeem],
  ["checkout", pay],
])("explains when the backend is unreachable during %s, and allows a retry", async (_name, click) => {
  fetchMock.mockRejectedValue(new TypeError("fetch failed"));
  click();

  expect(await screen.findByText(/Could not reach the backend/)).toBeTruthy();
  expect((screen.getByText("Redeem coupon") as HTMLButtonElement).disabled).toBe(false);
});

it("disables both buttons while a request is running", async () => {
  fetchMock.mockReturnValue(new Promise(() => {}));
  redeem();

  await waitFor(() => expect((screen.getByText(/^Pay/) as HTMLButtonElement).disabled).toBe(true));
  expect((screen.getByText("Redeem coupon") as HTMLButtonElement).disabled).toBe(true);
});
