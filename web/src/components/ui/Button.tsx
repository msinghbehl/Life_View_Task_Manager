import './button.css';
import type { ButtonHTMLAttributes } from 'react';

type Variant = 'primary' | 'secondary' | 'ghost' | 'quiet' | 'dark' | 'good';

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
}

/**
 * Shared button primitive. `secondary` is used specifically for the
 * "Fix a past entry" / correction affordance — outlined, smaller, never
 * the same visual weight as `primary` (LVTM-0025's own instruction that
 * an equal-weight pair reads as "two normal ways to edit").
 */
export function Button({ variant = 'primary', className = '', ...rest }: ButtonProps) {
  return <button className={`btn btn--${variant} ${className}`} {...rest} />;
}
