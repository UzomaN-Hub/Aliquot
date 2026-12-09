"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getSettings, removeLogo, updateSettings, uploadLogo, type SettingsPatch } from "./api";
import type { LabSettings } from "./schemas";

export const settingsKeys = { all: (lab: string) => ["lab", lab, "settings"] as const };

export function useLabSettings(lab: string) {
  return useQuery({
    queryKey: settingsKeys.all(lab),
    queryFn: () => getSettings(lab),
    staleTime: 60_000,
  });
}

function useSettingsMutation<V>(lab: string, run: (value: V) => Promise<LabSettings>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (settings) => queryClient.setQueryData(settingsKeys.all(lab), settings),
  });
}

export const useUpdateSettings = (lab: string) =>
  useSettingsMutation<SettingsPatch>(lab, (body) => updateSettings(lab, body, crypto.randomUUID()));

export const useUploadLogo = (lab: string) =>
  useSettingsMutation<File>(lab, (file) => uploadLogo(lab, file, crypto.randomUUID()));

export const useRemoveLogo = (lab: string) =>
  useSettingsMutation<void>(lab, () => removeLogo(lab, crypto.randomUUID()));
