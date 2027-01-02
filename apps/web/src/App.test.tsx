import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { App } from './App';

afterEach(() => {
  cleanup();
});

describe('workbench static mode', () => {
  it('does not present unavailable experiments as operational', () => {
    render(<App />);
    expect(screen.getByText(/execution are not available yet/i)).toBeTruthy();
    expect(screen.getByText(/Local Engine Disconnected/i)).toBeTruthy();
  });

  it('switches to synthetic multiverse, commutativity detail, and local AI workspaces', () => {
    render(<App />);
    fireEvent.click(screen.getByRole('tab', { name: /Multiverse/i }));
    expect(screen.getByText(/Multiverse Explorer \(Synthetic Demo\)/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: /Commutativity/i }));
    expect(screen.getByText(/Pairwise Commutativity Matrix \(Synthetic Demo\)/i)).toBeTruthy();
    fireEvent.click(screen.getAllByRole('button', { name: 'CONFLICT' })[0]);
    expect(screen.getByText(/textual merge conflict/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: /Docs/i }));
    expect(screen.getByText(/Easy Step-by-Step Guide/i)).toBeTruthy();

    fireEvent.click(screen.getByRole('tab', { name: /Local AI/i }));
    expect(screen.getByText(/Unavailable in Static Mode/i)).toBeTruthy();
  });

  it('toggles between dark and light themes', () => {
    render(<App />);
    const btn = screen.getByRole('button', { name: /Switch to light theme/i });
    fireEvent.click(btn);
    expect(document.documentElement.getAttribute('data-theme')).toBe('light');
    expect(screen.getByRole('button', { name: /Switch to dark theme/i })).toBeTruthy();
  });
});
