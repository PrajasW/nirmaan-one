/** Shown instantly on navigation while the server renders the next page. */
export default function Loading() {
  return (
    <div className="animate-pulse" aria-busy="true" aria-label="Loading">
      <div className="mb-6 h-8 w-64 rounded-lg bg-slate-200" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => <div key={i} className="card h-28" />)}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <div className="card h-72 lg:col-span-2" />
        <div className="card h-72" />
      </div>
    </div>
  );
}
