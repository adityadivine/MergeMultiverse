import {render, screen} from '@testing-library/react';
import {describe, expect, it} from 'vitest';
import {App} from './App';
describe('foundation status', () => { it('does not present unavailable experiments as operational', () => {render(<App />); expect(screen.getByText(/execution are not available yet/i)).toBeTruthy();}); });
