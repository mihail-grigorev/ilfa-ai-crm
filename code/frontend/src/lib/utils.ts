import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatPatientName(name?: string | null, fallbackId?: string): string {
  const raw = (name || "").trim()
  if (!raw) return fallbackId || "Пациент"
  const m = raw.match(/^Фамилия\s+(\d+)\s+Имя\s+\1$/i)
  if (m) {
    return `Пациент #${m[1]}`
  }
  return raw
}
