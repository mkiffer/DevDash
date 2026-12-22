// Client-side mirror of the backend's UserCreate rules (app/routes/auth.py),
// so users get instant feedback. The backend stays the source of truth.

export const PASSWORD_MIN_LENGTH = 8;
// bcrypt ignores everything past 72 bytes, so the backend rejects longer passwords.
export const PASSWORD_MAX_BYTES = 72;
export const USERNAME_MIN_LENGTH = 3;
export const USERNAME_MAX_LENGTH = 32;

const USERNAME_PATTERN = /^[A-Za-z0-9_.-]+$/;
// Deliberately loose: one @, no spaces, a dot in the domain. The server does the strict check.
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export interface RegisterFields {
  email: string;
  username: string;
  password: string;
  confirmPassword: string;
}

export type RegisterErrors = Partial<Record<keyof RegisterFields, string>>;

export const validateRegistration = (fields: RegisterFields): RegisterErrors => {
  const errors: RegisterErrors = {};

  if (!EMAIL_PATTERN.test(fields.email.trim())) {
    errors.email = 'Enter a valid email address';
  }

  if (fields.username.length < USERNAME_MIN_LENGTH || fields.username.length > USERNAME_MAX_LENGTH) {
    errors.username = `Username must be between ${USERNAME_MIN_LENGTH} and ${USERNAME_MAX_LENGTH} characters`;
  } else if (!USERNAME_PATTERN.test(fields.username)) {
    errors.username = 'Username may only contain letters, numbers, dots, hyphens and underscores';
  }

  if (fields.password.length < PASSWORD_MIN_LENGTH) {
    errors.password = `Password must be at least ${PASSWORD_MIN_LENGTH} characters`;
  } else if (new TextEncoder().encode(fields.password).length > PASSWORD_MAX_BYTES) {
    errors.password = `Password is too long (max ${PASSWORD_MAX_BYTES} bytes; emoji and accented letters count as more than one)`;
  }

  if (fields.password !== fields.confirmPassword) {
    errors.confirmPassword = "Passwords don't match";
  }

  return errors;
};
