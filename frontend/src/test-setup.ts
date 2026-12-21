import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, vi } from 'vitest'

// jsdom has no media queries. None match, which is a phone.
vi.stubGlobal('matchMedia', () => ({ matches: false }))

afterEach(cleanup)
