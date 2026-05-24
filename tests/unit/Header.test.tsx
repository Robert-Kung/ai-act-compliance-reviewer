import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Header from '../../src/components/Header';

const navigateMock = vi.fn();

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual<typeof import('react-router-dom')>('react-router-dom');
  return {
    ...actual,
    useNavigate: () => navigateMock,
  };
});

describe('Header', () => {
  beforeEach(() => {
    navigateMock.mockReset();
  });

  it('calls onReset when clicked on the home route', () => {
    const onReset = vi.fn();
    render(
      <MemoryRouter initialEntries={['/']}>
        <Header onReset={onReset} />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByText('AI Act Guardian'));
    expect(onReset).toHaveBeenCalledTimes(1);
    expect(navigateMock).not.toHaveBeenCalled();
  });

  it('navigates home when clicked on a debug route', () => {
    const onReset = vi.fn();
    render(
      <MemoryRouter initialEntries={['/jobs/abc']}>
        <Header onReset={onReset} />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByText('AI Act Guardian'));
    expect(navigateMock).toHaveBeenCalledWith('/');
    expect(onReset).not.toHaveBeenCalled();
  });

  it('does not crash on debug route when onReset is omitted', () => {
    render(
      <MemoryRouter initialEntries={['/jobs/abc']}>
        <Header />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByText('AI Act Guardian'));
    expect(navigateMock).toHaveBeenCalledWith('/');
  });
});
