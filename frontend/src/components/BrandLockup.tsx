export function BrandLockup({
  subtitle = 'BUILD FOR INDIA · TEAM DATA NOVA',
  tone = 'auto',
}: {
  subtitle?: string
  tone?: 'auto' | 'light'
}) {
  const light = tone === 'light'
  return (
    <div className="flex items-center gap-3 select-none">
      {/* Shield Emblem */}
      <div
        className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#002970]/5${light ? '' : ' dark:bg-white/10'}`}
      >
        <svg
          viewBox="0 0 40 44"
          className="h-7 w-7"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M20 2L36 8.5V21C36 31.2 29.1 39.3 20 42C10.9 39.3 4 31.2 4 21V8.5L20 2Z"
            fill="#002970"
          />
          <path
            d="M20 6L32.5 11.1V20.8C32.5 29 27.1 35.6 20 37.9C12.9 35.6 7.5 29 7.5 20.8V11.1L20 6Z"
            stroke="#00BAF2"
            strokeWidth="2"
          />
          <circle cx="20" cy="21" r="3.5" stroke="#00BAF2" strokeWidth="2" />
          <path
            d="M20 13.5V17.5M20 24.5V28.5M12.5 21H16.5M23.5 21H27.5"
            stroke="#00BAF2"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>
      </div>

      {/* Wordmark & Subtitle */}
      <div className="flex flex-col leading-none">
        <span className="text-xl tracking-tight">
          <span className={`font-extrabold text-[#002970]${light ? '' : ' dark:text-white'}`}>
            Paytm{' '}
          </span>
          <span
            className={
              light
                ? 'font-medium text-[#334155]'
                : 'font-medium text-slate-700 dark:text-slate-300'
            }
          >
            Suraksh
          </span>
          <span className="font-bold text-[#00BAF2]">(AI)</span>
        </span>
        <span
          className={
            light
              ? 'mt-1 text-[10px] font-semibold tracking-[0.14em] text-[#64748B] uppercase'
              : 'mt-1 text-[10px] font-semibold tracking-[0.14em] text-slate-500 uppercase dark:text-slate-400'
          }
        >
          {subtitle}
        </span>
      </div>
    </div>
  )
}
