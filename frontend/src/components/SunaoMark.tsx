export function SunaoMark({
  className = 'h-7 w-7',
  color = 'currentColor',
}: {
  className?: string
  color?: string
}) {
  return (
    <svg
      viewBox="0 0 36 36"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <path
        d="M6.5 18v0M12.25 11.5v13M18 6v24M23.75 11.5v13M29.5 15.5v5"
        stroke={color}
        strokeWidth="3.2"
        strokeLinecap="round"
      />
    </svg>
  )
}
