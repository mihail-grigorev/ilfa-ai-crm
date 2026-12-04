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

const dateFormatter = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" })

/** ISO-дата из API → «12 мар. 2025 г.»; пустое значение → «—». */
export function formatDate(value?: string | null): string {
  if (!value) return "—"
  const d = new Date(value.length === 10 ? `${value}T00:00:00` : value)
  return Number.isNaN(d.getTime()) ? value : dateFormatter.format(d)
}

export const OFFER_STATUS_LABELS: Record<"Draft" | "Approved" | "Rejected", string> = {
  Draft: "Черновик",
  Approved: "Одобрен",
  Rejected: "Отклонён",
}

const JOB_STATUS_LABELS: Record<string, string> = {
  queued: "в очереди",
  parsing: "разбор файлов",
  ai_processing: "AI-анализ",
  completed: "завершено",
  processed: "обработан",
  duplicate: "дубликат",
  failed: "ошибка",
}

const pluralRules = new Intl.PluralRules("ru-RU")

/** 1 визит, 2 визита, 5 визитов */
export function pluralVisits(n: number): string {
  const form = pluralRules.select(n)
  const word = form === "one" ? "визит" : form === "few" ? "визита" : "визитов"
  return `${n.toLocaleString("ru-RU")} ${word}`
}

export function formatJobStatus(status: string): string {
  return JOB_STATUS_LABELS[status] ?? status
}
