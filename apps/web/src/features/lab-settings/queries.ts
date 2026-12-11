"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getLanding,
  getSettings,
  removeBackground,
  removeLogo,
  updateLanding,
  updateSettings,
  uploadBackground,
  uploadLogo,
  type SettingsPatch,
} from "./api";
import type { LabSettings, Landing, LandingForm } from "./schemas";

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

// ── The landing page (decision 055) ──────────────────────────────────────
export const landingKeys = { all: (lab: string) => ["lab", lab, "landing"] as const };

export function useLanding(lab: string) {
  return useQuery({
    queryKey: landingKeys.all(lab),
    queryFn: () => getLanding(lab),
    staleTime: 60_000,
  });
}

function useLandingMutation<V>(lab: string, run: (value: V) => Promise<Landing>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (landing) => queryClient.setQueryData(landingKeys.all(lab), landing),
  });
}

export const useUpdateLanding = (lab: string) =>
  useLandingMutation<LandingForm>(lab, (body) => updateLanding(lab, body, crypto.randomUUID()));

export const useUploadBackground = (lab: string) =>
  useLandingMutation<File>(lab, (file) => uploadBackground(lab, file, crypto.randomUUID()));

export const useRemoveBackground = (lab: string) =>
  useLandingMutation<void>(lab, () => removeBackground(lab, crypto.randomUUID()));
