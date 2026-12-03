import type { ApiProperty } from './api'

/** Seller list/asking price (separate from max offer / MAO). */
export function displayListPrice(
  p: Pick<ApiProperty, 'listPrice'> & { displayListPrice?: number },
): number {
  if (p.displayListPrice != null && p.displayListPrice > 0) return p.displayListPrice
  return p.listPrice
}

export function askingExceedsMao(p: Pick<ApiProperty, 'listPrice' | 'maxOffer'>): boolean {
  return p.maxOffer > 0 && p.listPrice > p.maxOffer
}