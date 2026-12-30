import { useState } from 'react';
import { applyTheme, savedTheme } from '@/lib/theme';

export function ThemeSwitch() {
  const [theme, setTheme] = useState(savedTheme);
  const other = theme === 'dark' ? 'light' : 'dark';

  return (
    <button
      className="btn px-2 py-1"
      onClick={() => {
        applyTheme(other);
        setTheme(other);
      }}
    >
      {other === 'light' ? 'Light theme' : 'Dark theme'}
    </button>
  );
}
