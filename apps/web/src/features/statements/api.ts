import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { ApiError, apiRequest, NETWORK_ERROR } from "@/lib/api/client";

import { statementSchema, statementViewSchema } from "./schemas";

export type StatementAsk = {
  period_from: string;
  period_to: string;
  sections: string[];
  kind: "summary" | "detailed";
  code: string;
};

export const listStatements = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/statements", z.array(statementSchema), { accessToken: token }),
  );

export const askForStatement = (lab: string, body: StatementAsk) =>
  withLabToken(lab, (token) =>
    apiRequest("/statements", statementSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body,
    }),
  );

export const viewStatement = (lab: string, id: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/statements/${id}`, statementViewSchema, { accessToken: token }),
  );

/** The PDF as a file: the code again and a written reason (decision 060). The file
 *  name comes from the server. */
export const downloadStatement = (lab: string, id: string, code: string, reason: string) =>
  withLabToken(lab, async (token) => {
    let response: Response;
    try {
      response = await fetch(`/api/v1/statements/${id}/download`, {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
          "Idempotency-Key": crypto.randomUUID(),
        },
        body: JSON.stringify({ code, reason }),
      });
    } catch {
      throw new ApiError(0, NETWORK_ERROR, "Can't reach the server. Check your connection.");
    }
    if (!response.ok) {
      const error = (await response.json().catch(() => null)) as {
        code?: string;
        message?: string;
        field?: string;
      } | null;
      throw new ApiError(
        response.status,
        error?.code ?? "unexpected_response",
        error?.message ?? "Something went wrong. Try again.",
        error?.field,
      );
    }
    const disposition = response.headers.get("content-disposition") ?? "";
    const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? "lab-statement.pdf";
    return { blob: await response.blob(), name };
  });
