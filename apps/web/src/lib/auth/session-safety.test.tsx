// @vitest-environment jsdom
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { keepPresence, stillOpen } from "./open-tabs";
import { announce, openAuthChannel, recordActivity, type AuthMessage } from "./session-sync";
import { IDLE_LIMIT_MS, useIdleTimeout } from "./use-idle-timeout";

describe("useIdleTimeout (decisions 030, 070)", () => {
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

  it("warns in the last minute, then signs out once at 5 minutes (decision 070)", () => {
    const { onIdle, hook } = setup();
    expect(IDLE_LIMIT_MS).toBe(5 * 60_000);

    act(() => void vi.advanceTimersByTime(IDLE_LIMIT_MS - 59_000));
    expect(hook.result.current.secondsLeft).toBeLessThanOrEqual(60);
    expect(onIdle).not.toHaveBeenCalled();

    act(() => void vi.advanceTimersByTime(60_000));
    expect(onIdle).toHaveBeenCalledTimes(1);
    act(() => void vi.advanceTimersByTime(60_000));
    expect(onIdle).toHaveBeenCalledTimes(1);
  });

  // A sleeping laptop or frozen background tab: time passes, the 1-second clock doesn't.
  it("coming back too late signs out; the first movement doesn't count (decision 070)", () => {
    const { onIdle, keepAlive } = setup();
    act(() => void vi.setSystemTime(Date.now() + IDLE_LIMIT_MS + 60_000)); // no ticks ran
    act(() => void window.dispatchEvent(new MouseEvent("mousemove")));
    expect(onIdle).toHaveBeenCalledTimes(1);
    expect(keepAlive).not.toHaveBeenCalled(); // the movement wasn't treated as activity
  });

  it("showing the tab again checks the clock at once (decision 070)", () => {
    const { onIdle } = setup();
    act(() => void vi.setSystemTime(Date.now() + IDLE_LIMIT_MS + 1_000));
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    expect(onIdle).toHaveBeenCalledTimes(1);
  });

  it("coming back in time carries on as normal", () => {
    const { onIdle } = setup();
    act(() => void vi.setSystemTime(Date.now() + IDLE_LIMIT_MS - 90_000));
    act(() => void document.dispatchEvent(new Event("visibilitychange")));
    act(() => void window.dispatchEvent(new MouseEvent("mousemove")));
    act(() => void vi.advanceTimersByTime(IDLE_LIMIT_MS - 60_000));
    expect(onIdle).not.toHaveBeenCalled();
  });

  it("activity in another tab of the same lab counts", () => {
    const { onIdle } = setup();
    act(() => void vi.advanceTimersByTime(3 * 60_000));
    recordActivity("lab:tavnit"); // what another tab writes when someone types there
    act(() => void vi.advanceTimersByTime(3 * 60_000));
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
    act(() => void vi.advanceTimersByTime(IDLE_LIMIT_MS - 90_000)); // well inside the new limit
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

describe("closing every tab signs out (decision 051)", () => {
  beforeEach(() => window.sessionStorage.clear());

  it("nobody open and no reload: the lab was closed", async () => {
    await expect(stillOpen("lab:tavnit")).resolves.toBe(false);
  });

  it("another tab of the lab answers", async () => {
    const stop = keepPresence("lab:tavnit"); // the other, still-open tab
    await expect(stillOpen("lab:tavnit")).resolves.toBe(true);
    stop();
  });

  it("another lab's open tab doesn't count", async () => {
    const stop = keepPresence("lab:other");
    await expect(stillOpen("lab:tavnit")).resolves.toBe(false);
    stop();
  });

  it("this tab reloading counts, however often the page asks", async () => {
    const stop = keepPresence("lab:tavnit");
    window.dispatchEvent(new Event("pagehide")); // the reload leaving
    stop();
    await expect(stillOpen("lab:tavnit")).resolves.toBe(true);
    await expect(stillOpen("lab:tavnit")).resolves.toBe(true);
  });

  it("a tab closed a while ago and reopened doesn't count", async () => {
    window.sessionStorage.setItem("aliquot-tab-left:lab:tavnit", String(Date.now() - 60_000));
    await expect(stillOpen("lab:tavnit")).resolves.toBe(false);
  });
});
