"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";

import { CriticalBanner } from "@/features/alerts/components/critical-banner";
import { pingSession } from "@/features/auth/api";
import { useSignOut } from "@/features/auth/hooks";
import { keepPresence } from "@/lib/auth/open-tabs";
import { openAuthChannel } from "@/lib/auth/session-sync";
import { useIdleTimeout } from "@/lib/auth/use-idle-timeout";
import { firstName, roleLabels } from "@/lib/format/labels";
import { useSessionStore } from "@/stores/session";

import { AppMenu, type MenuDestination } from "./app-menu";
import { IdleWarning } from "./idle-warning";
import { PageEnter } from "./page-enter";
import { TopBar } from "./top-bar";

/**
 * Signed-in lab shell (decision 014): the Prussian top bar, no sidebar.
 * Destinations are added here as their pages ship (DESIGN.md rule 7: 3–6 per role).
 */
export function AppShell({ children }: { children: ReactNode }) {
  const session = useSessionStore((state) => state.session);
  const { signOut, pending } = useSignOut(session?.lab.slug ?? "");
  // One data cache per signed-in shell: signing out unmounts the shell, so the next
  // person on this computer never sees the last person's data (FRONTEND.md §6).
  const [queryClient] = useState(
    () =>
      new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: true } } }),
  );
  const endSession = useSessionStore((state) => state.endSession);
  const slug = session?.lab.slug ?? "";
  const userId = session?.user.id;

  // Another tab signed out, timed out or signed in as someone else (decision 030).
  useEffect(() => {
    if (!slug) return;
    const channel = openAuthChannel(`lab:${slug}`, (message) => {
      if (message.type === "signed-in") {
        if (message.userId !== userId) window.location.reload();
        return;
      }
      queryClient.clear();
      endSession(message.reason === "idle" ? "idle" : "elsewhere"); // the gate redirects
    });
    return channel.close;
  }, [slug, userId, queryClient, endSession]);

  // Answers a new tab asking "is this lab still open?" (decision 051).
  useEffect(() => (slug ? keepPresence(`lab:${slug}`) : undefined), [slug]);

  const idle = useIdleTimeout({
    scope: `lab:${slug}`,
    onIdle: () => void signOut("idle"),
    keepAlive: () => pingSession(slug),
  });
  if (!session) return null; // the SessionGate above guarantees a session

  const base = `/l/${session.lab.slug}`;
  // The lab's address is its public page (decision 055); staff Home is /home.
  const home = `${base}/home`;
  // Chief Scientists and the Manager receive critical alerts (FLOWS §6).
  const alertRoles = session.user.roles.some(
    (role) => role === "manager" || role === "chief_scientist",
  );
  const destinations: MenuDestination[] = [
    { href: home, label: "Home", description: "Today at a glance" },
    { href: `${base}/patients`, label: "Patients", description: "Find or register a patient" },
    ...(session.user.roles.some((role) => role === "lab_scientist" || role === "chief_scientist")
      ? [
          {
            href: `${base}/worklist`,
            label: "Worklist",
            description: "Your section's samples, live",
          },
          ...(session.user.roles.includes("chief_scientist")
            ? [
                {
                  href: `${base}/verification`,
                  label: "Verification",
                  description: "Review and release results",
                },
              ]
            : []),
          {
            href: `${base}/reception`,
            label: "Reception",
            description: "Scan, receive or reject samples",
          },
        ]
      : []),
    ...(session.user.roles.includes("manager")
      ? [
          {
            href: `${base}/catalogue`,
            label: "Catalogue",
            description: "Tests, prices and ranges",
          },
          { href: `${base}/staff`, label: "Staff", description: "People, roles and access" },
          {
            href: `${base}/settings`,
            label: "Settings",
            description: "Logo, report details, signatories, timings",
          },
        ]
      : []),
    ...(alertRoles
      ? [
          {
            href: `${base}/alerts`,
            label: "Critical alerts",
            description: "Critical results to acknowledge",
          },
          { href: `${base}/audit`, label: "Audit log", description: "Who did what, and when" },
        ]
      : []),
  ];
  const roles = session.user.roles.map((role) => roleLabels[role]);

  return (
    <QueryClientProvider client={queryClient}>
      <div className="print:hidden">
        <IdleWarning secondsLeft={idle.secondsLeft} onStay={idle.stay} />
      </div>
      <div className="min-h-dvh">
        <div className="print:hidden">
          <TopBar
            home={home}
            wordmark={
              <span className="font-serif text-figure tracking-headline">{session.lab.name}</span>
            }
            items={destinations.map((item) => ({
              href: item.href,
              label: item.label,
              exact: item.href === home, // Staff stays lit on a staff member's page too
            }))}
            right={
              <>
                <p className="hidden text-right leading-tight sm:block">
                  <span className="block text-body font-medium">
                    {firstName(session.user.fullName)}
                  </span>
                  {roles[0] && (
                    <span className="block text-caption text-on-bar-muted">{roles[0]}</span>
                  )}
                </p>
                <AppMenu
                  name={session.user.fullName}
                  email={session.user.email}
                  detail={`${roles.join(", ")} · ${session.lab.name}`}
                  destinations={destinations}
                  onSignOut={() => void signOut("user")}
                  signingOut={pending}
                />
              </>
            }
          />
        </div>
        <div className="print:hidden">
          <CriticalBanner lab={session.lab.slug} enabled={alertRoles} />
        </div>
        <main className="mx-auto max-w-[1440px] px-6 pt-12 pb-16 sm:px-10 print:p-0">
          <PageEnter>{children}</PageEnter>
        </main>
      </div>
    </QueryClientProvider>
  );
}
