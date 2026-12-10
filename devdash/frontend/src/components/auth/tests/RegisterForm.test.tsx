/**
 * Tests for: RegisterForm client-side validation and server error display.
 * Coverage intent: invalid input never reaches the API, inline messages match the
 * backend's rules, and FastAPI 422 detail lists are shown as readable text.
 * Mocked: useAuth (register) and useToast.
 */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RegisterForm } from '../RegisterForm';
import { parseJsonResponse } from '@/services/apiService';

const register = vi.fn();
const toast = vi.fn();

vi.mock('@/contexts/auth-context', () => ({
  useAuth: () => ({ register }),
}));
vi.mock('@/hooks/use-toast', () => ({
  useToast: () => ({ toast }),
}));

const fill = (values: { email?: string; username?: string; password?: string; confirm?: string }) => {
  const { email = 'new@example.com', username = 'newuser', password = 'correct-horse', confirm = password } = values;
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: email } });
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: username } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: password } });
  fireEvent.change(screen.getByLabelText('Confirm Password'), { target: { value: confirm } });
  fireEvent.click(screen.getByRole('button', { name: 'Register' }));
};

describe('RegisterForm', () => {
  beforeEach(() => {
    register.mockReset();
    toast.mockReset();
  });

  it('submits valid input with a trimmed email', async () => {
    register.mockResolvedValue(undefined);
    render(<RegisterForm />);
    fill({ email: '  new@example.com ' });

    await waitFor(() => expect(register).toHaveBeenCalledWith({
      email: 'new@example.com',
      username: 'newuser',
      password: 'correct-horse',
    }));
  });

  it('shows inline errors and does not call the API for invalid input', () => {
    render(<RegisterForm />);
    fill({ email: 'not-an-email', username: 'a b', password: 'short', confirm: 'other' });

    expect(screen.getByText('Enter a valid email address')).toBeInTheDocument();
    expect(screen.getByText(/Username may only contain letters/)).toBeInTheDocument();
    expect(screen.getByText('Password must be at least 8 characters')).toBeInTheDocument();
    expect(screen.getByText("Passwords don't match")).toBeInTheDocument();
    expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true');
    expect(register).not.toHaveBeenCalled();
  });

  it('rejects passwords over 72 bytes even when under 72 characters', () => {
    render(<RegisterForm />);
    fill({ password: '\u{1F600}'.repeat(19) });

    expect(screen.getByText(/Password is too long/)).toBeInTheDocument();
    expect(register).not.toHaveBeenCalled();
  });

  it('shows the server error message in the toast', async () => {
    register.mockRejectedValue(new Error('Email already registered'));
    render(<RegisterForm />);
    fill({});

    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Registration failed',
      description: 'Email already registered',
    })));
  });
});

describe('parseJsonResponse error messages', () => {
  it('turns a FastAPI 422 detail list into readable text', async () => {
    const response = new Response(
      JSON.stringify({
        detail: [
          { type: 'email_invalid', loc: ['body', 'email'], msg: 'Enter a valid email address' },
          { type: 'password_too_short', loc: ['body', 'password'], msg: 'Password must be at least 8 characters' },
        ],
      }),
      { status: 422, headers: { 'content-type': 'application/json' } },
    );

    await expect(parseJsonResponse(response, '/auth/register')).rejects.toThrow(
      'Enter a valid email address. Password must be at least 8 characters',
    );
  });
});
