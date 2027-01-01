import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import InstallButton from "./InstallButton";

it("só aparece quando o navegador oferece, e a oferta vale uma vez", () => {
  render(<InstallButton />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  const offer = Object.assign(new Event("beforeinstallprompt", { cancelable: true }), { prompt: vi.fn().mockResolvedValue(undefined) });
  act(() => void window.dispatchEvent(offer));
  expect(offer.defaultPrevented).toBe(true);
  fireEvent.click(screen.getByRole("button", { name: "Instalar o aplicativo" }));
  expect(offer.prompt).toHaveBeenCalledOnce();
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});
