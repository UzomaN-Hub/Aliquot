import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { benchHomeSchema, frontDeskHomeSchema, todaySchema } from "./schemas";

export const frontDeskHome = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/home/front-desk", frontDeskHomeSchema, { accessToken: token }),
  );

export const benchHome = (lab: string) =>
  withLabToken(lab, (token) => apiRequest("/home/bench", benchHomeSchema, { accessToken: token }));

export const todayFigures = (lab: string) =>
  withLabToken(lab, (token) => apiRequest("/home/today", todaySchema, { accessToken: token }));
