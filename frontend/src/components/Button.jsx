export function Button({ children, variant = 'primary', disabled, onClick, className = '', ...props }) {
  const baseStyles = 'px-4 py-2 rounded-lg font-medium transition-all duration-200 cursor-pointer';
  const variants = {
    primary: 'bg-blue-500 text-white hover:bg-blue-600 disabled:opacity-50',
    secondary: 'bg-gray-200 text-gray-800 hover:bg-gray-300 disabled:opacity-50',
    ghost: 'bg-transparent border border-gray-300 text-gray-700 hover:bg-gray-50 disabled:opacity-50',
  };

  return (
    <button
      className={`${baseStyles} ${variants[variant]} ${className}`}
      disabled={disabled}
      onClick={onClick}
      {...props}
    >
      {children}
    </button>
  );
}
