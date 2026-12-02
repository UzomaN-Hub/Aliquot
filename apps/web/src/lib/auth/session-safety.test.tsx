// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { announce, openAuthChannel, recordActivity, type AuthMessage } from "./session-sync";
import { IDLE_LIMIT_MS, useIdleTimeout } from "./use-idle-timeout";

describe("useIdleTimeout (decision 030)", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    window.localStorage.clear();
  });
  afterEach(() => vi.useRealTimers());

  function setup() {
    const onIdle = vi.fn();
    const keepAlive = vi.fn(() => Promise.resolve());
    const hook = renderHook(() => useIdleTimeout({ scope: "lab:tavnit", onIdle, keepAlive }));
    return { onIdle, keepAlive, hook };
  }

  it("warns in the last minute, then signs out once at 15 minutes", () => {
    const { onIdle, hook } = setup();

    act(() => void vi.advanceTimersByTime(14 * 60_000 + 1_000));
    expect(hook.result.current.secondsLeft).toBeLessThanOrEqual(60);
    expect(onIdle).not.toHaveBeenCalled();

    act(() => void vi.advanceTimersByTime(60_000));
    expect(onIdle).toHaveBeenCalledTimes(1);
    act(() => void vi.advanceTimersByTime(60_000));
    expect(onIdle).toHaveBeenCalledTimes(1);
  });

  it("activity in another tab of the same lab counts", () => {
    const { onIdle } = setup();
    act(() => void vi.advanceTimersByTime(10 * 60_000));
    recordActivity("lab:tavnit"); // what another tab writes when someone types there
    act(() => void vi.advanceTimersByTime(10 * 60_000));
    expect(onIdle).not.toHaveBeenCalled();
  });

  it("typing here counts, and pings the server every few minutes", () => {
    const { onIdle, keepAlive } = setup();
    for (let minute = 0; minute < 20; minute += 1) {
      act(() => {
        vi.advanceTimersByTime(60_000);
        window.dispatchEvent(new KeyboardEvent("keydown"));
      });
    }
    expect(onIdle).not.toHaveBeenCalled();
    expect(keepAlive.mock.calls.length).toBeGreaterThanOrEqual(4);
  });

  it("'Stay signed in' resets the clock and tells the server", () => {
    const { onIdle, keepAlive, hook } = setup();
    act(() => void vi.advanceTimersByTime(IDLE_LIMIT_MS - 30_000));
    expect(hook.result.current.secondsLeft).not.toBeNull();

    act(() => hook.result.current.stay());

    expect(hook.result.current.secondsLeft).toBeNull();
    expect(keepAlive).toHaveBeenCalled();
    act(() => void vi.advanceTimersByTime(10 * 60_000));
    expect(onIdle).not.toHaveBeenCalled();
  });
});

describe("tabs in step (decision 030)", () => {
  it("hears other tabs and ignores its own messages", async () => {
    const heard: AuthMessage[] = [];
    const channel = openAuthChannel("lab:tavnit", (message) => heard.push(message));

    announce("lab:tavnit", { type: "signed-out", reason: "user" }); // this tab
    const otherTab = new BroadcastChannel("aliquot-auth:lab:tavnit");
    otherTab.postMessage({ from: "another-tab", message: { type: "signed-out", reason: "idle" } });

    await vi.waitFor(() => expect(heard).toEqual([{ type: "signed-out", reason: "idle" }]));
    otherTab.close();
    channel.close();
  });

  it("labs don't hear each other", async () => {
    const heard: AuthMessage[] = [];
    const channel = openAuthChannel("lab:tavnit", (message) => heard.push(message));
    const otherLab = new BroadcastChannel("aliquot-auth:lab:other");
    otherLab.postMessage({ from: "x", message: { type: "signed-out", reason: "user" } });
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(heard).toEqual([]);
    otherLab.close();
    channel.close();
  });
});
