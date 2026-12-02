import { create } from "zustand";

export type UserRole = "student" | "teacher" | "admin";
export type LayoutMode = "split" | "full";
export type ColorSchemePref = "system" | "light" | "dark";

export interface UserInfo {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  preferred_language: string;
  preferred_theme: string;
  preferred_layout: LayoutMode;
  preferred_voice_id: string | null;
}

export interface CourseItem {
  id: string;
  code: string;
  title: string;
  description: string;
  enrolled: boolean;
}

export interface MicroLessonItem {
  id: string;
  order_idx: number;
  title: string;
  summary_md: string;
  key_points: string[];
  micro_check_prompt: string;
  source_type: "pdf" | "url";
  document_id: string | null;
  page_number: number | null;
  source_url: string | null;
}

interface AppState {
  token: string | null;
  user: UserInfo | null;
  layoutMode: LayoutMode;
  colorScheme: ColorSchemePref;
  activeCourse: CourseItem | null;
  setAuth: (token: string, user: UserInfo) => void;
  logout: () => void;
  setLayoutMode: (mode: LayoutMode) => void;
  setColorScheme: (pref: ColorSchemePref) => void;
  setActiveCourse: (course: CourseItem | null) => void;
}

function readInitialScheme(): ColorSchemePref {
  try {
    const v = localStorage.getItem("color-scheme");
    if (v === "light" || v === "dark") return v;
  } catch {
    // ignore storage errors
  }
  return "system";
}

function applySchemeMeta(pref: ColorSchemePref) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const content = pref === "system" ? "light dark" : pref;
  if (meta) {
    meta.setAttribute("content", content);
  }
  try {
    if (pref === "system") {
      localStorage.removeItem("color-scheme");
    } else {
      localStorage.setItem("color-scheme", pref);
    }
  } catch {
    // ignore storage errors
  }
}

export const useAppStore = create<AppState>((set) => ({
  token: localStorage.getItem("tutor_token"),
  user: null,
  layoutMode: "split",
  colorScheme: readInitialScheme(),
  activeCourse: null,
  setAuth: (token, user) => {
    localStorage.setItem("tutor_token", token);
    set({ token, user, layoutMode: user.preferred_layout === "full" ? "full" : "split" });
  },
  logout: () => {
    localStorage.removeItem("tutor_token");
    set({ token: null, user: null, activeCourse: null });
  },
  setLayoutMode: (layoutMode) => set({ layoutMode }),
  setColorScheme: (colorScheme) => {
    applySchemeMeta(colorScheme);
    set({ colorScheme });
  },
  setActiveCourse: (activeCourse) => set({ activeCourse }),
}));
