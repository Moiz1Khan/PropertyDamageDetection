import type { ApiProperty } from './api'

/** List/ask shown in the app: never above MAO once analysis has max offer. */
export function displayListPrice(
  p: Pick<ApiProperty, 'listPrice' | 'maxOffer'> & { displayListPrice?: number },
): number {
  if (p.displayListPrice != null && p.displayListPrice > 0) return p.displayListPrice
  if (p.maxOffer > 0 && p.listPrice > p.maxOffer) return p.maxOffer
  return p.listPrice
}

export function askingExceedsMao(p: Pick<ApiProperty, 'listPrice' | 'maxOffer'>): boolean {
  return p.maxOffer > 0 && p.listPrice > p.maxOffer
}