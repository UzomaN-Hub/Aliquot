"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { AppMenu } from "@/components/patterns/app-menu";
import { IdleWarning } from "@/components/patterns/idle-warning";
import { PageEnter } from "@/components/patterns/page-enter";
import { TopBar } from "@/components/patterns/top-bar";
import { Wordmark } from "@/components/patterns/wordmark";
import { Button } from "@/components/ui/button";
import { keepPresence, stillOpen } from "@/lib/auth/open-tabs";
import { announce, openAuthChannel, type SignOutReason } from "@/lib/auth/session-sync";
import { useIdleTimeout } from "@/lib/auth/use-idle-timeout";
import { firstName } from "@/lib/format/labels";
import { useConsoleSession } from "@/stores/console-session";

import { pingConsole, refreshConsole, signOutConsole } from "../api";

/**
 * Everything behind console sign-in: restore the session from the cookie (one tab at
 * a time), provide the data cache, then the top bar and the page.
 */
export function ConsoleShell({
  platformName,
  fallback,
  children,
}: {
  platformName: string;
  fallback: ReactNode;
  children: ReactNode;
}) {
  const [queryClient] = useState(
    () =>
      new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true } } }),
  );
  const router = useRouter();
  const session = useConsoleSession((state) => state.session);
  const setSession = useConsoleSession((state) => state.setSession);
  const clearSession = useConsoleSession((state) => state.clearSession);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [signingOut, setSigningOut] = useState(false);
  const adminId = session?.admin.id;

  // Another console tab signed out, timed out or signed in as someone else (decision 030).
  useEffect(() => {
    const channel = openAuthChannel("console", (message) => {
      if (message.type === "signed-in") {
        if (message.userId !== adminId) window.location.reload();
        return;
      }
      queryClient.clear();
      clearSession();
      // A full page load: nothing typed or fetched stays in memory (decision 051).
      window.location.replace(
        `/console/sign-in?signed_out=${message.reason === "idle" ? "idle" : "elsewhere"}`,
      );
    });
    return channel.close;
  }, [adminId, queryClient, clearSession]);

  // Answers a new tab asking "is the console still open?" (decision 051).
  useEffect(() => (session ? keepPresence("console") : undefined), [session]);

  const idle = useIdleTimeout({
    scope: "console",
    onIdle: () => void signOut("idle"),
    keepAlive: pingConsole,
  });

  useEffect(() => {
    if (session) return;
    let cancelled = false;
    stillOpen("console")
      .then(async (open) => {
        if (open) return refreshConsole();
        // Every console tab was closed: end it on the server too (decision 051).
        await signOutConsole().catch(() => {});
        if (!cancelled) window.location.replace("/console/sign-in");
        return undefined;
      })
      .then((restored) => {
        if (cancelled || restored === undefined) return;
        if (restored) setSession(restored);
        else router.replace("/console/sign-in");
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, [session, router, setSession, attempt]);

  if (failed) {
    return (
      <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-4 px-6">
        <h1 className="text-title font-medium">We can&apos;t reach the server right now.</h1>
        <p className="text-body-lg text-ink-secondary">Check your connection, then try again.</p>
        <div>
          <Button
            size="lg"
            onClick={() => {
              setFailed(false);
              setAttempt((count) => count + 1);
            }}
          >
            Try again
          </Button>
        </div>
      </main>
    );
  }
  if (!session) return fallback;

  async function signOut(reason: SignOutReason = "user") {
    setSigningOut(true);
    // The screen first (decision 070): nothing stays readable while the server answers.
    queryClient.clear();
    clearSession();
    announce("console", { type: "signed-out", reason });
    // Then tell the server, waiting at most 3 s: a sleeping server mustn't hold the page.
    // If it never hears, its own idle limit ends the session.
    await Promise.race([
      signOutConsole().catch(() => {}),
      new Promise((resolve) => window.setTimeout(resolve, 3_000)),
    ]);
    window.location.replace(`/console/sign-in${reason === "idle" ? "?signed_out=idle" : ""}`);
  }

  const destinations = [
    { href: "/console", label: "Labs", description: "Every lab on the platform" },
    {
      href: "/console/labs/new",
      label: "Create a lab",
      description: "Add a lab and its first Manager",
    },
    { href: "/console/team", label: "Platform team", description: "Super-admins and invites" },
  ];
  const account = {
    href: "/console/account",
    label: "My account",
    description: "Password, two-step sign-in, recovery codes, devices",
  };

  return (
    <QueryClientProvider client={queryClient}>
      <IdleWarning secondsLeft={idle.secondsLeft} onStay={idle.stay} />
      <div className="min-h-dvh">
        <TopBar
          home="/console"
          wordmark={
            <>
              <Wordmark name={platformName} className="text-figure" />
              <span className="text-body text-on-bar-muted">Console</span>
            </>
          }
          items={[
            { href: "/console", label: "Labs", exact: true, also: ["/console/labs"] },
            { href: "/console/team", label: "Team" },
          ]}
          right={
            <>
              <p className="hidden text-right leading-tight sm:block">
                <span className="block text-body font-medium">
                  {firstName(session.admin.fullName)}
                </span>
                <span className="block text-caption text-on-bar-muted">Super-admin</span>
              </p>
              <AppMenu
                name={session.admin.fullName}
                email={session.admin.email}
                detail={`Super-admin · ${platformName}`}
                destinations={destinations}
                account={account}
                onSignOut={() => void signOut("user")}
                signingOut={signingOut}
              />
            </>
          }
        />
        <main className="mx-auto max-w-[1440px] px-6 pt-12 pb-16 sm:px-10">
          <PageEnter>{children}</PageEnter>
        </main>
      </div>
    </QueryClientProvider>
  );
}
