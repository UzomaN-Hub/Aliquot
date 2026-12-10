"use client";

import { useQuery } from "@tanstack/react-query";

import { benchHome, frontDeskHome, todayFigures } from "./api";

export const homeKeys = {
  frontDesk: (lab: string) => ["lab", lab, "home", "front-desk"] as const,
  bench: (lab: string) => ["lab", lab, "home", "bench"] as const,
  today: (lab: string) => ["lab", lab, "home", "today"] as const,
};

/** Front Desk's three lists. Looked at again every minute and when the tab is back in
 *  front, so a result released at the bench shows up without a reload. */
export function useFrontDeskHome(lab: string, enabled: boolean) {
  return useQuery({
    queryKey: homeKeys.frontDesk(lab),
    queryFn: () => frontDeskHome(lab),
    enabled,
    refetchInterval: 60_000,
    staleTime: 15_000,
  });
}

/** Your sections' figures; looked at again every minute (decision 054). */
export function useBenchHome(lab: string, enabled: boolean) {
  return useQuery({
    queryKey: homeKeys.bench(lab),
    queryFn: () => benchHome(lab),
    enabled,
    refetchInterval: 60_000,
    staleTime: 15_000,
  });
}

/** Today so far, for the Manager; looked at again every minute (decision 054). */
export function useToday(lab: string, enabled: boolean) {
  return useQuery({
    queryKey: homeKeys.today(lab),
    queryFn: () => todayFigures(lab),
    enabled,
    refetchInterval: 60_000,
    staleTime: 15_000,
  });
}
