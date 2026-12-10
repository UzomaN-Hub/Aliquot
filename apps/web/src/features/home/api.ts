import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { frontDeskHomeSchema } from "./schemas";

export const frontDeskHome = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/home/front-desk", frontDeskHomeSchema, { accessToken: token }),
  );
