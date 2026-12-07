import './chip.css';

interface ChipProps {
  children: React.ReactNode;
  pressed?: boolean;
  onClick?: () => void;
  mini?: boolean;
}

export function Chip({ children, pressed = false, onClick, mini }: ChipProps) {
  return (
    <button
      type="button"
      className={`chip${mini ? ' chip--mini' : ''}`}
      aria-pressed={pressed}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
