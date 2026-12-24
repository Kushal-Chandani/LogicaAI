// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { LoginButtons } from "@/components/login-buttons";

const { signInWithOAuth } = vi.hoisted(() => ({ signInWithOAuth: vi.fn() }));
vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth: { signInWithOAuth } }) }));

afterEach(() => {
  cleanup();
  signInWithOAuth.mockReset();
});

it.each([
  ["Continue with GitHub", "github"],
  ["Continue with Google", "google"],
])("%s starts the %s login", (label, provider) => {
  render(<LoginButtons />);
  fireEvent.click(screen.getByText(label));

  expect(signInWithOAuth).toHaveBeenCalledWith({
    provider,
    options: { redirectTo: `${window.location.origin}/auth/callback` },
  });
});
