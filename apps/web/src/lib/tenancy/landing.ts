import { cacheLife } from "next/cache";
import { z } from "zod";

import { serverConfig } from "@/lib/config";

import { LAB_SLUG } from "./branding";

export const landingTemplates = ["classic", "split", "simple"] as const;
export type LandingTemplate = (typeof landingTemplates)[number];

const landingSchema = z.object({
  name: z.string(),
  slug: z.string(),
  status: z.enum(["active", "suspended", "closed"]),
  logo_version: z.string().nullable(),
  background_version: z.string().nullable(),
  address: z.string().nullable(),
  phone: z.string().nullable(),
  email: z.string().nullable(),
  template: z.enum(landingTemplates),
  statement: z.string().nullable(),
  about: z.string().nullable(),
  mission: z.string().nullable(),
  vision: z.string().nullable(),
});

export type LabLanding = z.infer<typeof landingSchema>;

/**
 * A lab's public landing page (decision 055), fetched on the server straight from the
 * API and cached 5 minutes like its sign-in branding: a Manager's edit shows within
 * 5 minutes. Unknown labs are cached too (null); API failures throw, never cached.
 */
export async function getLabLanding(slug: string): Promise<LabLanding | null> {
  "use cache";
  cacheLife({ stale: 300, revalidate: 300, expire: 3600 });

  if (!LAB_SLUG.test(slug)) return null;
  const response = await fetch(`${serverConfig.API_URL}/v1/labs/${slug}/landing`);
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`Lab landing request failed with ${response.status}`);
  return landingSchema.parse(await response.json());
}
