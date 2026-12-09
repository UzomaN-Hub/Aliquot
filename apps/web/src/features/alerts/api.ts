import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { alertSchema, alertsSchema } from "./schemas";

export const listAlerts = (lab: string) =>
  withLabToken(lab, (token) => apiRequest("/alerts", alertsSchema, { accessToken: token }));

export const acknowledgeAlert = (lab: string, alertId: string, how: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/alerts/${alertId}/acknowledge`, alertSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body: { how },
    }),
  );
