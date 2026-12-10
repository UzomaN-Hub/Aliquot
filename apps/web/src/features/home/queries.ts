"use client";

import { useQuery } from "@tanstack/react-query";

import { frontDeskHome } from "./api";

export const homeKeys = { frontDesk: (lab: string) => ["lab", lab, "home", "front-desk"] as const };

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
