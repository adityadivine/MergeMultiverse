import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { App } from './App';

describe('workbench static mode', () => {
  it('does not present unavailable experiments as operational', () => {
    render(<App />);
    expect(screen.getByText(/execution are not available yet/i)).toBeTruthy();
    expect(screen.getByText(/Static Mode/i)).toBeTruthy();
  });

  it('switches to synthetic multiverse and commutativity workspaces', () => {
    render(<App />);
    fireEvent.click(screen.getByRole('tab', { name: /Multiverse/i }));
    expect(screen.getByText(/Multiverse Explorer \(Synthetic Demo\)/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: /Commutativity/i }));
    expect(screen.getByText(/Pairwise Commutativity Matrix \(Synthetic Demo\)/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: /Local AI/i }));
    expect(screen.getByText(/Unavailable in Static Mode/i)).toBeTruthy();
  });
});
