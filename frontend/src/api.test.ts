import {describe, expect, it} from 'vitest'
import {money, words} from './api'

describe('display formatters', () => {
  it('keeps missing amounts explicit and formats integer paise', () => {
    expect(money(null)).toBe('Unspecified')
    expect(money(48000000)).toBe('₹4,80,000')
    expect(money(101)).toBe('₹1.01')
  })
  it('formats event identifiers for human readers', () => {
    expect(words('safety_disabled')).toBe('Safety disabled')
  })
})

